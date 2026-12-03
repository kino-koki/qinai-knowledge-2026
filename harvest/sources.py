# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""知识刷新语料采集：只收**能指到源**的东西，收不到的就不编.

三类来源，各自的"可信度"写法不同：

* ``arxiv``：官方 API，带 paper id、提交日期、作者、摘要 —— 事实性最强，
  训练时可以直接当"论文级知识"；
* ``news_rss``：人民网/联合国新闻 RSS，带标题、时间、链接 —— 只保存**标题与
  摘要**，不复制正文（版权 + 长度）；
* ``memes``：中文互联网梗，没有权威数据库，只能靠"多源交叉 + 人工确认"，
  因此每条强制带 ``source_url`` 与 ``confidence``，来源不足的标 ``low``，
  训练时可以按置信度加权或直接过滤。

所有记录统一 schema（见 ``schema.py``），并且**必须**满足：
``source_url`` 非空、``date`` 可解析、``text`` 非空。不满足的直接丢弃，
不做"补一个大概年份"这种脏事。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Dict, Iterable, List, Optional

UA = {"User-Agent": "qinai-knowledge/1.0 (+research corpus; contact dev@qinai.local)"}


def _get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
    s = s.replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ arXiv

ARXIV_API = "http://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def harvest_arxiv(categories: Iterable[str], since: str, until: str,
                  max_results: int = 600, page: int = 100) -> List[Dict[str, object]]:
    """按分类拉论文，只要 since <= 提交日期 <= until 的."""
    out: List[Dict[str, object]] = []
    cat_query = " OR ".join(f"cat:{c}" for c in categories)
    start = 0
    while len(out) < max_results:
        url = (f"{ARXIV_API}?search_query={urllib.parse.quote(cat_query)}"
               f"&start={start}&max_results={page}"
               f"&sortBy=submittedDate&sortOrder=descending")
        try:
            xml = _get(url)
        except Exception as exc:                 # noqa: BLE001
            print(f"[arxiv] page {start} failed: {exc}", file=sys.stderr)
            break
        root = ET.fromstring(xml)
        entries = root.findall("a:entry", NS)
        if not entries:
            break
        stop = False
        for e in entries:
            pub = (e.findtext("a:published", default="", namespaces=NS) or "")[:10]
            if not pub:
                continue
            if pub < since:
                stop = True                     # 已按时间倒序，越过下界就停
                continue
            if pub > until:
                continue
            aid = e.findtext("a:id", default="", namespaces=NS)
            title = _clean(e.findtext("a:title", default="", namespaces=NS))
            summary = _clean(e.findtext("a:summary", default="", namespaces=NS))
            cats = [c.get("term") for c in e.findall("a:category", NS)]
            authors = [a.findtext("a:name", default="", namespaces=NS)
                       for a in e.findall("a:author", NS)]
            out.append({
                "type": "paper",
                "date": pub,
                "title": title,
                "text": summary,
                "source_url": aid.replace("http://", "https://"),
                "venue": "arXiv",
                "categories": cats,
                "authors": authors[:8],
                "confidence": "high",
            })
        if stop:
            break
        start += page
        time.sleep(3)                            # arXiv 要求 ≥3s 间隔
    return out[:max_results]


# ------------------------------------------------------------------ RSS

FEEDS = {
    "people_world": "https://www.people.com.cn/rss/world.xml",
    "people_scitech": "https://www.people.com.cn/rss/scitech.xml",
    "people_society": "https://www.people.com.cn/rss/society.xml",
    "people_edu": "https://www.people.com.cn/rss/edu.xml",
}


def harvest_rss(feeds: Dict[str, str], until: str, max_items: int = 400
                ) -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    for name, url in feeds.items():
        try:
            raw = _get(url, timeout=40).decode("utf-8", "replace")
            root = ET.fromstring(raw)
        except Exception as exc:                 # noqa: BLE001
            print(f"[rss] {name} failed: {exc}", file=sys.stderr)
            continue
        for item in root.iter("item"):
            title = _clean(item.findtext("title", default=""))
            desc = _clean(item.findtext("description", default=""))
            link = (item.findtext("link", default="") or "").strip()
            pub = _clean(item.findtext("pubDate", default=""))
            date = _rss_date(pub)
            if not (title and link and date) or date > until:
                continue
            out.append({"type": "news", "date": date, "title": title,
                        "text": desc or title, "source_url": link,
                        "venue": name, "confidence": "high"})
    return out[:max_items]


def _rss_date(s: str) -> str:
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return time.strftime("%Y-%m-%d", time.strptime(s.strip(), fmt))
        except ValueError:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""


# ------------------------------------------------------------------ 去重/落盘

def fingerprint(rec: Dict[str, object]) -> str:
    key = f"{rec.get('type')}|{rec.get('title','')[:80]}|{rec.get('date')}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def write_jsonl(recs: Iterable[Dict[str, object]], path: str,
                seen: Optional[set] = None) -> int:
    seen = seen if seen is not None else set()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    n = 0
    with open(path, "a", encoding="utf-8") as f:
        for r in recs:
            fp = fingerprint(r)
            if fp in seen:
                continue
            if not (r.get("source_url") and r.get("date") and r.get("text")):
                continue
            seen.add(fp)
            r["id"] = fp
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="corpus/raw")
    ap.add_argument("--since", default="2025-06-01")
    ap.add_argument("--until", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--arxiv-max", type=int, default=600)
    ap.add_argument("--rss-max", type=int, default=400)
    ap.add_argument("--skip-arxiv", action="store_true")
    ap.add_argument("--skip-rss", action="store_true")
    a = ap.parse_args(argv)

    seen: set = set()
    total = 0
    if not a.skip_arxiv:
        cats = ["cs.CL", "cs.LG", "cs.CV", "cs.AI", "cs.MA"]
        recs = harvest_arxiv(cats, a.since, a.until, max_results=a.arxiv_max)
        n = write_jsonl(recs, os.path.join(a.out, "papers.jsonl"), seen)
        print(f"[arxiv] {n} kept / {len(recs)} fetched")
        total += n
    if not a.skip_rss:
        recs = harvest_rss(FEEDS, a.until, max_items=a.rss_max)
        n = write_jsonl(recs, os.path.join(a.out, "news.jsonl"), seen)
        print(f"[rss] {n} kept / {len(recs)} fetched")
        total += n
    print(f"[done] {total} records -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
