# -*- coding: utf-8 -*-
"""
B站标题爆款预测 —— Python 实时打分器
模型参数由 Python 在开发集(857条)上训练得到，本脚本用纯 Python 复现网页的同款计算。
老师报任何数字，逐项输入，Python 当场算出分数、判定依据与人工复核风险提示。
"""
import math, json, sys

P = json.loads(r"""{"model": "context_lr", "threshold": 0.6, "intercept": -0.5318368841809403, "trained_on": {"rows": 857, "positives": 238, "date": "开发集（按时间前 80%）"}, "numeric": {"title_len": {"label": "标题字数", "mean": 30.247374562427073, "scale": 10.921142854654377, "coef": -0.3030473153302711}, "pub_hour": {"label": "发布时段（点）", "mean": 14.96149358226371, "scale": 4.184726533352405, "coef": -0.024827187191684013}, "duration_log": {"label": "视频时长（取对数）", "mean": 7.312618365623538, "scale": 1.9975570049912665, "coef": 0.5618752324098687}, "hist_log": {"label": "账号历史中位互动（取对数）", "mean": 10.739575725771989, "scale": 2.0756469323806814, "coef": -1.3763218840870997}}, "categorical": {"category": {"label": "内容分区", "categories": ["182", "183", "184", "21", "228", "24", "242", "250", "261", "29", "71"], "counts": {"182": 325, "183": 184, "184": 44, "21": 118, "228": 177, "24": 1, "242": 4, "250": 1, "261": 1, "29": 1, "71": 1}, "coefs": {"182": 2.0350472422592754, "183": -1.4937279497526987, "184": -0.5806386654975432, "21": 0.3160754155596232, "228": 1.1206461504187837, "24": -0.07930604831468431, "242": -0.6450131133263024, "250": -0.1267344332573342, "261": -0.08190250248924275, "29": -0.33197965450207445, "71": -0.27745422674236725}}, "tag_track": {"label": "赛道标签", "categories": ["其他", "影视混剪", "影视解说", "情感治愈", "搞笑段子", "生活vlog", "知识科普"], "counts": {"其他": 96, "影视混剪": 86, "影视解说": 372, "情感治愈": 259, "搞笑段子": 33, "生活vlog": 5, "知识科普": 6}, "coefs": {"其他": 0.38480092041297725, "影视混剪": 0.22167768730924362, "影视解说": 0.09784801860489688, "情感治愈": -0.4432775687344239, "搞笑段子": 0.6803397188289871, "生活vlog": -0.8002645322006482, "知识科普": -0.28611202986560663}}, "tag_audience": {"label": "受众标签", "categories": ["学生", "宝妈", "年轻女性", "影迷剧粉", "泛大众", "职场人"], "counts": {"学生": 12, "宝妈": 1, "年轻女性": 149, "影迷剧粉": 367, "泛大众": 322, "职场人": 6}, "coefs": {"学生": -0.0766866693632801, "宝妈": 0.45060380140540723, "年轻女性": 0.0474959336981263, "影迷剧粉": -0.4385063791572042, "泛大众": -0.3042335758359707, "职场人": 0.17633910360835037}}, "tag_emotion": {"label": "情绪钩子标签", "categories": ["共鸣", "好奇", "怀旧", "悬念", "愤怒", "无明显钩子", "治愈", "爽感"], "counts": {"共鸣": 212, "好奇": 179, "怀旧": 44, "悬念": 93, "愤怒": 1, "无明显钩子": 190, "治愈": 80, "爽感": 58}, "coefs": {"共鸣": -0.13188070292260481, "好奇": 0.5636610713780721, "怀旧": 0.10015810457980441, "悬念": -0.1759438832505182, "愤怒": -0.3058310295391044, "无明显钩子": -0.06382036825451098, "治愈": -0.31128164478001563, "爽感": 0.17995066714430633}}}, "account_terciles": [1334.5, 20056.0], "account_terciles_note": "测试集三分位（小号 ≤q1，中号 q1–q2，大号 >q2），与 audit_group_fairness.csv 同口径", "note": "仅上下文 LR：X = title_len, pub_hour, log1p(duration_sec), log1p(acct_hist_median_eng), category, tag_track, tag_audience, tag_emotion；不含标题文本语义"}""")
TH = P["threshold"]

def compute(title, hist, hour, dur, cat, track, audience, emotion):
    x = {
        "title_len": len(title),
        "pub_hour": hour,
        "duration_log": math.log1p(dur),
        "hist_log": math.log1p(hist),
    }
    s = P["intercept"]
    contrib = []
    for k, f in P["numeric"].items():
        c = f["coef"] * (x[k] - f["mean"]) / f["scale"]
        s += c
        contrib.append((f["label"], c))
    for key, val in [("category", cat), ("tag_track", track),
                     ("tag_audience", audience), ("tag_emotion", emotion)]:
        f = P["categorical"][key]
        c = f["coefs"].get(val, 0)
        s += c
        contrib.append((f["label"] + "·" + val, c))
    score = 1 / (1 + math.exp(-s))
    return score, s, contrib

