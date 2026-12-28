# -*- coding: utf-8 -*-
"""
从预标表里给三人各抽 50 条，生成人工复核表
==========================================
可复现：python scripts/make_review_sheets.py
- 固定随机种子 42，抽 150 条（避开前 10 条已人工确认的），分三份各 50 条
- 每份带 pre_ 预标值，人工复核列留空，由组员填写后计算一致率
"""
import csv
import os
import random

BASE = r"E:\wookbuddy\标题爆款预测"
SRC = os.path.join(BASE, "annotation", "标注表_袁玉明.csv")
OUTDIR = os.path.join(BASE, "annotation", "复核表")
NAMES = ["袁玉明", "刘晓燕", "郭櫻"]

with open(SRC, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

# 前 10 条是人工拍板的，复核从后 348 条里抽
pool = list(range(10, len(rows)))
random.seed(42)
picked = random.sample(pool, 150)

os.makedirs(OUTDIR, exist_ok=True)
cols = ["sample_id", "title",
        "pre_tag_track", "pre_tag_audience", "pre_tag_emotion",
        "rev_tag_track", "rev_tag_audience", "rev_tag_emotion",
        "是否修改", "备注"]

for k, name in enumerate(NAMES):
    idxs = picked[k * 50:(k + 1) * 50]
    with open(os.path.join(OUTDIR, f"复核表_{name}.csv"), "w",
              encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for idx in idxs:
            r = rows[idx]
            w.writerow({
                "sample_id": r["sample_id"],
                "title": r["title"],
                "pre_tag_track": r["tag_track"],
                "pre_tag_audience": r["tag_audience"],
                "pre_tag_emotion": r["tag_emotion"],
                "rev_tag_track": "",
                "rev_tag_audience": "",
                "rev_tag_emotion": "",
                "是否修改": "",
                "备注": "",
            })
    print(f"复核表_{name}.csv -> 50 条")

print("共抽取 150 条，三份互不重叠")
