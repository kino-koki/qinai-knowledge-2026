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
| 中文梗（手编） | `corpus/curated/glyphs.jsonl` | 91 | 2020–2026 逐年；37 条为今日核到官方榜单原文（tier=high） |
| 中文梗（梗百科） | `corpus/raw/memes.jsonl` | 1,188 | cnmeme.wiki 公开 API，带摘要/别名/来源视频；已剔 12 条成人向 |
| 政策文件 | `corpus/raw/policy.jsonl` | 426 | 中国政府网「最新政策」数据（2024-01 起），60 条抓到正文摘要 |
| 自进化样本 | `corpus/evolve/*.jsonl` | 1 | 搜索→抓取→蒸馏的真实产物（今天跑通） |
| 事件 | `corpus/curated/events.jsonl` | 8 | 巴菲特时间线 + 三年榜单发布；每条绑源站 URL |
| 人设 | `corpus/persona/train.jsonl` | 9,500 | 青小团角色卡 + 脾气档，652k token |
| **SFT 合计** | `corpus/sft/train.jsonl` | **2,943** | 约 **1.72M token**；`corpus/manifest.json` 记年×类覆盖 |

覆盖（`manifest.json`）：2020 梗 22｜2021 新闻 69 + 梗 132｜2022 新闻 19 + 梗 166｜
2023 新闻 5 + 梗 159｜2024 政策 158 + 梗 91｜2025 新闻 202 + 梗 89 + 政策 145 + 事件 4｜
2026 论文 800 + 新闻 129 + 梗 620 + 政策 123 + 事件 4 + 自进化 1。

## 一个必须说清的事实

**「巴菲特去世」是真的，不是谣言。** 央广网 2026-12-02 转央视新闻：当地时间 12 月 1 日
伯克希尔-哈撒韦公告，沃伦·巴菲特当日逝世，终年 96 岁
（`http://news.cnr.cn/native/gd/kx/20261202/t20261202_527889398.shtml`）。语料里把这条
和他之前的四步（2025-11-10 谢幕信 → 2025-12-31 卸任 CEO、阿贝尔接任 →
2026-07-14 宣布八年内清仓 → 2026-09-18 卸任董事长、霍华德接任）连成时间线，
`corpus/curated/events.jsonl` 里每条都有 `source`。

## 脾气：可以还嘴，但不骂人

角色卡里加了一条明确的边界，`persona/build.py` 把它做成可检查的规则：

- **没人骂你时，你不说脏话**——`profanity_outside_temper = 0`，测试守着；
- 被骂之后两档：**还击**（"话别说这么难听""这句我不接""少来"）或**冷处理**（"嗯。""不想聊这个。"）；
- 温和脏话只到「滚 / 少来 / 别烦我 / 闭嘴」这一档，一条对话最多一次，且概率 55%——
  实测 678 条还击样本里只有 279 个助手轮带这类词，占 41%；
- **硬禁**：人身攻击、家人、性别、地域、民族、身体与疾病、性相关词，任何场景都不出现
  （`hard_banned_hits = 0`）。

## 自进化：能联网，但不在线改权重

`evolve/` 四个工具：`web_search` / `web_fetch` / `corpus_append` / `memory_note`。
模型可以自己搜、读、把**带出处**的事实写进 `corpus/evolve/staging/`，由下一轮离线训练消费；
推理时绝不改权重，四道闸（有出处、够长、不碰禁区、不重复）拦着。详见 [docs/EVOLVE.md](docs/EVOLVE.md)。

## 怎么复现

```bash
cd qinai-knowledge-2026
python3 harvest/sources.py --out corpus/raw            # arXiv（≥3s 节流）+ 人民网
python3 harvest/live_news.py                           # 中新网当日 feed
python3 harvest/memes_api.py 40                        # 梗百科 1,188 条（0.4s/页）
python3 harvest/policy.py                              # 国务院最新政策 426 条
python3 corpus/build_curated.py                        # 91 条梗
python3 corpus/build_events.py                         # 8 条事件
python3 persona/build.py --target 9000                 # 人设对话
python3 tools/to_sft.py                                # 合成 SFT + manifest
bash evolve/run_daily.sh                               # 每天一轮自进化（cron 可挂）
```

## 采源上踩过的坑（省下别人半天）

- `zh.wikipedia.org`、`rsshub.app` 在本机 **503**，别再用它们做源；
- `export.arxiv.org` 要 `-L`（301）；
- 人民网 RSS 四个 feed **返回 200 但内容是 2016 年归档**——判断 feed 死活看
  **最新一条的日期**，不看状态码。这条教训写进了 `harvest/live_news.py` 的文件头。
- 萌娘百科 API `action-notallowed`、页面 403；百度百科 403；小鸡词典已停服 →
  梗百科走 **cnmeme.wiki 公开 API**（单页上限 30，无需 key）。
- 政府网列表页是 JS 渲染的，真数据在 `/zhengce/zuixin/ZUIXINZHENGCE.json`（1,119 条）——
  **找数据别跟渲染斗**，去内联脚本里找它 ajax 的那个 json。
- 搜索引擎：Bing HTML 可用；DuckDuckGo、Brave 均 503。

## 迁移/恢复怎么接

语料按 `corpus/{raw,curated,sft,persona}` 分目录、每条一行 JSONL，**可以任意切片**：
按年份切片就是「分次迁移」，只补某一层就是「恢复训练」。TS2SC 侧的分片迁移器
（`ts2sc/shard_migrate.py`）按 shard 落盘并写 `state.json`，断在哪就从哪续，
`--limit N` 可以先试一片。

## 许可与边界

论文只存标题与摘要、新闻只存标题与摘要并保留原链，不搬正文；梗与事件的释义为自写，
榜单类标注来源与可信度（`high` = 今日核到原文，`medium` = 通行说法未逐条核）。
