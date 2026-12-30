"""
B站短视频标题爆款预测 · 建模与评测脚本（Issue #2 / 刘晓燕）

做什么：
1. 读 data/clean/analysis_table.csv，按 sample_id 并入 annotation/ 下三份人工复核终表
   （tag_track / tag_audience / tag_emotion）。
2. 防泄漏切分：按发布时间先后排序，最后 20%（214 条）锁死为测试集，不参与任何调参。
   开发集内用 5 折 StratifiedGroupKFold（按 account_hash 分组）做交叉验证。
3. 三档阶梯对照：
   - 最笨基线：全判 0（多数类）
   - 仅上下文：标题长度、发布时段、时长、分区、三维标签、账号历史中位互动
   - 上下文 + 标题文本：上面这些 + 标题的字符 n-gram TF-IDF
   每档至少两个模型：逻辑回归（LR）+ 梯度提升树（HGB）。
4. 阈值取舍：在开发集 OOF 预测上扫阈值，选 Macro-F1 最高者；
   同时在锁死测试集上报告默认 0.5 与调参阈值的表现。
5. 输出 results/ 下的评测汇总、阈值扫描、预测明细、特征系数等，供 MODEL_CARD 与
   郭櫻的误差审计使用。

用法（Windows 下用系统 Python 3.12，已有 sklearn/pandas）：
    py -3.12 scripts/run_eval.py
"""
from __future__ import annotations

import json
import math
import platform
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE = Path(__file__).resolve().parent.parent
DATA_PATH = BASE / "data" / "clean" / "analysis_table.csv"
ANNOTATION_DIR = BASE / "annotation"
OUT_DIR = BASE / "results"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
TEST_RATIO = 0.20
N_FOLDS = 5
THRESHOLD_GRID = np.round(np.arange(0.05, 0.951, 0.01), 2)

NUM_COLS = ["title_len", "pub_hour", "duration_log", "hist_log"]
CAT_COLS = ["category", "tag_track", "tag_audience", "tag_emotion"]
TAG_COLS = ["tag_track", "tag_audience", "tag_emotion"]
TEXT_COL = "title"


# ---------------------------------------------------------------- 数据 ----
def load_data() -> pd.DataFrame:
    df = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    need = {"sample_id", "account_hash", "title", "pubdate", "label",
            "title_len", "pub_hour", "duration_sec", "category",
            "acct_hist_median_eng"}
    missing = need - set(df.columns)
    if missing:
        raise ValueError(f"数据表缺列: {sorted(missing)}")

    ann_frames = []
    for name in ["袁玉明", "郭櫻", "刘晓燕"]:
        p = ANNOTATION_DIR / f"标注表_{name}.csv"
        a = pd.read_csv(p, encoding="utf-8-sig")
        ann_frames.append(a[["sample_id"] + TAG_COLS + ["标注人"]])
    ann = pd.concat(ann_frames, ignore_index=True)

    if ann["sample_id"].duplicated().any():
        raise ValueError("三份标注表存在重复 sample_id")
    for c in TAG_COLS:
        if ann[c].isna().any() or (ann[c].astype(str).str.strip() == "").any():
            raise ValueError(f"标注表 {c} 存在空值，请先补齐")
    if (ann["标注人"].astype(str).str.strip() == "").any():
        raise ValueError("标注表存在空署名")

    # 数据表里的 tag_* 三列当前为空，统一以三份人工复核终表为准
    df = df.drop(columns=[c for c in TAG_COLS if c in df.columns])
    merged = df.merge(ann[["sample_id"] + TAG_COLS + ["标注人"]],
                      on="sample_id", how="left", validate="one_to_one")
    if len(merged) != len(df) or merged[TAG_COLS].isna().any().any():
        raise ValueError("三份标注表未能全覆盖数据表 sample_id")

    merged["category"] = merged["category"].astype(str)
    merged["duration_log"] = np.log1p(merged["duration_sec"].astype(float))
    merged["hist_log"] = np.log1p(merged["acct_hist_median_eng"].astype(float))
    merged["title_len"] = merged["title_len"].astype(float)
    merged["pub_hour"] = merged["pub_hour"].astype(float)
    merged["label"] = merged["label"].astype(int)
    merged["title"] = merged["title"].fillna("").astype(str)
    return merged


