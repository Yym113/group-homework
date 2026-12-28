# -*- coding: utf-8 -*-
"""
计算"自动预标 vs 人工复核"一致率
================================
可复现：python scripts/calc_agreement.py [复核表目录]
- 对每份复核表：逐维度一致率 + 整条三维度全一致率
- 汇总三人总一致率，供写入 DATA_CARD.md
- 会把"是否修改"留空的视为未复核，不计入分母
"""
import csv
import glob
import os
import sys

OUTDIR = sys.argv[1] if len(sys.argv) > 1 else r"E:\wookbuddy\标题爆款预测\annotation\复核表"
DIMS = ["tag_track", "tag_audience", "tag_emotion"]

total_reviewed = 0
total_exact = 0
dim_ok = {d: 0 for d in DIMS}

for path in sorted(glob.glob(os.path.join(OUTDIR, "复核表_*.csv"))):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    reviewed = [r for r in rows if r.get("rev_tag_track") or r.get("rev_tag_audience") or r.get("rev_tag_emotion")]
    exact = 0
    for r in reviewed:
        ok = True
        for d in DIMS:
            if r["pre_" + d] == r["rev_" + d]:
                dim_ok[d] += 1
            else:
                ok = False
        if ok:
            exact += 1
    name = os.path.basename(path)
    print(f"{name}: 已复核 {len(reviewed)}/{len(rows)} 条 | 整条全一致 {exact} 条"
          + (f" ({exact/len(reviewed)*100:.1f}%)" if reviewed else ""))
    total_reviewed += len(reviewed)
    total_exact += exact

print("--- 汇总 ---")
print(f"总复核 {total_reviewed} 条 | 整条全一致 {total_exact} 条"
      + (f" ({total_exact/total_reviewed*100:.1f}%)" if total_reviewed else ""))
for d in DIMS:
    print(f"  {d} 维度一致 {dim_ok[d]}/{total_reviewed}"
          + (f" ({dim_ok[d]/total_reviewed*100:.1f}%)" if total_reviewed else ""))
