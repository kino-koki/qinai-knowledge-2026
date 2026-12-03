# qinai-knowledge-2026

2026-12-03 建立。把「2020 → 2026-12-03 的中文互联网梗、知识截止之后的重要论文与新闻」
采成**可训、可核对、可续跑**的语料，并把人设语料（青小团）一起放在同一棵树里，
迁移后的模型开机就能接着训。

## 现在有什么（全部是实跑数字，不是计划）

| 料 | 文件 | 条数 | 说明 |
|---|---|---:|---|
| 论文 | `corpus/raw/papers.jsonl` | 400 | arXiv `cs.CL/LG/CV/AI/MA`，2025-06 起，只存标题+摘要 |
| 新闻（历史） | `corpus/raw/news.jsonl` | 350 | 人民网 RSS 四频道；**含 50 条 2016 归档**，已在下游按日期剔除 |
| 新闻（当日在跑） | `corpus/raw/news_2026.jsonl` | 129 | 中新网 5 个 feed，最新 **2026-12-03 19:13** |
| 中文梗 | `corpus/curated/glyphs.jsonl` | 91 | 2020–2026 逐年；37 条为今日核到官方榜单原文（tier=high） |
| 事件 | `corpus/curated/events.jsonl` | 8 | 巴菲特时间线 + 三年榜单发布；每条绑源站 URL |
| 人设 | `corpus/persona/train.jsonl` | 8,552 | 青小团角色卡，666k token，唯一助手句 0.573 |
| **SFT 合计** | `corpus/sft/train.jsonl` | **1,328** | 约 **1.13M token**；`corpus/manifest.json` 记年×类覆盖 |

覆盖（`manifest.json`）：2020 梗 10｜2021 新闻 69 + 梗 9｜2022 新闻 19 + 梗 10｜
2023 新闻 5 + 梗 12｜2024 新闻 5 + 梗 13｜2025 新闻 202 + 梗 27 + 事件 4｜
2026 论文 400×2 + 新闻 129 + 梗 10 + 事件 4。

## 一个必须说清的事实

**「巴菲特去世」是真的，不是谣言。** 央广网 2026-12-02 转央视新闻：当地时间 12 月 1 日
伯克希尔-哈撒韦公告，沃伦·巴菲特当日逝世，终年 96 岁
（`http://news.cnr.cn/native/gd/kx/20261202/t20261202_527889398.shtml`）。语料里把这条
和他之前的四步（2025-11-10 谢幕信 → 2025-12-31 卸任 CEO、阿贝尔接任 →
2026-07-14 宣布八年内清仓 → 2026-09-18 卸任董事长、霍华德接任）连成时间线，
`corpus/curated/events.jsonl` 里每条都有 `source`。

## 怎么复现

```bash
cd qinai-knowledge-2026
python3 harvest/sources.py --out corpus/raw            # arXiv（≥3s 节流）+ 人民网
python3 harvest/live_news.py                           # 中新网当日 feed
python3 corpus/build_curated.py                        # 91 条梗
python3 corpus/build_events.py                         # 8 条事件
python3 persona/build.py --target 9000                 # 人设对话
python3 tools/to_sft.py                                # 合成 SFT + manifest
```

## 采源上踩过的坑（省下别人半天）

- `zh.wikipedia.org`、`rsshub.app` 在本机 **503**，别再用它们做源；
- `export.arxiv.org` 要 `-L`（301）；
- 人民网 RSS 四个 feed **返回 200 但内容是 2016 年归档**——判断 feed 死活看
  **最新一条的日期**，不看状态码。这条教训写进了 `harvest/live_news.py` 的文件头。

## 迁移/恢复怎么接

语料按 `corpus/{raw,curated,sft,persona}` 分目录、每条一行 JSONL，**可以任意切片**：
按年份切片就是「分次迁移」，只补某一层就是「恢复训练」。TS2SC 侧的分片迁移器
（`ts2sc/shard_migrate.py`）按 shard 落盘并写 `state.json`，断在哪就从哪续，
`--limit N` 可以先试一片。

## 许可与边界

论文只存标题与摘要、新闻只存标题与摘要并保留原链，不搬正文；梗与事件的释义为自写，
榜单类标注来源与可信度（`high` = 今日核到原文，`medium` = 通行说法未逐条核）。
