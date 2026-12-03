# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""把采集到的四类原料压成可训的 SFT 样本，并出覆盖率清单.

四类原料 → 四种问法（这是"知识进权重"的关键：光有段落不够，得有"被问"的形状）：

* 论文 → 「这篇讲什么」+ 方法/结论追问；
* 新闻 → 「发生了什么」「什么时候」；
* 梗   → 「什么意思」「怎么用」；
* 事件 → 「时间线」「在哪一步」。

``manifest.json`` 按 年 × 类型 出统计，用来回答"2020–2026 到底覆盖了多少"——
用户要的是可核对的账，不是一句"准备好了"。
"""
from __future__ import annotations

import glob
import json
import os
import re
from typing import Dict, Iterable, List

SYS = ("你是一个中文助手，回答要先给结论，事实类问题必须给时间与来源，"
       "不确定就直说不确定，不编造。")

CUTOFF = "2025-06-01"          # 旧模型知识截止的保守下界，之后的内容都算"新知识"
SINCE = "2020-01-01"           # 用户要的范围：2020 → 今天


def _clip(s: str, n: int = 700) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def from_papers(paths: Iterable[str]) -> List[dict]:
    out = []
    for p in paths:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            title, text = r.get("title", ""), _clip(r.get("text", ""), 900)
            if not title or not text:
                continue
            out.append({
                "kind": "paper", "date": r.get("date"), "source": r.get("source_url"),
                "messages": [
                    {"role": "system", "content": SYS},
                    {"role": "user", "content": f"《{title}》这篇论文讲了什么？"},
                    {"role": "assistant", "content": f"《{title}》的要点：{text}"},
                ]})
            out.append({
                "kind": "paper_meta", "date": r.get("date"), "source": r.get("source_url"),
                "messages": [
                    {"role": "system", "content": SYS},
                    {"role": "user", "content": f"《{title}》是什么时候、发在哪里的？"},
                    {"role": "assistant", "content": f"{r.get('date', '时间未标注')}，"
                                                    f"来源 {r.get('venue') or 'arXiv'}，"
                                                    f"链接 {r.get('source_url')}。"},
                ]})
    return out


def from_news(paths: Iterable[str]) -> List[dict]:
    out = []
    for p in paths:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            title, text = r.get("title", ""), _clip(r.get("text", ""), 600)
            if not title or not text:
                continue
            if str(r.get("date", "")) < SINCE:      # 人民网 feed 里混着 2016 归档
                continue
            out.append({
                "kind": "news", "date": r.get("date"), "source": r.get("source_url"),
                "messages": [
                    {"role": "system", "content": SYS},
                    {"role": "user", "content": f"2026 年这条新闻说了什么：{title}"},
                    {"role": "assistant", "content": f"{r.get('date', '')}　{text}"},
                ]})
    return out


def from_glyphs(path: str) -> List[dict]:
    out = []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        out.append({
            "kind": "glyph", "date": f"{r['year']}", "source": r.get("source"),
            "messages": [
                {"role": "system", "content": SYS},
                {"role": "user", "content": f"「{r['term']}」是什么意思？"},
                {"role": "assistant",
                 "content": f"{r['gloss']}。比如：{r['use']}"},
            ]})
    return out


def from_memes(path: str) -> List[dict]:
    """梗百科词条 → 「什么意思」+「什么时候火的」两种问法."""
    out = []
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        summ = _clip(r.get("summary", ""), 420)
        if not summ:
            continue
        term = r["term"]
        extra = ""
        if r.get("aliases"):
            extra = "，也叫" + "、".join(r["aliases"][:2])
        out.append({
            "kind": "meme", "date": (r.get("published_at") or r.get("updated_at") or ""),
            "source": r.get("source_url"),
            "messages": [
                {"role": "system", "content": SYS},
                {"role": "user", "content": f"「{term}」是什么梗？"},
                {"role": "assistant",
                 "content": f"{summ}{extra}（来源：{r.get('source_url')}）"},
            ]})
    return out


def from_policy(path: str) -> List[dict]:
    out = []
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        text = _clip(r.get("text", ""), 400)
        out.append({
            "kind": "policy", "date": r.get("date"), "source": r.get("source_url"),
            "messages": [
                {"role": "system", "content": SYS},
                {"role": "user", "content": f"《{r['title']}》是哪天发布的，主要说了什么？"},
                {"role": "assistant",
                 "content": f"{r.get('date')}，{text}（来源：{r.get('source_url')}）"},
            ]})
    return out


def from_events(path: str) -> List[dict]:
    out = []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        out.append({
            "kind": "event", "date": r["date"], "source": r.get("source"),
            "messages": [
                {"role": "system", "content": SYS},
                {"role": "user", "content": f"{r['topic']}：{r['title']}，具体是什么时候、发生了什么？"},
                {"role": "assistant",
                 "content": f"{r['date']}　{r['fact']}（来源：{r['source']}）"},
            ]})
    return out


def main(root: str = ".") -> dict:
    raw = os.path.join(root, "corpus/raw")
    cur = os.path.join(root, "corpus/curated")
    rows: List[dict] = []
    rows += from_papers(glob.glob(os.path.join(raw, "papers*.jsonl")))
    rows += from_news(glob.glob(os.path.join(raw, "news*.jsonl")))
    rows += from_glyphs(os.path.join(cur, "glyphs.jsonl"))
    rows += from_events(os.path.join(cur, "events.jsonl"))
    rows += from_memes(os.path.join(raw, "memes.jsonl"))
    rows += from_policy(os.path.join(raw, "policy.jsonl"))
    ev = os.path.join(root, "corpus/evolve")
    if os.path.isdir(ev):
        for f in sorted(glob.glob(os.path.join(ev, "*.jsonl"))):
            for line in open(f, encoding="utf-8"):
                r = json.loads(line)
                if r.get("messages"):
                    rows.append({"kind": "evolve", "date": r.get("date"),
                                 "source": r.get("source_url"),
                                 "messages": r["messages"]})
    seen, uniq = set(), []
    for r in rows:
        k = json.dumps(r["messages"], ensure_ascii=False)
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    outdir = os.path.join(root, "corpus/sft")
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "train.jsonl"), "w", encoding="utf-8") as f:
        for r in uniq:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    by: Dict[str, Dict[str, int]] = {}
    chars = 0
    for r in uniq:
        y = str(r["date"])[:4] or "unknown"
        by.setdefault(y, {})
        by[y][r["kind"]] = by[y].get(r["kind"], 0) + 1
        chars += sum(len(m["content"]) for m in r["messages"])
    manifest = {
        "built_at": "2026-12-03",
        "cutoff_hint": CUTOFF,
        "samples": len(uniq),
        "chars": chars,
        "tokens_est": int(chars * 1.55),
        "by_year_kind": dict(sorted(by.items())),
        "coverage_gap": ["2020–2024 新闻只有榜单/事件级，没有逐日新闻流",
                         "2026 论文来自 arXiv 摘要，无正文"],
    }
    with open(os.path.join(root, "corpus/manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
