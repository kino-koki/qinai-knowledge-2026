# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""政策文件：从中国政府网「最新政策」的数据文件直接取，不爬列表页.

发现路径值得记一笔：`www.gov.cn/zhengce/zuixin/` 的列表是 JS 渲染的，HTML 里
只有模板字符串 `listArrP[i].TITLE`；真正的数据在同目录的
`ZUIXINZHENGCE.json`（1119 条，含 TITLE / URL / DOCRELPUBTIME）。所以**找数据
别跟渲染斗**，先去页面里的内联脚本找它 ajax 的那个 json。

摘要只取页面 `description` 与首个正文段落，限 300 字；政策原文是公开政府文件，
但也没必要整篇搬——训练要的是"这条政策讲了什么、什么时候发的、文号是什么"。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from typing import Dict, List

LIST = "https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) qinai-corpus/1.0"


def _get(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_list(since: str = "2024-01-01") -> List[Dict]:
    raw = _get(LIST)
    rows = json.loads(raw.lstrip("\ufeff"))
    out = []
    for r in rows:
        date = (r.get("DOCRELPUBTIME") or "").strip()
        if not date or date < since:
            continue
        out.append({"date": date, "title": (r.get("TITLE") or "").strip(),
                    "sub_title": (r.get("SUB_TITLE") or "").strip(),
                    "source_url": (r.get("URL") or "").strip()})
    return out


def _abstract(html: str) -> str:
    m = re.search(r'<meta name="description" content="([^"]+)"', html)
    desc = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    body = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    ps = re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)
    first = ""
    for p in ps:
        t = re.sub(r"<[^>]+>", "", p)
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) >= 40 and "责任编辑" not in t:
            first = t
            break
    text = (desc + " " + first).strip()
    return text[:300]


def harvest(since: str = "2024-01-01", fetch: int = 60,
            out: str = "corpus/raw/policy.jsonl") -> Dict:
    items = fetch_list(since)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        got = 0
        for it in items:
            text = it["title"]
            if it["sub_title"]:
                text += "　" + it["sub_title"]
            if got < fetch and it["source_url"]:
                try:
                    ab = _abstract(_get(it["source_url"]))
                    if ab:
                        text = ab
                    time.sleep(0.6)
                except Exception as exc:                  # noqa: BLE001
                    print(f"[policy] abstract failed {it['source_url']}: {exc}",
                          file=sys.stderr)
                got += 1
            f.write(json.dumps({**it, "type": "policy", "text": text,
                                "venue": "中国政府网", "confidence": "high"},
                               ensure_ascii=False) + "\n")
    return {"listed": len(items), "abstracts": got, "out": out}


if __name__ == "__main__":
    print(json.dumps(harvest(), ensure_ascii=False, indent=2))
