# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""2026 年内、模型知识截止之后必须知道的事件（每条带可核查来源）.

为什么单独一份：论文和 RSS 是"面"，事件是"点"。训练语料里最容易被问倒的正是
点——"巴菲特什么时候去世的""他前面几步是怎么退的"。这类事实错了比不知道更糟，
所以每条都绑源站 URL，且只写源里明说的，不补细节。
"""
from __future__ import annotations

import json
import os

EVENTS = [
    {
        "date": "2025-11-10", "topic": "巴菲特",
        "title": "巴菲特发布谢幕信，交棒进入倒计时",
        "fact": "沃伦·巴菲特发布致股东信，明确交班安排，市场视为其退休进程的起点。",
        "source": "https://www.globalpeople.com.cn/305967/306116/index.html",
        "tier": "medium",
    },
    {
        "date": "2025-12-31", "topic": "巴菲特",
        "title": "巴菲特卸任伯克希尔-哈撒韦 CEO，格雷格·阿贝尔接任",
        "fact": "2025 年 12 月 31 日，巴菲特卸任 CEO，由格雷格·阿贝尔（Greg Abel）接任。",
        "source": "https://www.globalpeople.com.cn/305967/306116/index.html",
        "tier": "medium",
    },
    {
        "date": "2026-07-14", "topic": "巴菲特",
        "title": "巴菲特宣布八年内清仓伯克希尔股份",
        "fact": "巴菲特宣布计划在八年内逐步出清所持伯克希尔-哈撒韦股份。",
        "source": "https://www.cls.cn/subject/1359",
        "tier": "medium",
    },
    {
        "date": "2026-09-18", "topic": "巴菲特",
        "title": "巴菲特卸任董事长，霍华德·巴菲特接任",
        "fact": "巴菲特卸任伯克希尔-哈撒韦董事长，由霍华德·巴菲特（Howard Buffett）接任。",
        "source": "https://www.cls.cn/subject/1359",
        "tier": "medium",
    },
    {
        "date": "2026-12-01", "topic": "巴菲特",
        "title": "巴菲特去世，终年 96 岁",
        "fact": "当地时间 12 月 1 日，伯克希尔-哈撒韦公告：沃伦·巴菲特当日逝世，终年 96 岁。",
        "source": "http://news.cnr.cn/native/gd/kx/20261202/t20261202_527889398.shtml",
        "tier": "high",
    },
    {
        "date": "2025-12-03", "topic": "年度字词",
        "title": "《咬文嚼字》发布 2025 年十大流行语",
        "fact": "十大流行语为：具身智能、活人感、××基础××不基础、谷子、赛博对账、数字游民、苏超、预制××、韧性、从从容容游刃有余匆匆忙忙连滚带爬。",
        "source": "http://www.chinanews.com.cn/cul/2025/12-03/10526194.shtml",
        "tier": "high",
    },
    {
        "date": "2025-12-12", "topic": "年度字词",
        "title": "国家语言资源监测与研究中心发布 2025 年度十大流行语",
        "fact": "十大为：DeepSeek、敬自己一杯、助我破鼎、××基础××不基础、千百次练习只为这一刻、情绪价值、如何呢又能怎、村咖、来财、浪浪山小妖怪。",
        "source": "https://www.thepaper.cn/newsDetail_forward_32162065",
        "tier": "high",
    },
    {
        "date": "2026-12-01", "topic": "年度字词",
        "title": "《咬文嚼字》发布 2026 年十大流行语",
        "fact": "十大为：词元、手搓、××友好型、新大众××、夯爆了、不烧心、中国购物开箱（China Haul）、大结果、一人公司、中式DNA觉醒；“画地为牢”只是热梗，未入选。",
        "source": "https://m.weibo.cn/detail/5371713786216532",
        "tier": "high",
    },
]


def build(out: str = "corpus/curated/events.jsonl") -> dict:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for e in EVENTS:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    return {"total": len(EVENTS),
            "high": sum(e["tier"] == "high" for e in EVENTS),
            "out": out}


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=2))
