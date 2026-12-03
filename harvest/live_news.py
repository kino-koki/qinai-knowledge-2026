# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""只抓"活着"的 RSS：中新网滚动/财经/社会/国际/国内.

为什么单独一条：人民网四个 feed 实抓回来含 2016 年的归档（50 条），说明那些
feed 已经停止更新、只是没下线。判断一个 feed 是否可用，看**最新一条的日期**，
不看 HTTP 200。这里只保留 since 之后的条目，并在结束时打印每个 feed 的
最新日期，让这件事可复核。
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harvest.sources import harvest_rss, write_jsonl  # noqa: E402

FEEDS = {
    "chinanews_scroll": "https://www.chinanews.com.cn/rss/scroll-news.xml",
    "chinanews_finance": "https://www.chinanews.com.cn/rss/finance.xml",
    "chinanews_society": "https://www.chinanews.com.cn/rss/society.xml",
    "chinanews_world": "https://www.chinanews.com.cn/rss/world.xml",
    "chinanews_china": "https://www.chinanews.com.cn/rss/china.xml",
}


def main(since: str = "2020-01-01", out: str = "corpus/raw/news_2026.jsonl") -> dict:
    until = time.strftime("%Y-%m-%d")
    recs = [r for r in harvest_rss(FEEDS, until, max_items=600)
            if str(r["date"]) >= since]
    per = {}
    for r in recs:
        per[r["venue"]] = per.get(r["venue"], 0) + 1
    n = write_jsonl(recs, out)
    return {"fetched": len(recs), "written": n, "per_feed": per,
            "newest": max((r["date"] for r in recs), default=None), "out": out}


if __name__ == "__main__":
    import json
    print(json.dumps(main(), ensure_ascii=False, indent=2))
