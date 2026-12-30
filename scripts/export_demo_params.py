"""导出主模型（仅上下文逻辑回归）参数，供离线演示页 results/demo_estimator.html 使用。

与 scripts/run_eval.py 完全同口径：相同数据、相同时间切分（前 80% 开发集训练）、
相同预处理与模型超参数。只读，不修改任何评测结果。

用法：
    py -3.12 scripts/export_demo_params.py
输出：
    results/demo_params.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

BASE = Path(__file__).resolve().parent.parent
DATA_PATH = BASE / "data" / "clean" / "analysis_table.csv"
OUT_PATH = BASE / "results" / "demo_params.json"

SEED = 42
TEST_RATIO = 0.20
THRESHOLD = 0.60
NUM_COLS = ["title_len", "pub_hour", "duration_log", "hist_log"]
CAT_COLS = ["category", "tag_track", "tag_audience", "tag_emotion"]
TAG_COLS = ["tag_track", "tag_audience", "tag_emotion"]
NUM_LABELS = {
    "title_len": "标题字数",
    "pub_hour": "发布时段（点）",
    "duration_log": "视频时长（取对数）",
    "hist_log": "账号历史中位互动（取对数）",
}
CAT_LABELS = {
    "category": "内容分区",
    "tag_track": "赛道标签",
    "tag_audience": "受众标签",
    "tag_emotion": "情绪钩子标签",
}


def main() -> None:
    df = pd.read_csv(DATA_PATH, encoding="utf-8-sig")
    ann = []
    for name in ["袁玉明", "郭櫻", "刘晓燕"]:
        a = pd.read_csv(BASE / "annotation" / f"标注表_{name}.csv", encoding="utf-8-sig")
        ann.append(a[["sample_id"] + TAG_COLS])
    ann = pd.concat(ann, ignore_index=True)
    df = df.drop(columns=[c for c in TAG_COLS if c in df.columns]).merge(
        ann, on="sample_id", how="left", validate="one_to_one"
    )
    df["duration_log"] = np.log1p(df["duration_sec"].astype(float))
    df["hist_log"] = np.log1p(df["acct_hist_median_eng"].astype(float))
    df["title_len"] = df["title_len"].astype(float)
    df["pub_hour"] = df["pub_hour"].astype(float)
    df["category"] = df["category"].astype(str)
    df["label"] = df["label"].astype(int)

    d = df.sort_values(["pubdate", "sample_id"], kind="mergesort").reset_index(drop=True)
    n_test = int(round(len(d) * TEST_RATIO))
    dev = d.iloc[:-n_test].reset_index(drop=True)

    prep = ColumnTransformer([
        ("num", StandardScaler(), NUM_COLS),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CAT_COLS),
    ])
    clf = LogisticRegression(
        C=1.0, class_weight="balanced", max_iter=3000,
        solver="lbfgs", random_state=SEED,
    )
    pipe = Pipeline([("prep", prep), ("clf", clf)]).fit(dev, dev["label"].values)

    prep_fit = pipe.named_steps["prep"]
    clf_fit = pipe.named_steps["clf"]
    names = list(prep_fit.get_feature_names_out())
    coef = {n: float(c) for n, c in zip(names, clf_fit.coef_[0])}

    scaler = prep_fit.named_transformers_["num"]
    numeric = {}
    for i, col in enumerate(NUM_COLS):
        numeric[col] = {
            "label": NUM_LABELS[col],
            "mean": float(scaler.mean_[i]),
            "scale": float(scaler.scale_[i]),
            "coef": coef[f"num__{col}"],
        }

    ohe = prep_fit.named_transformers_["cat"]
    categorical = {}
    for i, col in enumerate(CAT_COLS):
        cats = [str(c) for c in ohe.categories_[i]]
        counts = dev[col].astype(str).value_counts().to_dict()
        categorical[col] = {
            "label": CAT_LABELS[col],
            "categories": cats,
            "counts": {c: int(counts.get(c, 0)) for c in cats},
            "coefs": {c: coef[f"cat__{col}_{c}"] for c in cats},
        }

    # 体量分档阈值取测试集三分位，与 results/audit_group_fairness.csv、MODEL_CARD.md 第 4 节同口径
    # （此前用开发集三分位 15470 / 293912.5，与审计表 1334.5 / 20056 不一致，2026-12-30 修正）
    test = d.iloc[-n_test:].reset_index(drop=True)
    q1, q2 = test["acct_hist_median_eng"].quantile([1 / 3, 2 / 3]).tolist()
    out = {
        "model": "context_lr",
        "threshold": THRESHOLD,
        "intercept": float(clf_fit.intercept_[0]),
        "trained_on": {"rows": int(len(dev)), "positives": int(dev["label"].sum()), "date": "开发集（按时间前 80%）"},
        "numeric": numeric,
        "categorical": categorical,
        "account_terciles": [float(q1), float(q2)],
        "account_terciles_note": "测试集三分位（小号 ≤q1，中号 q1–q2，大号 >q2），与 results/audit_group_fairness.csv、MODEL_CARD.md 第 4 节同口径",
        "note": "仅上下文 LR：X = title_len, pub_hour, log1p(duration_sec), log1p(acct_hist_median_eng), category, tag_track, tag_audience, tag_emotion；不含标题文本语义",
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", OUT_PATH, "dev rows", len(dev))


if __name__ == "__main__":
    main()
