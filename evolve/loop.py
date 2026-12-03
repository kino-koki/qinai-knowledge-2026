# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""自进化环：搜 → 抓 → 蒸馏成 SFT → 去重入库 → 记账.

这个环的意义不是"爬虫"，是让模型**自己发现自己不知道什么**。一次运行做四件事：

1. 用 ``web_search`` 搜一个问题（Bing HTML，实测本机可用；DDG/Brave 均 503）；
2. 取前 N 条抓正文，抽能回答问题的段落；
3. 蒸馏成一条带出处的 SFT 样本（问题 + 答案 + 来源 URL + 抓取时间）；
4. 按 URL/标题指纹去重，写进 ``corpus/evolve/<日期>.jsonl``，并在 ``state.json``
   记下"已见过哪些 URL、上次跑到哪"。

工程约束（不写进代码就会出事）：

* **限速 1.2 s/请求**，单次运行最多 6 个查询、每个查询最多抓 3 页；
* 抓取只取正文前 4000 字，落库只留 ≤600 字摘要——既不搬全文，也够训练；
* 任何一步失败都跳过并记 ``errors``，不让一个坏站点拖死整轮。

注意：Bing 的 HTML 结构会变。``_parse_bing`` 用三层兜底（``li.b_algo`` → ``h2>a``
→ 正则），解析出 0 条时直接报 ``parse_empty``，**不假装成功**。
"""
from __future__ import annotations

import hashlib
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
SLEEP = 1.2
STATE = "evolve/state.json"


def _get(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _strip(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", _html.unescape(s)).strip()


def _parse_bing(page: str) -> List[Dict]:
    out: List[Dict] = []
    for block in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
        m = re.search(r'<h2>.*?<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        if not m:
            continue
        p = re.search(r"<p[^>]*>(.*?)</p>", block, re.S)
        out.append({"url": _html.unescape(m.group(1)), "title": _strip(m.group(2)),
                    "snippet": _strip(p.group(1)) if p else ""})
    if not out:                                     # 兜底：老结构
        for m in re.finditer(r'<h2><a href="(http[^"]+)"[^>]*>(.*?)</a></h2>', page, re.S):
            out.append({"url": m.group(1), "title": _strip(m.group(2)), "snippet": ""})
    return out


def web_search(q: str, n: int = 10) -> Dict:
    url = "https://www.bing.com/search?" + urllib.parse.urlencode(
        {"q": q, "setlang": "zh-CN", "count": n})
    page = _get(url)
    rows = _parse_bing(page)[:n]
    time.sleep(SLEEP)
    return {"q": q, "results": rows, "status": "ok" if rows else "parse_empty"}


NAV_WORDS = ("首页", "字号", "打印", "收藏", "索引号", "发文机关", "成文日期",
             "主题分类", "无障碍", "个人中心", "退出", "网站地图", "版权所有",
             "扫一扫", "分享", "责任编辑", "上一篇", "下一篇", "相关稿件")


def _main_block(page: str) -> str:
    """先找正文容器：政府网是 UCAP-CONTENT，多数 CMS 用 article / main."""
    for pat in (r'id="UCAP-CONTENT"[^>]*>(.*?)</div>\s*</div>',
                r'<article[^>]*>(.*?)</article>',
                r'<div[^>]*class="[^"]*(?:article|content|pages_content)[^"]*"[^>]*>(.*?)</div>',
                r'<main[^>]*>(.*?)</main>'):
        m = re.search(pat, page, re.S | re.I)
        if m and len(_strip(m.group(1))) > 200:
            return m.group(1)
    return page


def _clean_body(text: str) -> str:
    """按句切，剔掉导航/元信息句；这一步决定蒸馏出来的答案是不是人话."""
    parts, buf = [], ""
    for ch in text:
        buf += ch
        if ch in "。！？!?":
            parts.append(buf.strip())
            buf = ""
    if buf.strip():
        parts.append(buf.strip())
    keep = []
    for p in parts:
        if len(p) < 18:
            continue
        if sum(w in p for w in NAV_WORDS) >= 1:
            continue
        keep.append(p)
    return "".join(keep)


def fetch_text(url: str, limit: int = 4000) -> str:
    try:
        page = _get(url, timeout=25)
    except Exception:                                # noqa: BLE001
        return ""
    finally:
        time.sleep(SLEEP)
    text = _strip(_main_block(page))
    text = _clean_body(text)
    text = re.sub(r"(登录|注册|下载客户端)", " ", text)
    return re.sub(r"\s+", " ", text)[:limit].strip()


def distill(q: str, hits: List[Tuple[Dict, str]], max_chars: int = 600) -> Optional[Dict]:
    """把"问题 + 若干网页正文"压成一条 SFT；没有可用正文就返回 None."""
    usable = [(h, t) for h, t in hits if len(t) >= 120]
    if not usable:
        return None
    h, text = usable[0]
    # 取包含查询词最多的那一段，避免把导航条当答案
    sents = re.split(r"(?<=[。！？!?；;])", text)
    key = [w for w in re.split(r"[\s，,。]+", q) if len(w) >= 2]
    best, best_score = "", -1
    window = []
    for s in sents:
        window.append(s)
        chunk = "".join(window[-3:])
        score = sum(chunk.count(k) for k in key)
        if score > best_score and len(chunk) > 60:
            best, best_score = chunk, score
    answer = (best or text)[:max_chars].strip()
    return {
        "kind": "evolve", "date": time.strftime("%Y-%m-%d"),
        "query": q, "source_url": h["url"], "source_title": h["title"],
        "text": answer, "n_sources": len(usable),
        "messages": [
            {"role": "system", "content": "你是一个中文助手，回答先给结论；"
                                          "事实必须给来源，不确定就说不确定。"},
            {"role": "user", "content": q},
            {"role": "assistant", "content": f"{answer}（来源：{h['url']}）"},
        ],
    }


def _fp(rec: Dict) -> str:
    key = f"{rec.get('source_url','')}|{rec.get('query','')[:40]}"
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def load_state(path: str = STATE) -> Dict:
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    return {"seen": [], "runs": []}


def save_state(st: Dict, path: str = STATE) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".part"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def run(queries: List[str], out_dir: str = "corpus/evolve", fetch_pages: int = 3,
        dry_run: bool = False, max_queries: int = 6) -> Dict:
    queries = queries[:max_queries]          # 单轮上限：宁可少跑，不要打穿别人
    st = load_state()
    seen = set(st.get("seen", []))
    day = time.strftime("%Y-%m-%d")
    out = os.path.join(out_dir, f"{day}.jsonl")
    os.makedirs(out_dir, exist_ok=True)
    stats = {"queries": len(queries), "kept": 0, "skipped_dup": 0,
             "errors": [], "out": out, "statuses": {}}
    fh = None if dry_run else open(out, "a", encoding="utf-8")
    try:
        for q in queries:
            try:
                res = web_search(q)
            except Exception as exc:                    # noqa: BLE001
                stats["errors"].append(f"search:{q}:{exc}")
                continue
            stats["statuses"][q] = res["status"]
            if res["status"] != "ok":
                continue
            hits = []
            for h in res["results"][:fetch_pages]:
                txt = fetch_text(h["url"])
                if txt:
                    hits.append((h, txt))
            rec = distill(q, hits)
            if not rec:
                stats["errors"].append(f"distill:{q}:no_usable_text")
                continue
            fp = _fp(rec)
            if fp in seen or rec["source_url"] in seen:
                stats["skipped_dup"] += 1
                continue
            seen.add(fp)
            seen.add(rec["source_url"])
            stats["kept"] += 1
            if fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
    finally:
        if fh:
            fh.close()
    st["seen"] = sorted(seen)
    st["runs"].append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "queries": queries, "kept": stats["kept"]})
    if not dry_run:
        save_state(st)
    return stats


def main(argv: Optional[List[str]] = None) -> Dict:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", action="append", default=[])
    ap.add_argument("--queries-file")
    ap.add_argument("--fetch-pages", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    qs = list(a.query)
    if a.queries_file:
        qs += [l.strip() for l in open(a.queries_file, encoding="utf-8")
               if l.strip() and not l.startswith("#")]
    return run(qs, fetch_pages=a.fetch_pages, dry_run=a.dry_run)


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
