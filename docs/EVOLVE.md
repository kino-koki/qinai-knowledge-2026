# 自进化环：搜、抓、蒸馏、待训

2026-12-03 落地。代码：`evolve/loop.py`（采集）、`evolve/runtime.py`（模型侧工具）、
`evolve/tests/test_evolve.py`（5 条测试）、`evolve/run_daily.sh`（每日一轮）。

## 为什么不是"在线学"

**推理时绝不改权重。** 模型能做的只有三件：搜、读、**把带出处的事实写进待训区**。
真正改权重发生在离线训练那一轮。这是"自进化"和"自污染"的分界线——让模型边聊边
改自己，等于给它一条把自己带偏的快车道。

## 四个工具（模型自己决定什么时候用）

| 工具 | 参数 | 作用 |
|---|---|---|
| `web_search` | `q` | 搜索，返回标题/链接/摘要 |
| `web_fetch` | `url` | 抓正文（先找 `UCAP-CONTENT`/`article`，再剔导航句，≤4000 字） |
| `corpus_append` | `claim, source_url, question` | 过四道闸后落 `corpus/evolve/staging/` |
| `memory_note` | `q` | 记"我不知道 X"，成为下一轮采集的种子 |

## 四道闸（`should_learn`）

1. **有出处**：`source_url` 必须是 http(s)；
2. **够长**：正文 ≥40 字（太短的摘要是噪音，不是知识）；
3. **不碰禁区**：色情/赌博/代孕/枪支/毒品/洗钱等直接拒；
4. **不重复**：按 `url + claim[:60]` 指纹查重。

四道全过才 `accepted=True`；`allow_write=False` 时只做检查不落盘（评测/演练用）。

## 实测（今天真跑的）

- 搜索层：Bing HTML 可用（`li.b_algo` 解析，10 条/查询）；**DuckDuckGo / Brave 均 503**，
  所以别写 DDG 兜底；
- 端到端：`--query "2026年12月 新政策 发布"` 抓到国办发明电〔2025〕7 号《2026 年部分
  节假日安排的通知》，蒸馏出的答案是人话（开头那段"首页｜简｜繁"的导航已被剔掉，
  这是第一版真实踩到的坑，`_clean_body` 就是为它写的）；
- 去重生效：同一条 URL 第二次出现记 `skipped_dup`，不重复入库；
- 5 条测试全绿（四道闸、查重、dispatch 默认干跑、工具 schema、蒸馏选句）。

## 每天一轮

```bash
bash evolve/run_daily.sh            # 读 evolve/seeds.txt，12 个查询，2 页/查询
# crontab: 0 7 * * * cd /path/qinai-knowledge-2026 && bash evolve/run_daily.sh
```

产出去两处：`corpus/evolve/<日期>.jsonl`（本轮样本）与 `corpus/evolve/staging/`
（过闸待训），`state.json` 记已见 URL，换机器接着跑不会重复。

## 边界

- 只取正文前 4000 字、落库 ≤600 字，不搬全文；
- 限速 1.2 s/请求、单轮 ≤6 查询（seeds 里可以多写，脚本只跑前 6 条）；
- Bing 结构变了会返回 `parse_empty` 而不是假装成功——这时该修 `_parse_bing`，不是加重试。
