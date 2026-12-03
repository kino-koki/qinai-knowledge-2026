# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""从「梗Wiki」（cnmeme.wiki）公开 API 拉词条：这是目前唯一**授权、结构化**的梗百科.

为什么不用别的：萌娘百科 API 返回 `action-notallowed` 且页面 403；百度百科 403；
小鸡词典已停服。搜到的 cnmeme.wiki 提供公开只读 API（无需 key，单页上限 30 条），
每条给 slug / 标题 / 摘要 / 标签 / 别名 / 关键词 / 来源视频 / 更新时间——
这比爬 HTML 稳，也比自己编释义可靠。

两件必须做的事：

1. **限速**：0.4 s/页，不并发；对方是个人维护的站，别打穿；
2. **过滤**：按标签与词表剔除成人/低俗词条。语料里不该有这类东西，不是审查，
   是"这东西进了 SFT 只会让模型在错的地方耍贫"。
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from typing import Dict, List

BASE = "https://cnmeme.wiki/api/v1/public/memes"
UA = "Mozilla/5.0 (X11; Linux x86_64) qinai-corpus/1.0"

BLOCK_TAGS = {"成人", "色情", "裸露", "R18", "NSFW", "性暗示", "低俗"}
BLOCK_WORDS = ("色情", "裸", "性交", "嫖", "援交", "强奸", "幼女", "萝莉", "雌小鬼",
               "排泄", "屎", "尿")


def _get(url: str, timeout: int = 20) -> Dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch_page(offset: int = 0, limit: int = 30, q: str = "") -> Dict:
    params = {"limit": limit, "offset": offset}
    if q:
        params["q"] = q
    return _get(f"{BASE}?{urllib.parse.urlencode(params)}")


def blocked(item: Dict) -> bool:
    tags = set(item.get("tags") or [])
    if tags & BLOCK_TAGS:
        return True
    blob = " ".join([item.get("title", ""), item.get("summary", "")] +
                    list(item.get("aliases") or []))
    return any(w in blob for w in BLOCK_WORDS)


def normalize(item: Dict) -> Dict:
    slug = item.get("slug", "")
    src = item.get("source_video") or {}
    return {
        "type": "meme", "term": item.get("title") or slug, "slug": slug,
        "summary": (item.get("summary") or "").strip(),
        "tags": item.get("tags") or [], "aliases": item.get("aliases") or [],
        "keywords": item.get("keywords") or [],
        "source_video": src.get("title"), "source_creator": src.get("creator_name"),
        "published_at": (src.get("published_at") or "")[:10] or None,
        "updated_at": (item.get("updated_at") or "")[:10] or None,
        "source_url": f"https://cnmeme.wiki/entry/{urllib.parse.quote(slug)}" if slug else "",
        "venue": "cnmeme.wiki", "confidence": "high",
    }


def harvest(max_pages: int = 40, out: str = "corpus/raw/memes.jsonl") -> Dict:
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    seen: set = set()
    kept = dropped = 0
    n_pages = 0
    with open(out, "w", encoding="utf-8") as f:
        for p in range(max_pages):
            try:
                d = fetch_page(offset=p * 30, limit=30)
            except Exception as exc:                       # noqa: BLE001
                print(f"[memes] page {p} failed: {exc}", file=sys.stderr)
                break
            items = d.get("items") or []
            n_pages += 1
            for it in items:
                if blocked(it):
                    dropped += 1
                    continue
                rec = normalize(it)
                if not rec["slug"] or rec["slug"] in seen or not rec["summary"]:
                    continue
                seen.add(rec["slug"])
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                kept += 1
            if not d.get("has_more"):
                break
            time.sleep(0.4)
    return {"pages": n_pages, "kept": kept, "dropped_blocked": dropped, "out": out}


if __name__ == "__main__":
    args = sys.argv[1:]
    pages = int(args[0]) if args else 40
    print(json.dumps(harvest(pages), ensure_ascii=False, indent=2))
