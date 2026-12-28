"""
把 analysis_table.csv 拆成三份人工标注表（袁玉明 #1 负责）
- 分层轮转：按 label 分层、固定种子打乱，三份正负比例与账号分布尽量均衡
- 盲标：标注表不含 label / eng_7d / ratio / acct_hist_median_eng，
  防止标注员看到"爆没爆"的答案而带偏三维标签
- 每人一份，留空 tag_track / tag_audience / tag_emotion 供真人填写
用法：python scripts/split_annotation.py
"""
import csv
import random
import hashlib
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SRC = BASE / "data" / "clean" / "analysis_table.csv"
OUT = BASE / "annotation"
OUT.mkdir(parents=True, exist_ok=True)

SEED = 42
MEMBERS = ["袁玉明", "刘晓燕", "郭櫻"]

# 标注表对外可见列（不含任何发布后结果 / 标签 / 尺子）
VISIBLE = ["sample_id", "title", "title_len", "pub_hour", "duration_sec", "category"]
BLANK_FIELDS = ["tag_track", "tag_audience", "tag_emotion", "标注人", "标注时间", "备注"]
COLS = VISIBLE + BLANK_FIELDS


def main():
    rows = list(csv.DictReader(open(SRC, encoding="utf-8-sig")))
    rng = random.Random(SEED)

    # 按 label 分层，各层内打乱后轮转分到三份
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["label"]].append(r)
    for k in buckets:
        rng.shuffle(buckets[k])

    groups = [[] for _ in MEMBERS]
    for label in sorted(buckets):
        for i, r in enumerate(buckets[label]):
            groups[i % 3].append(r)
    for g in groups:
        rng.shuffle(g)

    # 写三份标注表
    for name, g in zip(MEMBERS, groups):
        path = OUT / f"标注表_{name}.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            for r in g:
                row = {c: r.get(c, "") for c in VISIBLE}
                for c in BLANK_FIELDS:
                    row[c] = ""
                w.writerow(row)
        pos = sum(1 for r in g if r["label"] == "1")
        accs = len(set(r["account_hash"] for r in g))
        print(f"{name}: {len(g)} 条 | 爆款(正例) {pos} 条 ({pos/len(g)*100:.1f}%) | 覆盖账号 {accs} 个 -> {path.name}")

    # 自检：无答案列泄漏、无重叠、全覆盖
    all_ids = []
    for name in MEMBERS:
        p = OUT / f"标注表_{name}.csv"
        with open(p, encoding="utf-8-sig", newline="") as f:
            rd = csv.DictReader(f)
            assert not (set(rd.fieldnames) & {"label", "eng_7d", "ratio", "acct_hist_median_eng"}), "标注表含答案列！"
            all_ids += [r["sample_id"] for r in rd]
    assert len(all_ids) == len(set(all_ids)) == len(rows), "三份未全覆盖或有重复"
    print(f"自检通过：三份合计 {len(all_ids)} 条，无重复、无答案列、全覆盖。")


if __name__ == "__main__":
    main()