def split_time(df: pd.DataFrame):
    """按发布时间升序，最后 ~20% 锁死为测试集（n=214）。"""
    d = df.sort_values(["pubdate", "sample_id"], kind="mergesort").reset_index(drop=True)
    n_test = int(round(len(d) * TEST_RATIO))
    n_dev = len(d) - n_test
    d["split"] = ["dev"] * n_dev + ["test"] * n_test
    dev = d.iloc[:n_dev].reset_index(drop=True)
    test = d.iloc[n_dev:].reset_index(drop=True)
    return dev, test


# ---------------------------------------------------------------- 模型 ----
def context_preprocess_dense() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(), NUM_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_COLS),
    ])


def full_preprocess_sparse() -> ColumnTransformer:
    return ColumnTransformer([
        ("num", StandardScaler(with_mean=False), NUM_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CAT_COLS),
        ("text", TfidfVectorizer(
            analyzer="char", ngram_range=(1, 3), min_df=2,
            max_features=6000, sublinear_tf=True), TEXT_COL),
    ])


def full_preprocess_dense() -> ColumnTransformer:
    text_svd = Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer="char", ngram_range=(1, 3), min_df=2,
            max_features=6000, sublinear_tf=True)),
        ("svd", TruncatedSVD(n_components=40, random_state=SEED)),
    ])
    return ColumnTransformer([
        ("num", StandardScaler(), NUM_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_COLS),
        ("text_svd", text_svd, TEXT_COL),
    ])


def make_models() -> dict[str, Pipeline]:
    lr = lambda: LogisticRegression(
        alpha=1.0, class_weight="balanced", max_iter=3000,
        solver="lbfgs", random_state=SEED)
    hgb = lambda: HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
        min_samples_leaf=20, l2_regularization=1.0,
        class_weight="balanced", random_state=SEED)
    return {
        "context_lr": Pipeline([("prep", context_preprocess_dense()), ("clf", lr())]),
        "context_hgb": Pipeline([("prep", context_preprocess_dense()), ("clf", hgb())]),
        "full_lr": Pipeline([("prep", full_preprocess_sparse()), ("clf", lr())]),
        "full_hgb": Pipeline([("prep", full_preprocess_dense()), ("clf", hgb())]),
    }


MODEL_LABELS = {
    "context_lr": ("仅上下文", "逻辑回归（LR）"),
    "context_hgb": ("仅上下文", "梯度提升树（HGB）"),
    "full_lr": ("上下文+标题文本", "逻辑回归（LR）"),
    "full_hgb": ("上下文+标题文本", "梯度提升树（HGB）"),
}


# ---------------------------------------------------------------- 指标 ----
def precision_at_top_fraction(y_true, score, frac=0.10) -> float:
    k = max(1, int(math.ceil(len(y_true) * frac)))
    idx = np.argsort(-np.asarray(score), kind="stable")[:k]
    return float(np.asarray(y_true)[idx].mean())


def metric_bundle(y_true, y_pred, score=None) -> dict:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    out = {
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "macro_f1": f1_score(y_true, y_pred, average="macro", zero_division=0),
        "f1_pos": f1_score(y_true, y_pred, zero_division=0),
        "accuracy": accuracy_score(y_true, y_pred),
        "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn),
    }
    if score is not None and len(np.unique(y_true)) == 2:
        out["auc"] = float(roc_auc_score(y_true, score))
        out["ap"] = float(average_precision_score(y_true, score))
        out["p_at_top10"] = precision_at_top_fraction(y_true, score, 0.10)
    else:
        out["auc"] = np.nan
        out["ap"] = np.nan
        out["p_at_top10"] = np.nan
    return out


def choose_threshold(y_true, oof_score):
    """在开发集 OOF 预测上扫阈值，选 Macro-F1 最高；并列取更接近 0.5 且精确率高者。"""
    rows = []
    best = None
    for th in THRESHOLD_GRID:
        pred = (np.asarray(oof_score) >= th).astype(int)
        m = metric_bundle(y_true, pred, None)
        rows.append({"threshold": float(th), **{k: m[k] for k in
                     ["precision", "recall", "macro_f1", "f1_pos", "accuracy"]}})
        key = (round(m["macro_f1"], 8), round(m["precision"], 8), -abs(float(th) - 0.5))
        if best is None or key > best[0]:
            best = (key, float(th))
    return best[1], pd.DataFrame(rows)


