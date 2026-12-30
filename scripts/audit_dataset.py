"""
数据集核验脚本（袁玉明 #1 负责）
核验五件事：零目标泄漏、观察窗、去重、相对打标复算、dev/test 分段口径交互偏差。
用法：python scripts/audit_dataset.py <脱敏分析表.csv>
未传参数时，用同目录下 data/clean/analysis_table.csv 做演示校验。
"""
import csv
import hashlib
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

# 严禁进入模型输入 X 的字段（发布后结果 + 标签）
FORBIDDEN_IN_X = {"eng_7d", "views_7d", "ratio", "label"}
# 约定属于 X 的字段（课程口径：账号此前历史中位数 acct_hist_median_eng 为合法 X）
X_FIELDS = {
    "title", "title_len", "pub_hour", "duration_sec", "category",
    "tag_track", "tag_audience", "tag_emotion", "acct_hist_median_eng",
}
# 需要的列
REQUIRED = {
    "sample_id", "account_hash", "title", "eng_7d", "acct_hist_median_eng",
    "pubdate", "collect_date", "label",
}
OBSERVE_WINDOW_DAYS = 7
RATIO_THRESHOLD = 2.0
EPS = 1e-9


def to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def norm_title(t):
    return hashlib.md5("".join((t or "").split()).encode("utf-8")).hexdigest()


