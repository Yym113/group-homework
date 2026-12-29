"""
清洗、去重、相对打标、脱敏（袁玉明 #1 负责）
读 data/raw/mid_*.json -> 产出 data/clean/analysis_table.csv

口径说明（诚实记录，详见 DATA_CARD / 边界清单）：
- 互动代理量 eng_7d = 空间列表的当前累计播放 play（非发布满7天快照；
  仅保留发布满 7 天的样本，老视频累计播放已趋稳，作为近似）
- 打标尺子 acct_hist_median_eng = 同账号按发布时间排序、此前最近 20 条 play 的中位数
- ratio = eng_7d / (median + eps)，ratio >= 2.0 判爆(label=1)
- 每个账号最早 20 条无"此前历史"，不作为样本
- X 含发布前可得字段 + 账号此前历史中位数 acct_hist_median_eng（课程口径合法 X）；三维标签留给人工标注，此处留空
- 脱敏：account_hash = md5(mid)，不输出 mid / 昵称 / bvid / 简介 / 封面
"""
import csv
import hashlib
import json
import os
import statistics
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw"
CLEAN = BASE / "data" / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)

HIST = 20
OBSERVE_DAYS = 7
RATIO_THRESH = 2.0
EPS = 1e-9
NOW = int(time.time())


def length_to_sec(s):
    try:
        parts = [int(p) for p in str(s).split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
    except Exception:
        pass
    return ""


def acc_hash(mid):
    return hashlib.md5(("yym-salt-" + str(mid)).encode("utf-8")).hexdigest()[:12]


def norm_title(t):
    return "".join((t or "").split()).lower()


def main():
    files = sorted(RAW.glob("mid_*.json"))
    seen_bvid, seen_title = set(), set()
    dup_bvid = dup_title = 0
    rows_out = []
    stat = {"accounts": 0, "raw": 0, "dedup": 0, "no_hist": 0, "young": 0, "kept": 0, "pos": 0}

    for fp in files:
        j = json.load(open(fp, encoding="utf-8"))
        mid = j["mid"]
        recs = j.get("rows", [])
        stat["accounts"] += 1
        stat["raw"] += len(recs)
        # 按发布时间升序（早 -> 晚）
        recs = sorted(recs, key=lambda r: r.get("created", 0))

        hist_play = []
        for rec in recs:
            bvid = rec.get("bvid", "")
            title = (rec.get("title") or "").strip()
            nt = norm_title(title)
            if bvid in seen_bvid or nt in seen_title:
                dup_bvid += (bvid in seen_bvid)
                dup_title += (nt in seen_title)
                stat["dedup"] += 1
                continue
            seen_bvid.add(bvid)
            seen_title.add(nt)

            # 观察窗：剔除发布不满 7 天
            pub = rec.get("created", 0)
            if (NOW - pub) / 86400.0 < OBSERVE_DAYS:
                stat["young"] += 1
                continue

            play = float(rec.get("play") or 0)
            # 尺子：此前最近 20 条（不含本条）
            if len(hist_play) < HIST:
                stat["no_hist"] += 1
                hist_play.append(play)
                continue
            median = statistics.median(hist_play[-HIST:])
            ratio = play / (median + EPS)
            label = 1 if ratio >= RATIO_THRESH else 0
            stat["kept"] += 1
            stat["pos"] += label

            import datetime
            pub_hour = datetime.datetime.fromtimestamp(pub).hour
            rows_out.append({
                "sample_id": f"yym{len(rows_out)+1:05d}",
                "account_hash": acc_hash(mid),
                "title": title,
                "eng_7d": int(play),
                "acct_hist_median_eng": round(median, 1),
                "ratio": round(ratio, 3),
                "pubdate": pub,
                "collect_date": NOW,
                "label": label,
                "title_len": len(title),
                "pub_hour": pub_hour,
                "duration_sec": length_to_sec(rec.get("length")),
                "category": rec.get("typeid", ""),
                "tag_track": "",       # 留空，待人工标注
                "tag_audience": "",    # 留空，待人工标注
                "tag_emotion": "",     # 留空，待人工标注
                "x_feature_list": "title;title_len;pub_hour;duration_sec;category;acct_hist_median_eng",
            })
            hist_play.append(play)

    cols = list(rows_out[0].keys()) if rows_out else []
    out = CLEAN / "analysis_table.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows_out)

    print("统计:", json.dumps(stat, ensure_ascii=False))
    print("去重: bvid重复", dup_bvid, "标题重复", dup_title)
    print("产出:", out, "有效样本", len(rows_out), "正例", stat["pos"],
          f"({stat['pos']/len(rows_out)*100:.1f}%)" if rows_out else "")


if __name__ == "__main__":
    main()