def risk_of(hist):
    q1, q2 = P["account_terciles"]
    if hist <= q1:
        return ("小号组", "误报率 91.7%——容易把小号选题判成“会爆”，这个高分务必人工复核，别直接下结论。")
    if hist <= q2:
        return ("中号组", "误报率 40.8%、漏报率 40.0%，表现居中；请结合内容质量与账号近况一起判断。")
    return ("大号组", "7 条正例全部漏报（召回为 0）——容易低估大号，分数不宜跨账号比较；内容够强就别因低分放弃。")

def show(title, hist, hour, dur, cat, track, audience, emotion):
    score, s, contrib = compute(title, hist, hour, dur, cat, track, audience, emotion)
    hit = score >= TH
    print()
    print("=" * 56)
    print("标题：" + title)
    print("Python 原始线性得分 s = %.6f" % s)
    print("Python 判定分数    = %.4f（网页显示 %.2f）" % (score, score))
    print("阈值               = %.2f" % TH)
    print("判定               = %s" % ("高于阈值 · 建议优先打磨" if hit else "低于阈值 · 建议常规排期"))
    print("-" * 56)
    print("判断依据（贡献最大的 4 项）：")
    for label, c in sorted(contrib, key=lambda t: abs(t[1]), reverse=True)[:4]:
        print("   %-22s %+.4f" % (label, c))
    g, risk = risk_of(hist)
    print("-" * 56)
    print("人工复核风险提示   = %s：%s" % (g, risk))
    print("=" * 56)
    return score

def sel(prompt, options, default=None):
    print("\n" + prompt)
    for i, o in enumerate(options, 1):
        mark = "  <=默认" if o == default else ""
        print("   %2d. %s%s" % (i, o, mark))
    raw = input("输入序号（回车用默认）：").strip()
    if not raw:
        return default if default is not None else options[0]
    try:
        idx = int(raw)
        if 1 <= idx <= len(options):
            return options[idx - 1]
    except ValueError:
        pass
    return default if default is not None else options[0]

def main():
    print("B站标题爆款预测 —— Python 实时打分器")
    print("（模型参数由 Python 训练，本脚本用纯 Python 现场计算）")

    # 自检：证明与网页一致
    print("\n[自检] 三个内置示例，验证与网页显示一致：")
    demo = [
        ("《哪吒之魔童降世》为什么能拿50亿票房？", 1200, 18, 240, "182", "影视解说", "影迷剧粉", "好奇"),
        ("深夜一个人吃饭，突然想起小时候的那碗面", 350000, 21, 95, "183", "情感治愈", "泛大众", "无明显钩子"),
        ("3分钟搞懂排序算法：程序员面试必看", 15000, 12, 180, "228", "知识科普", "学生", "无明显钩子"),
    ]
    for i, d in enumerate(demo, 1):
        sc = compute(*d)[0]
        print("   示例%s -> %.2f" % ("ABC"[i-1], sc))

    print("\n" + "#" * 56)
    print("# 操作很简单：屏幕问一项，你敲一项，敲完按回车")
    print("#   老师报什么就敲什么；不知道的直接按回车，用默认值")
    print("#" * 56)

    title = input("\n[1/8] 标题（例如：老师刚报的那句）：").strip()
    def num(prompt, default):
        raw = input(prompt).strip()
        try:
            return float(raw)
        except ValueError:
            return default
    hist = num("[2/8] 账号历史中位互动（如 1200）：", 30000)
    hour = num("[3/8] 发布时段 0-23（如 18）：", 18)
    dur  = num("[4/8] 视频时长秒数（如 240）：", 180)

    cats = sorted(P["categorical"]["category"]["categories"])
    cat = sel("[5/8] 内容分区：", cats, "182")
    tracks = P["categorical"]["tag_track"]["categories"]
    track = sel("[6/8] 赛道标签：", tracks, "影视解说")
    auds = P["categorical"]["tag_audience"]["categories"]
    audience = sel("[7/8] 受众标签：", auds, "影迷剧粉")
    emos = P["categorical"]["tag_emotion"]["categories"]
    emotion = sel("[8/8] 情绪钩子标签：", emos, "好奇")

    show(title, hist, hour, dur, cat, track, audience, emotion)
    input("\n按回车退出……")

if __name__ == "__main__":
    main()
