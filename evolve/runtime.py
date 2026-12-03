# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""模型侧的联网接口：让模型自己决定"要不要查、查到了要不要学".

训练完之后，模型输出一个工具调用（JSON），宿主用 ``dispatch`` 执行并把观察结果
回灌。四个工具，刻意少：

| 工具 | 作用 | 为什么需要 |
|---|---|---|
| ``web_search`` | 搜 | 遇到知识截止之后的事，先搜 |
| ``web_fetch`` | 读某一页 | 搜索摘要不够时下钻 |
| ``corpus_append`` | 把一条带出处的事实写进待训区 | **自进化**的落点 |
| ``memory_note`` | 记一条"我不知道 X" | 下一轮采集的种子 |

``corpus_append`` 不是想写就写：先过 :func:`should_learn` 四道闸（有出处、够长、
不是重复、不含成人/谣言词），过了才落 ``staging/``，再由离线训练消费。**推理时
绝不直接改权重**——那是"自进化"变成"自污染"的最短路径。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from typing import Dict, List, Optional

from .loop import fetch_text, load_state, save_state, web_search

TOOLS: List[Dict] = [
    {"type": "function", "function": {
        "name": "web_search", "description": "搜索互联网，返回标题/链接/摘要",
        "parameters": {"type": "object", "properties": {
            "q": {"type": "string"}}, "required": ["q"]}}},
    {"type": "function", "function": {
        "name": "web_fetch", "description": "抓取一个网页的正文（≤4000 字）",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "corpus_append",
        "description": "把一条查证过的事实写入待训区（不直接改权重）",
        "parameters": {"type": "object", "properties": {
            "claim": {"type": "string"}, "source_url": {"type": "string"},
            "question": {"type": "string"}},
            "required": ["claim", "source_url"]}}},
    {"type": "function", "function": {
        "name": "memory_note", "description": "记下自己不知道的问题，供下一轮采集",
        "parameters": {"type": "object", "properties": {
            "q": {"type": "string"}}, "required": ["q"]}}},
]

BLOCK = ("色情", "裸", "约炮", "赌博", "代孕", "枪支", "毒品", "开票", "洗钱")
MIN_CHARS = 40


def should_learn(rec: Dict, seen: Optional[set] = None) -> Dict:
    """四道闸，任何一道不过就拒收，并说清为什么（训练数据要能追责）."""
    claim = (rec.get("claim") or "").strip()
    src = (rec.get("source_url") or "").strip()
    if not src.startswith("http"):
        return {"ok": False, "reason": "no_source"}
    if len(claim) < MIN_CHARS:
        return {"ok": False, "reason": "too_short"}
    if any(w in claim for w in BLOCK):
        return {"ok": False, "reason": "blocked_topic"}
    fp = hashlib.sha1(f"{src}|{claim[:60]}".encode()).hexdigest()[:16]
    if seen and (fp in seen or src in seen):
        return {"ok": False, "reason": "duplicate", "fp": fp}
    return {"ok": True, "fp": fp}


def stage(rec: Dict, root: str = "corpus/evolve/staging") -> Dict:
    """落待训区；调用方必须先用 should_learn 过闸."""
    os.makedirs(root, exist_ok=True)
    day = time.strftime("%Y-%m-%d")
    path = os.path.join(root, f"{day}.jsonl")
    row = {"kind": "evolve_staged", "date": day,
           "question": rec.get("question") or "", "claim": rec["claim"],
           "source_url": rec["source_url"],
           "messages": [
               {"role": "system", "content": "你是一个中文助手，事实必须给来源。"},
               {"role": "user", "content": rec.get("question") or rec["claim"]},
               {"role": "assistant",
                "content": f"{rec['claim']}（来源：{rec['source_url']}）"},
           ]}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"staged": path, "fp": should_learn(rec)["fp"]}


def memory_note(q: str, root: str = "corpus/evolve") -> Dict:
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, "unknown.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "q": q}, ensure_ascii=False) + "\n")
    return {"noted": path}


def dispatch(call: Dict, allow_write: bool = False) -> Dict:
    """执行一个工具调用。``allow_write=False`` 时 corpus_append 只做闸门检查."""
    name = (call.get("name") or "").strip()
    args = call.get("arguments") or {}
    if name == "web_search":
        return web_search(str(args.get("q", "")))
    if name == "web_fetch":
        txt = fetch_text(str(args.get("url", "")))
        return {"url": args.get("url"), "chars": len(txt), "text": txt}
    if name == "memory_note":
        return memory_note(str(args.get("q", "")))
    if name == "corpus_append":
        verdict = should_learn({"claim": args.get("claim", ""),
                                "source_url": args.get("source_url", "")})
        if not verdict["ok"]:
            return {"accepted": False, **verdict}
        if not allow_write:
            return {"accepted": True, "staged": None, "mode": "dry"}
        return {"accepted": True, **stage(args)}
    return {"error": f"unknown tool: {name}"}