# ---------------------------------------------------------------- 主流程 ----
def main():
    raw = load_data()
    dev, test = split_time(raw)
    print(f"数据 {len(raw)} 条 / 账号 {raw['account_hash'].nunique()} 个 / 正例 {raw['label'].sum()} "
          f"({raw['label'].mean():.1%})")
    print(f"开发集 {len(dev)} 条（正例 {dev['label'].sum()}），"
          f"测试集 {len(test)} 条（正例 {test['label'].sum()}，{test['label'].mean():.1%}）")

    models = make_models()
    y_dev = dev["label"].to_numpy()
    y_test = test["label"].to_numpy()
    groups = dev["account_hash"].to_numpy()

    results = []
    scan_frames = []
    fold_rows = []
    oof_cols = {"sample_id": dev["sample_id"].to_numpy(), "y_true": y_dev}
    test_cols = {
        "sample_id": test["sample_id"].to_numpy(),
        "account_hash": test["account_hash"].to_numpy(),
        "pubdate": test["pubdate"].to_numpy(),
        "title": test["title"].to_numpy(),
        "tag_track": test["tag_track"].to_numpy(),
        "tag_audience": test["tag_audience"].to_numpy(),
        "tag_emotion": test["tag_emotion"].to_numpy(),
        "y_true": y_test,
    }

    # 最笨基线：全判 0（多数类）
    pred0 = np.zeros_like(y_test)
    m0 = metric_bundle(y_test, pred0, None)
    results.append({
        "tier": "最笨基线", "model": "全判 0（多数类）",
        "threshold_rule": "无阈值", "threshold": np.nan, **m0,
    })

    chosen_thresholds = {}
    fitted_models = {}

    for name, base_model in models.items():
        tier, label = MODEL_LABELS[name]
        cv = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
        oof = np.zeros(len(dev))
        for fold, (tr, va) in enumerate(cv.split(dev, y_dev, groups)):
            pipe = clone(base_model)
            pipe.fit(dev.iloc[tr], y_dev[tr])
            score = pipe.predict_proba(dev.iloc[va])[:, 1]
            oof[va] = score
            pred = (score >= 0.5).astype(int)
            fm = metric_bundle(y_dev[va], pred, score)
            fold_rows.append({
                "tier": tier, "model": label, "fold": fold,
                "n_val": len(va), "n_pos_val": int(y_dev[va].sum()),
                **{k: fm[k] for k in ["auc", "precision", "recall", "macro_f1", "f1_pos", "accuracy"]},
            })

        thr, scan = choose_threshold(y_dev, oof)
        chosen_thresholds[name] = thr
        scan.insert(0, "model", label)
        scan.insert(0, "tier", tier)
        scan_frames.append(scan)

        oof_cols[f"score_{name}"] = oof

        # 用全部开发集训练最终模型，在锁死测试集上评估
        final = clone(base_model)
        final.fit(dev, y_dev)
        fitted_models[name] = final
        test_score = final.predict_proba(test)[:, 1]
        test_cols[f"score_{name}"] = test_score

        for rule, th in [("默认 0.50", 0.5), ("开发集 OOF 调参", thr)]:
            pred = (test_score >= th).astype(int)
            m = metric_bundle(y_test, pred, test_score)
            results.append({
                "tier": tier, "model": label, "threshold_rule": rule,
                "threshold": round(float(th), 4), **m,
            })
        # 供审计使用的调参阈值硬分类
        test_cols[f"pred_{name}"] = (test_score >= thr).astype(int)
        test_cols[f"thr_{name}"] = round(thr, 4)

    summary = pd.DataFrame(results)
    front = ["tier", "model", "threshold_rule", "threshold", "precision", "recall",
             "macro_f1", "f1_pos", "accuracy", "auc", "ap", "p_at_top10",
             "tp", "fp", "fn", "tn"]
    summary = summary[front]
    summary.insert(0, "n_test", len(test))
    summary["n_pos_test"] = int(y_test.sum())
    summary.to_csv(OUT_DIR / "eval_summary.csv", index=False, encoding="utf-8-sig")

    pd.concat(scan_frames, ignore_index=True).to_csv(
        OUT_DIR / "threshold_scan.csv", index=False, encoding="utf-8-sig")
    folds = pd.DataFrame(fold_rows)
    folds.to_csv(OUT_DIR / "cv_dev_folds.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame(oof_cols).to_csv(
        OUT_DIR / "dev_oof_predictions.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(test_cols).to_csv(
        OUT_DIR / "test_predictions.csv", index=False, encoding="utf-8-sig")

    # 特征系数（逻辑回归）：看模型到底抓了什么
    imp_rows = []
    for name in ["context_lr", "full_lr"]:
        pipe = fitted_models[name]
        feats = pipe.named_steps["prep"].get_feature_names_out()
        coefs = pipe.named_steps["clf"].coef_[0]
        tier, label = MODEL_LABELS[name]
        order = np.argsort(-np.abs(coefs))
        for rank, idx in enumerate(order[:90], start=1):
            imp_rows.append({
                "tier": tier, "model": label, "rank": rank,
                "feature": str(feats[idx]), "coef": float(coefs[idx]),
            })
    pd.DataFrame(imp_rows).to_csv(
        OUT_DIR / "feature_importance.csv", index=False, encoding="utf-8-sig")

    # 元信息
    meta = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_file": "data/clean/analysis_table.csv",
        "n_rows": int(len(raw)),
        "n_accounts": int(raw["account_hash"].nunique()),
        "positive_rate": float(raw["label"].mean()),
        "annotation_source": "annotation/标注表_{袁玉明,郭櫻,刘晓燕}.csv（三份人工复核终表，按 sample_id 并入）",
        "tag_distributions": {
            c: raw[c].value_counts().to_dict() for c in TAG_COLS
        },
        "split": {
            "method": "按 pubdate 升序排序，最后 20% 为锁定测试集（不参与调参）",
            "n_dev": int(len(dev)),
            "n_test": int(len(test)),
            "dev_time_range": [int(dev["pubdate"].min()), int(dev["pubdate"].max())],
            "test_time_range": [int(test["pubdate"].min()), int(test["pubdate"].max())],
            "dev_positives": int(dev["label"].sum()),
            "test_positives": int(test["label"].sum()),
            "test_accounts": int(test["account_hash"].nunique()),
        },
        "cv": {
            "method": f"开发集内 {N_FOLDS} 折 StratifiedGroupKFold（按 account_hash 分组，shuffle，seed={SEED}）",
        },
        "models": {
            "context": "逻辑回归 / 梯度提升树；X = title_len, pub_hour, log1p(duration_sec), "
                       "log1p(acct_hist_median_eng), category, tag_track, tag_audience, tag_emotion",
            "full": "逻辑回归 / 梯度提升树；上下文特征 + 标题字符 1-3 gram TF-IDF"
                    "（LR 直接用稀疏 TF-IDF；HGB 先做 40 维 TruncatedSVD）",
        },
        "threshold": {
            "grid": [float(THRESHOLD_GRID[0]), float(THRESHOLD_GRID[-1]), 0.01],
            "rule": "开发集 OOF 预测上 Macro-F1 最高者；并列取更接近 0.5 且精确率高者",
            "chosen": {MODEL_LABELS[k][0] + " / " + MODEL_LABELS[k][1]: v
                       for k, v in chosen_thresholds.items()},
        },
        "env": {
            "python": platform.python_version(),
            "sklearn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }
    (OUT_DIR / "run_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== 测试集（214 条，锁定）结果 ===")
    show = summary.copy()
    for c in ["precision", "recall", "macro_f1", "f1_pos", "accuracy",
              "auc", "ap", "p_at_top10"]:
        show[c] = show[c].map(lambda v: "" if pd.isna(v) else f"{v:.3f}")
    print(show.to_string(index=False))
    print("\n阈值（开发集 OOF 选出）:", {k: round(v, 3) for k, v in chosen_thresholds.items()})
    print("输出目录:", OUT_DIR)


if __name__ == "__main__":
    main()