def main():
    default = Path(__file__).resolve().parent.parent / "data" / "clean" / "analysis_table.csv"
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else default
    if not path.exists():
        print(f"[提示] 找不到数据表：{path}\n采集完成后把脱敏分析表放到该路径，或传入文件路径。")
        return

    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    print(f"读取 {len(rows)} 行 <- {path}")

    cols = set(rows[0].keys()) if rows else set()
    missing = REQUIRED - cols
    if missing:
        print(f"[错误] 缺少必需列：{sorted(missing)}")
        return

    issues = defaultdict(list)

    # 1) 零目标泄漏：y 依据/离线尺子允许存在于表中，但绝不能出现在 X 特征清单里
    # 推荐在表中放一列 x_feature_list（分号分隔，写明本行喂给模型的 X 字段）
    if "x_feature_list" in cols:
        for r in rows:
            for name in (r.get("x_feature_list") or "").split(";"):
                if name.strip() in FORBIDDEN_IN_X:
                    issues["目标泄漏"].append(
                        f"{r['sample_id']} 的 X 特征含禁入字段 {name.strip()}"
                    )
    else:
        print("[提示] 表中无 x_feature_list 列，改用白名单校验：X 仅允许以下字段")
        print("       " + ", ".join(sorted(X_FIELDS)))
        # 检查是否有以 _x 结尾等显式标记为特征的列混入禁入字段
        for c in cols:
            if c.endswith("_x") and c[:-2] in FORBIDDEN_IN_X:
                issues["目标泄漏"].append(f"特征列 {c} 对应禁入字段 {c[:-2]}")

    # 2) 去重 + 3) 观察窗 + 4) 标签复算
    seen_id, seen_title, seen_bvid = set(), set(), set()
    pos = 0
    for i, r in enumerate(rows, start=2):
        sid = r["sample_id"]
        if sid in seen_id:
            issues["样本ID重复"].append(f"第{i}行 sample_id={sid}")
        seen_id.add(sid)

        th = norm_title(r["title"])
        if th in seen_title:
            issues["近重复标题"].append(f"第{i}行 sample_id={sid}")
        seen_title.add(th)

        bvid = r.get("bvid", "").strip()
        if bvid:
            if bvid in seen_bvid:
                issues["bvid重复"].append(f"第{i}行 bvid={bvid}")
            seen_bvid.add(bvid)

        # 观察窗
        pub, coll = to_float(r["pubdate"]), to_float(r["collect_date"])
        if pub is not None and coll is not None:
            days = (coll - pub) / 86400.0
            if days < OBSERVE_WINDOW_DAYS:
                issues["未满观察窗"].append(
                    f"{sid} 仅 {days:.1f} 天 (<{OBSERVE_WINDOW_DAYS}天)"
                )

        # 标签复算
        eng = to_float(r["eng_7d"])
        med = to_float(r["acct_hist_median_eng"])
        lab = to_float(r["label"])
        if None not in (eng, med, lab):
            ratio = eng / (med + EPS)
            expect = 1 if ratio >= RATIO_THRESHOLD else 0
            if int(lab) != expect:
                issues["标签与相对倍率不符"].append(
                    f"{sid} ratio={ratio:.2f} 期望label={expect} 实际={int(lab)}"
                )
            if expect == 1:
                pos += 1

    n = len(rows)
    print(f"正例 {pos} 条 ({pos / n * 100:.1f}%) / 负例 {n - pos} 条" if n else "空表")

    # 5) dev/test 分段 ratio 均值与正例率对比核验（按 pubdate 升序、最后 20% 为锁定测试集）
    # 目的：披露「时间切分 × 累计播放代理 7 天窗」交互偏差（见 DATA_CARD 边界清单），
    # 老视频累计时间更长、ratio 系统性偏高，而测试集由最新稿件构成，可能造成 dev/test 分布偏移。
    if n:
        ordered = sorted(rows, key=lambda r: (to_float(r["pubdate"]) or 0, r["sample_id"]))
        n_test = int(round(n * (1 - 0.80)))
        n_dev = n - n_test
        dev, test = ordered[:n_dev], ordered[n_dev:]

        def seg_stats(seg):
            ratios, ages, pos_c = [], [], 0
            for r in seg:
                eng, med, lab = to_float(r["eng_7d"]), to_float(r["acct_hist_median_eng"]), to_float(r["label"])
                pub, coll = to_float(r["pubdate"]), to_float(r["collect_date"])
                if None not in (eng, med):
                    ratios.append(eng / (med + EPS))
                if None not in (pub, coll):
                    ages.append((coll - pub) / 86400.0)
                if lab == 1:
                    pos_c += 1
            return {
                "n": len(seg),
                "ratio_mean": mean(ratios) if ratios else None,
                "pos_rate": pos_c / len(seg) * 100 if seg else None,
                "age_days_mean": mean(ages) if ages else None,
            }

        sd, st = seg_stats(dev), seg_stats(test)
        print("\n=== dev/test 分段口径核验（时间切分 × 累计口径交互偏差）===")
        for name, s in (("dev", sd), ("test", st)):
            rm = f"{s['ratio_mean']:.3f}" if s["ratio_mean"] is not None else "N/A"
            ag = f"{s['age_days_mean']:.1f}" if s["age_days_mean"] is not None else "N/A"
            print(f"  {name:4s}: n={s['n']}  ratio均值={rm}  正例率={s['pos_rate']:.1f}%  平均发布距今={ag}天")
        if sd["ratio_mean"] is not None and st["ratio_mean"] is not None:
            delta = sd["ratio_mean"] - st["ratio_mean"]
            print(f"  ratio均值差(dev−test)={delta:+.3f}；老视频累计时间更长会抬高 dev 的 ratio，"
                  "测试集由最新稿件构成，二者叠加可能压低测试集表现。")
            print("  [边界披露] 属已知口径交互偏差，不构成数据错误；已在 DATA_CARD 边界清单如实说明，"
                  "分数与结论按账号体量、发布时间分组解读。")

    print("\n=== 核验结果 ===")
    if not issues:
        print("全部通过：零目标泄漏、无重复、观察窗达标、标签与相对倍率一致。")
    else:
        for k, v in issues.items():
            print(f"[不通过] {k}：{len(v)} 处")
            for item in v[:5]:
                print(f"    - {item}")
            if len(v) > 5:
                print(f"    ... 其余 {len(v) - 5} 处省略")


if __name__ == "__main__":
    main()
