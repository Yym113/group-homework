"""用 Python 给「新样本」打分：发布前初筛分类器的命令行入口。

模型参数来自开发集训练、由 scripts/export_demo_params.py 导出的 results/demo_params.json；
本脚本用标准库实现与网页 results/demo_estimator.html 完全相同的打分公式：
    s = 截距 + Σ 数值项系数 × (x − 均值) / 标准差 + Σ 类别项系数
    score = sigmoid(s)，score ≥ 阈值（0.60）→ 建议优先打磨，否则常规排期。
不依赖第三方库，可离线运行。

用法：
    py -3.12 scripts/predict.py                    # 跑 3 条内置示例
    py -3.12 scripts/predict.py --title "..." --hist 1200 --duration 240 --hour 18 \
        --category 182 --track 影视解说 --audience 影迷剧粉 --emotion 好奇
    py -3.12 scripts/predict.py --csv 新样本.csv    # 批量打分
        CSV 列（与 data/clean/analysis_table.csv 一致，可只留用到的列）：
        title（可选，用于数标题字数）、title_len、pub_hour、duration_sec、
        category、tag_track、tag_audience、tag_emotion、acct_hist_median_eng
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PARAMS_PATH = BASE / "results" / "demo_params.json"

DEFAULTS = {
    "pub_hour": 18.0,
    "duration_sec": 240.0,
    "category": "182",
    "tag_track": "影视解说",
    "tag_audience": "影迷剧粉",
    "tag_emotion": "好奇",
}


def load_params() -> dict:
    with open(PARAMS_PATH, encoding="utf-8") as f:
        return json.load(f)


def tier_of(hist: float, terciles: list[float]) -> str:
    q1, q2 = terciles
    if hist <= q1:
        return "小号"
    if hist <= q2:
        return "中号"
    return "大号"


def score_one(P: dict, *, title: str | None, title_len: float, hist: float,
              hour: float, duration: float, category: str, track: str,
              audience: str, emotion: str) -> dict:
    """返回分数、判定、贡献清单；公式与 demo_estimator.html 的 compute() 一致。"""
    x = {
        "title_len": float(title_len),
        "pub_hour": float(hour),
        "duration_log": math.log1p(float(duration)),
        "hist_log": math.log1p(float(hist)),
    }
    s = float(P["intercept"])
    contrib = []
    for key, f in P["numeric"].items():
        c = f["coef"] * (x[key] - f["mean"]) / f["scale"]
        s += c
        contrib.append((f["label"], c))
    for key, val in (("category", category), ("tag_track", track),
                     ("tag_audience", audience), ("tag_emotion", emotion)):
        f = P["categorical"][key]
        c = f["coefs"].get(str(val), 0.0)
        s += c
        contrib.append((f["label"] + "·" + str(val), c))
    contrib.sort(key=lambda t: -abs(t[1]))
    score = 1.0 / (1.0 + math.exp(-s))
    hit = score >= float(P["threshold"])
    return {
        "score": score,
        "hit": hit,
        "threshold": float(P["threshold"]),
        "contrib": contrib,
        "tier": tier_of(float(hist), P["account_terciles"]),
    }


def render(row: dict, r: dict, P: dict) -> str:
    lines = []
    head = f"标题：{row['title']}" if row.get("title") else f"（无标题，按标题字数 {int(row['title_len'])} 字）"
    lines.append(head)
    lines.append(
        f"输入：标题字数 {int(row['title_len'])} ｜ 时段 {row['pub_hour']:g} 点 ｜ 时长 {row['duration_sec']:g}s"
        f" ｜ 历史中位 {row['hist']:,.0f}（{r['tier']}档）"
    )
    lines.append(
        f"标签：分区 {row['category']} ｜ 赛道 {row['tag_track']} ｜ 受众 {row['tag_audience']} ｜ 情绪 {row['tag_emotion']}"
    )
    verdict = "建议优先打磨" if r["hit"] else "常规排期"
    lines.append(f"分数 {r['score']:.2f}（阈值 {r['threshold']:.2f}）→ {verdict}")
    lines.append("主要依据（对分数的贡献，正号推高、负号拉低）：")
    for label, c in r["contrib"][:4]:
        lines.append(f"  {c:+.2f}  {label}")
    if r["tier"] == "小号" and r["hit"]:
        lines.append("⚠ 小号高分误报率 91.7%，须人工复核，不可直接立项")
    if r["tier"] == "大号" and not r["hit"]:
        lines.append("⚠ 大号在测试集 7 条正例全部漏报，大号低分不直接淘汰、转人工")
    lines.append("提醒：分数只在同账号/同体量段内排序，不跨账号比较；最终由编辑拍板。")
    return "\n".join(lines)


def row_from_args(a) -> dict:
    title = (a.title or "").strip() or None
    title_len = a.title_len if a.title_len is not None else (len(title) if title else 28)
    return {
        "title": title,
        "title_len": title_len,
        "hist": a.hist,
        "pub_hour": a.hour if a.hour is not None else DEFAULTS["pub_hour"],
        "duration_sec": a.duration if a.duration is not None else DEFAULTS["duration_sec"],
        "category": a.category or DEFAULTS["category"],
        "tag_track": a.track or DEFAULTS["tag_track"],
        "tag_audience": a.audience or DEFAULTS["tag_audience"],
        "tag_emotion": a.emotion or DEFAULTS["tag_emotion"],
    }


def row_from_csv(d: dict) -> dict:
    def g(*names):
        for n in names:
            if n in d and str(d[n]).strip() != "":
                return d[n]
        return None

    title = (g("title") or "").strip() or None
    tlen = g("title_len")
    if tlen is None:
        tlen = len(title) if title else 0
    hist = g("acct_hist_median_eng", "hist")
    if hist is None:
        raise ValueError("CSV 缺少 acct_hist_median_eng（账号历史中位播放）列")
    return {
        "title": title,
        "title_len": float(tlen),
        "hist": float(hist),
        "pub_hour": float(g("pub_hour", "hour") or DEFAULTS["pub_hour"]),
        "duration_sec": float(g("duration_sec", "duration") or DEFAULTS["duration_sec"]),
        "category": str(g("category") or DEFAULTS["category"]),
        "tag_track": str(g("tag_track") or DEFAULTS["tag_track"]),
        "tag_audience": str(g("tag_audience") or DEFAULTS["tag_audience"]),
        "tag_emotion": str(g("tag_emotion") or DEFAULTS["tag_emotion"]),
    }


EXAMPLES = [
    {"title": "《流浪地球3》预告逐帧拆解：这3个细节意味着什么？", "title_len": 24, "hist": 1200.0, "pub_hour": 18.0, "duration_sec": 240.0},
    {"title": "为什么年轻人开始重新看老电影了？", "title_len": 16, "hist": 15000.0, "pub_hour": 18.0, "duration_sec": 240.0},
    {"title": "某大号新片解说：…", "title_len": 12, "hist": 350000.0, "pub_hour": 18.0, "duration_sec": 240.0},
]


def main() -> int:
    ap = argparse.ArgumentParser(description="发布前初筛分类器：用 Python 给新样本打分（与网页演示同公式）")
    ap.add_argument("--csv", help="批量打分：CSV 文件路径（列名同 analysis_table）")
    ap.add_argument("--title", help="视频标题（用于计算标题字数）")
    ap.add_argument("--title-len", type=float, help="标题字数（不给 title 时可直接给数字）")
    ap.add_argument("--hist", type=float, help="账号此前 20 条播放中位数")
    ap.add_argument("--hour", type=float, help="发布时段（0–23，默认 18）")
    ap.add_argument("--duration", type=float, help="视频时长秒（默认 240）")
    ap.add_argument("--category", help="内容分区（默认 182）")
    ap.add_argument("--track", help="赛道标签（默认 影视解说）")
    ap.add_argument("--audience", help="受众标签（默认 影迷剧粉）")
    ap.add_argument("--emotion", help="情绪钩子标签（默认 好奇）")
    a = ap.parse_args()

    P = load_params()
    rows = []
    if a.csv:
        with open(a.csv, encoding="utf-8-sig", newline="") as f:
            for d in csv.DictReader(f):
                rows.append(row_from_csv(d))
    elif a.hist is not None:
        rows = [row_from_args(a)]
    else:
        rows = [
            {"title": e["title"], "title_len": float(e["title_len"]), "hist": float(e["hist"]),
             "pub_hour": float(e["pub_hour"]), "duration_sec": float(e["duration_sec"]),
             "category": DEFAULTS["category"], "tag_track": DEFAULTS["tag_track"],
             "tag_audience": DEFAULTS["tag_audience"], "tag_emotion": DEFAULTS["tag_emotion"]}
            for e in EXAMPLES
        ]

    for i, row in enumerate(rows, 1):
        r = score_one(P, title=row["title"], title_len=row["title_len"], hist=row["hist"],
                      hour=row["pub_hour"], duration=row["duration_sec"], category=row["category"],
                      track=row["tag_track"], audience=row["tag_audience"], emotion=row["tag_emotion"])
        print(f"--- 样本 {i} ---")
        print(render(row, r, P))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
