# -*- coding: utf-8 -*-
"""
三维标签自动预标（初稿，需人工复核）
====================================
只根据标题文本关键词/句式给 赛道 / 受众 / 情绪 三个维度预填初稿，
不读取、不依赖播放量或 label（保持盲标）。
可复现：python scripts/auto_tag.py [标注表路径]

设计说明：
- 这是"规则式自动预标"，好处是快、可复现、可解释；缺点是粗糙，
  因此只作为初稿，最终标签由三名组员人工复核后确认。
- 已人工确认的条目（tag_track 非空）不会被覆盖。
- 词表与 annotation/标注说明.md 保持一致。
"""
import csv
import re
import sys
import random
import os

TRACK = ["影视解说", "影视混剪", "情感治愈", "生活vlog", "知识科普", "搞笑段子", "其他"]
AUDIENCE = ["泛大众", "影迷剧粉", "年轻女性", "学生", "宝妈", "职场人", "其他"]
EMOTION = ["好奇", "共鸣", "治愈", "爽感", "怀旧", "悬念", "愤怒", "无明显钩子"]


def has(t, words):
    return any(w in t for w in words)


def pred_track(t):
    # vlog / 旅行记录
    if has(t, ["vlog", "Vlog", "VLOG", "旅行日记", "青甘大环线", "生活记录"]):
        return "生活vlog"
    # 搞笑/喜剧为主
    if has(t, ["爆笑", "搞笑", "沙雕", "恶搞", "无厘头", "喜剧", "笑嘎", "离谱搞笑", "又土又好笑", "怼人", "嘴炮"]):
        return "搞笑段子"
    # 纯语录/金句/文学台词/情感文案 -> 情感治愈
    if has(t, ["语录", "文案", "台词", "丨", "余华", "简媜", "文学", "古诗", "哪句话",
               "笔下的", "句子", "独白", "写道", "说过", "摘抄", "救赎", "意难平",
               "清醒", "三观", "自爱", "好事发生", "原谅这个世界", "难的日子",
               "惊艳", "扎心", "自自自", "自爱时间", " Carry"]):
        return "情感治愈"
    # 影视资源合集 / 电影 / 剧集 / 解说 / 动画 / 剧情向
    if (has(t, ["《", "》", "电影", "剧", "动画", "解说", "拉片", "拆解", "盘点",
                "集全", "未删", "4k", "4K", "中字", "修复", "reaction", "REACTION",
                "蓝光", "超清", "全集", "神作", "影史", "导演", "童话", "越狱",
                "豆瓣", "奇幻", "大逃亡", "重生", "赛车", "怪物", "丧尸", "外星",
                "宇宙", "章", "天花板", "深渊", "谋", "逃", "杀", "对决", "大片"])):
        return "影视解说"
    # 纯引号金句
    if re.match(r"^[“\"'].*[”\"']", t):
        return "情感治愈"
    return "其他"


def pred_audience(t):
    # 硬核影迷向
    if has(t, ["万字拉片", "拉片式拆解", "拉片拆解", "硬核影史", "影史", "考古",
               "冷门神作", "特效大师", "导演", "巅峰之作", "逐帧", "深度解析"]):
        return "影迷剧粉"
    if has(t, ["宝妈", "带娃", "育儿", "亲子"]):
        return "宝妈"
    if has(t, ["学生", "校园", "高考", "考研"]):
        return "学生"
    if has(t, ["职场", "打工人", "上班"]):
        return "职场人"
    return "泛大众"


def pred_emotion(t):
    # 悬念：疑问/反转/真相/暗藏
    if has(t, ["为啥", "为什么", "真相", "谜", "竟", "居然", "背后", "看懂了吗",
               "没头没尾", "细思极恐", "暗藏", "索命", "反转", "诡", "悬疑", "消失",
               "失踪", "到底", "谁是", "藏", "愿望还是欲望", "什么才是"]):
        return "悬念"
    # 爽感：反杀/逆袭/复仇/打脸/搞笑逗乐
    if has(t, ["反杀", "逆袭", "复仇", "打脸", "降维打击", "碾压", "杀光",
               "爆笑", "搞笑", "沙雕", "恶搞", "无厘头", "暴打", "血洗", "爽", "怼"]):
        return "爽感"
    # 治愈：温柔/安静/救赎/灵魂（金句语录优先归治愈/共鸣）
    if has(t, ["治愈", "温柔", "安静", "幸福", "救赎", "温暖", "灵魂", "岁月",
               "时光", "相伴", "柔软", "爱", "光", "花", "诗", "童年", "平静",
               "好事发生", "原谅", "自爱", "纸巾", "三观", "清醒"]):
        return "治愈"
    # 共鸣：人生/青春/遗憾/扎心/现实
    if has(t, ["扎心", "共鸣", "人生", "青春", "遗憾", "意难平", "想念", "回忆",
               "长大", "现实", "年少", "陪伴", "孤独", "失败", "开始", "说服力",
               "难的日子", "熬过来", "惊艳", "独独"]):
        return "共鸣"
    # 好奇：好奇设定/猎奇/新片/脑洞
    if has(t, ["外星", "丧尸", "怪兽", "穿越", "脑洞", "平行宇宙", "最新",
               "2026", "如果", "你有", "试过", "什么", "谁", "终极", "极限",
               "神秘", "奇", "怪物", "巨兽", "恐龙", "机械", "机器人", "拉片",
               "拆解", "你好奇", "震撼"]):
        return "好奇"
    # 怀旧：年代/经典/老片
    if has(t, ["1969", "70年代", "80年代", "90年代", "60年代", "经典", "考古",
               "回忆杀", "巅峰", "无法复刻", "老"]):
        return "怀旧"
    # 愤怒
    if has(t, ["愤怒", "气炸", "渣男", "暴行", "惨", "欺骗", "毁了"]):
        return "愤怒"
    # 资源罗列 / 无明显钩子
    return "无明显钩子"


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else r"E:\wookbuddy\标题爆款预测\annotation\标注表_袁玉明.csv"
    with open(path, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        cols = r.fieldnames
        rows = list(r)

    pre = 0
    for row in rows:
        if row.get("tag_track"):  # 已人工确认，不覆盖
            continue
        t = row["title"]
        row["tag_track"] = pred_track(t)
        row["tag_audience"] = pred_audience(t)
        row["tag_emotion"] = pred_emotion(t)
        pre += 1

    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    print(f"自动预标 {pre} 条（已人工确认的 {len(rows)-pre} 条保留不动），总计 {len(rows)} 条")
    print("赛道分布:", dict(Counter(r["tag_track"] for r in rows)))
    print("受众分布:", dict(Counter(r["tag_audience"] for r in rows)))
    print("情绪分布:", dict(Counter(r["tag_emotion"] for r in rows)))


if __name__ == "__main__":
    main()
