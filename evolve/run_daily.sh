#!/usr/bin/env bash
# 每天跑一轮自进化：搜索 → 抓取 → 蒸馏 → 待训区。可放进 cron。
#   crontab: 0 7 * * * cd /path/qinai-knowledge-2026 && bash evolve/run_daily.sh
# 设计要点：轮数固定、限速内置、失败只记账不重试风暴；产出的 staging 等下一次训练消费。
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
LOG="corpus/evolve/daily.log"
mkdir -p corpus/evolve
{
  echo "=== $(date -u +%FT%TZ) ==="
  python3 evolve/loop.py --queries-file evolve/seeds.txt --fetch-pages 2
  echo "--- staged ---"
  wc -l corpus/evolve/staging/*.jsonl 2>/dev/null || echo "no staging yet"
} >> "$LOG" 2>&1
tail -n 20 "$LOG"
