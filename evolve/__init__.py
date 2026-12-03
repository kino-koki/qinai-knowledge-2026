"""自进化环：搜索 → 抓取 → 蒸馏 → 待训区（推理时不改权重）."""
from .loop import web_search, fetch_text, distill, run            # noqa: F401
from .runtime import TOOLS, dispatch, should_learn, stage         # noqa: F401
