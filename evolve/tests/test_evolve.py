# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""四条闸 + 分发器的硬测试（不联网，全部用假数据）."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from evolve.runtime import dispatch, should_learn, stage, TOOLS   # noqa: E402


def test_should_learn_gates():
    good = {"claim": "国务院办公厅 2025 年 11 月 4 日发布 2026 年部分节假日安排的通知，"
                     "明确元旦、春节、清明、劳动、端午、中秋、国庆的调休日期。",
            "source_url": "https://www.gov.cn/zhengce/content/202511/content_7047090.htm"}
    assert should_learn(good)["ok"]
    assert should_learn({**good, "source_url": ""})["reason"] == "no_source"
    assert should_learn({**good, "claim": "太短了"})["reason"] == "too_short"
    assert should_learn({**good, "claim": good["claim"] + "代孕"} )["reason"] == "blocked_topic"


def test_duplicate_rejected():
    good = {"claim": "市场监管总局 2026 年 11 月发布关于平台经济合规经营的指导意见，"
                     "要求平台在三十日内完成自查并报送整改清单。",
            "source_url": "https://example.gov.cn/a"}
    fp = should_learn(good)["fp"]
    assert should_learn(good, seen={fp})["reason"] == "duplicate"
    assert should_learn(good, seen={good["source_url"]})["reason"] == "duplicate"


def test_dispatch_append_is_gated_and_dry_by_default():
    good = {"claim": "教育部 2026 年 12 月 2 日发布意见，提出到 2030 年县域义务教育"
                     "优质均衡覆盖面达到百分之九十以上。",
            "source_url": "https://www.gov.cn/zhengce/202612/content_7087837.htm"}
    r = dispatch({"name": "corpus_append", "arguments": good})
    assert r["accepted"] and r["staged"] is None                 # 默认不落盘
    bad = dispatch({"name": "corpus_append",
                    "arguments": {"claim": "听说", "source_url": "https://x.y"}})
    assert not bad["accepted"] and bad["reason"] == "too_short"
    with tempfile.TemporaryDirectory() as td:
        old = os.getcwd()
        os.chdir(td)
        try:
            r = dispatch({"name": "corpus_append", "arguments": good},
                         allow_write=True)
            assert r["staged"] and os.path.exists(r["staged"])
        finally:
            os.chdir(old)


def test_tool_schema_names():
    names = [t["function"]["name"] for t in TOOLS]
    assert names == ["web_search", "web_fetch", "corpus_append", "memory_note"]
    for t in TOOLS:
        assert t["function"]["parameters"]["required"]


def test_distill_prefers_sentences_with_query_terms():
    from evolve.loop import distill
    hits = [({"url": "https://e.cn/1", "title": "t"},
             "导航 首页 字号。" * 4 +
             "国务院办公厅发布 2026 年部分节假日安排的通知，明确春节放假九天，"
             "国庆放假七天，调休日期一并列出。" * 2)]
    rec = distill("2026 节假日安排", hits)
    assert rec and "国务院办公厅" in rec["text"]
    assert rec["source_url"] == "https://e.cn/1"
