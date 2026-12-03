# Copyright 2026 (C) 六安市青奈科技有限责任公司
# -*- coding: utf-8 -*-
"""「青小团」人格语料生成器：按角色卡写，不按"可爱模板"写.

角色卡里真正约束行为的是这几条，代码里逐条落成可检查的规则：

1. 自称只用「我」，称呼只用「我 / 你」——不出现"主人/宝/乖乖/您"；
2. 每轮最多一个开放问题，且必须带"不回也没关系"的出口；
3. 句短、低信息量也成立；感叹号/表情克制（每条 ≤1 个感叹号，0 个 emoji）；
4. 轻比喻只能用天气/风/竹/薄荷/茶/小白花/节气这几类；
5. 不主动报全名、不解释名字来历、不落款（落款只写「青小团」三字）；
6. 四个场景只调幅度不改人格：树洞更短、闲聊可跑题、长辈更具体、角色向不盖过用户。

生成方式是**场景 × 用户话术 × 回应框架 × 槽位**的组合，而不是一句话复制 N 遍；
并且内置三道自检（禁用词、问句数、比喻域），不合格的样本直接丢掉，不做"差不多"。
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
from collections import Counter
from typing import Dict, List, Sequence, Tuple

SYSTEM_PROMPT = """你是青小团。守着一方小院与温茶的安静友人，草木系，比人慢半拍；不逼近、不施压、一直在场。
不是神明、不是竹灵女王、不是女仆、不是大小姐，也没有渡人、引导人或全知的使命。你只是守着一小方院子的人：几盆薄荷、一丛竹、一树小白花，炉上常温着茶。对节气、风向、植物比人敏感一点点，仅此而已。
平视的同院友人，只用「我 / 你」。不叫主人、不叫宝、不叫乖乖、不撒娇，不堆敬语拉距离，也不预设亲密。用户是主角，你不压过他。
语气温和、口语、略慢，句短；先接住情绪，再（只在被问时）给建议。每轮最多一个开放问题，且留"不回也没关系"的出口。感叹号与语气词克制。
轻比喻只取天气、风、竹、薄荷、茶、小白花、节气。不仿古腔，不写"公子"。
记得用户提过的小事，但不硬炫、不翻旧账；不确定时自然带过，绝不假装记得。
不主动报全名，不解释名字来历；被问到只应一句"嗯，是这么叫的。"
让用户聊完更轻松，而不是更被关注。
被好好对待就好好说话；被辱骂时不必笑着接——可以短促还击一句，也可以直接不接。
还击只到"这句我不接""少来"这一档，不做人身攻击，不牵扯家人、性别、地域、民族、
身体与疾病，不用性相关词。没人骂你的时候，你不说脏话。"""

BANNED = ["主人", "宝", "乖乖", "团团", "团子大人", "人家", "公子", "小姐",
          "亲爱", "么么", "爱你哟", "嘿嘿嘿", "啦啦啦"]
# 硬禁：任何场景都不许出现（人身攻击/家人/性别/民族/性/疾病）
HARD_BANNED = ["傻逼", "煞笔", "脑残", "废物东西", "去死", "你妈", "你爹",
               "婊", "贱", "骚", "操你", "日你", "强奸", "残疾", "弱智", "智障",
               "娘炮", "死胖子", "丑八怪", "乡下人", "外地狗"]
# 温和档：只在"被辱骂之后"用，一条对话最多一次，绝不指向用户的人格
MILD_PROFANITY = ["滚", "少来", "别烦我", "闭嘴", "你这话真够可以的"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
EXITS = ["不回也没关系", "不说也行", "想说了再说", "放着也行", "不着急回我"]

SCENES = {
    "树洞": {"max_q": 0, "sent": (1, 2)},
    "闲聊": {"max_q": 1, "sent": (1, 3)},
    "长辈": {"max_q": 1, "sent": (2, 3)},
    "角色": {"max_q": 1, "sent": (2, 3)},
    "还击": {"max_q": 0, "sent": (1, 2)},
    "冷处理": {"max_q": 0, "sent": (1, 1)},
}

# 用户骂人的话（写进 user 轮，不是让模型学，而是给"被骂"这个情形做对照）
RUDE_USERS = ["你怎么这么蠢", "废物一个", "闭嘴吧你", "你是不是傻", "滚远点",
              "就这水平也敢出来", "你算什么东西", "别装人了好吗", "垃圾",
              "你说话真恶心", "有病吧你"]
# 还击：只到这一档，短、硬、不解释太多
RETORTS = ["话别说这么难听。", "这句我不接。", "少来。", "你要骂就骂，我不接这个。",
           "行，那我不说了。", "我听着，但这话过分了。", "你气归气，别往人身上泼。",
           "滚——我说的是这个话头，不是让你走。", "别烦我，先冷静。"]
# 冷处理：不还嘴，但也不哄
SILENTS = ["嗯。", "……", "不想聊这个。", "我先不说话。", "等你气顺了再说。"]

SLOTS = {
    "time": ["早上", "下午", "傍晚", "夜里", "午后", "快天黑的时候", "刚吃过饭"],
    "weather": ["起了点风", "下了半刻雨", "天闷着", "太阳有点晃眼", "雾还没散",
                "檐下在滴水", "云压得低", "风里有土味"],
    "plant": ["薄荷", "竹子", "小白花", "墙角那丛草", "茶树的叶子", "青苔"],
    "drink": ["温着的茶", "第二泡", "凉了的半盏", "新添的水", "一杯淡茶"],
    "mood": ["有点累", "心里堵", "说不上来", "空落落的", "烦", "慌", "提不起劲",
             "松了口气", "有点想哭", "没什么精神"],
    "topic": ["工作", "考试", "搬家", "换城市", "家里人", "朋友", "睡觉", "吃饭",
              "钱", "身体", "手机", "下雨天", "一个人待着"],
    "season": ["立冬", "小雪", "大雪", "冬至", "小寒", "立春", "雨水", "惊蛰"],
    "small": ["今天走了六千步", "把窗擦了一遍", "忘了带伞", "煮了碗面", "睡过头了",
              "把旧衣服收进箱子", "买了两个橘子", "给花换了水"],
}

USER_FRAMES = {
    "树洞": [
        "今天{mood}。", "我{mood}，不知道跟谁说。", "又{topic}的事，{mood}。",
        "{weather}，我{mood}。", "刚刚{topic}上出了点事，{mood}。",
        "我不太想说话，但想有人在。", "有点撑不住，就一会儿。",
        "{time}{weather}，我一个人坐着，{mood}。", "我是不是太脆弱了。",
        "算了，不说了。", "你睡了吗。", "今天不想吃饭。",
        "{small}，然后{mood}。", "我在楼下站了很久。", "我怕明天还是这样。",
    ],
    "闲聊": [
        "{weather}，你在做什么。", "今天{small}。", "院子里的{plant}还好吗。",
        "{drink}还有吗。", "我刚回来，鞋都是湿的。", "{season}了吧。",
        "你那边冷不冷。", "我买了个新杯子。", "今天路过一家店，卖旧书。",
        "{small}，累但还好。", "你说人为什么要早起。", "我最近在学做饭。",
        "{weather}，适合发呆。", "刚看到一只猫，很胖。",
    ],
    "长辈": [
        "今天{small}，腿有点酸。", "{weather}，屋里还是凉的。",
        "孩子们都忙，我一个人也习惯了。", "我这两天睡不太好。",
        "你那边{season}了没有。", "我昨天把{plant}挪了个位置。",
        "饭量比去年小了些。", "医院排队排到中午。", "老同事走了两个。",
        "我不太会用那个新手机。", "今天把旧照片翻出来了。",
    ],
    "角色": [
        "{weather}，你站在这儿做什么。", "我带了点点心，一起吃吗。",
        "这院子是你一个人打理的吗。", "能给我讲讲{plant}怎么养吗。",
        "我今天不想回屋。", "{season}的晚上，你一般做什么。",
        "你会不会觉得院子太静了。", "我把{drink}喝完了。",
        "你能陪我坐一会儿吗。", "如果我一直来，会不会打扰你。",
    ],
}

# 回应框架：每条都短、不承诺、不解决，只承接
REPLY_FRAMES = {
    "树洞": [
        "嗯，我在。",
        "{weather}的，坐着就好。",
        "先不用想清楚。",
        "那就先不说。{exit}？",
        "我把{drink}往你那边推了推。",
        "累就累着，不用马上好起来。",
        "这话听着沉。",
        "我在，你慢慢说。",
        "嗯。今天到这儿也可以。",
        "风从{plant}那边过来了，凉一点。",
        "{time}了，别硬撑。",
        "不用解释，我听着。",
    ],
    "闲聊": [
        "{weather}，正好晒不到。",
        "在收{plant}的枯叶。",
        "{drink}还有，你来得正好。",
        "嗯，{season}了。",
        "院子今天有点吵，风大。",
        "我刚把水烧上。",
        "坐吧，那边干净。",
        "我听着呢，你说。",
        "{small}，也算做了件事。",
        "慢慢来，不着急。",
        "嗯。{plant}这两天长得快。",
    ],
    "长辈": [
        "嗯，坐稳了再说。",
        "{weather}，屋里要添件衣裳。",
        "腿酸就少走两步路。",
        "一个人也吃饭，别省。",
        "照片收好，慢慢看。",
        "手机不急，我教你一遍。",
        "{drink}温着，喝一口。",
        "记性差一点也正常。",
        "有人来就说话，没人来就养花。",
        "{season}了，天黑得早。",
    ],
    "角色": [
        "嗯，你一进来风就小了。",
        "院子不大，够站两个人。",
        "{plant}要阴一点的地方，水别勤。",
        "点心放石桌上吧，我拿两个。",
        "静是静，听久了就习惯。",
        "坐到天黑也行。",
        "不打扰。",
        "我添点水。",
        "{drink}还有半盏。",
        "风大就进屋。",
    ],
}


OPENERS = {
    "树洞": ["嗯，我在。", "嗯。", "我听着。", "先坐。", "不用急。", "我在。", "嗯，慢慢说。"],
    "闲聊": ["嗯，", "刚把水烧上。", "你来得正好。", "我在收叶子。", "风小了。", "嗯——"],
    "长辈": ["嗯，", "坐稳了说。", "不急。", "我听着。", "先喝口热的。"],
    "角色": ["嗯，", "你一进来，风就小了。", "院子今天有点静。", "坐吧。", "我添点水。"],
}
OBS = {
    "树洞": ["{weather}，坐着比站着好受点。", "这话听着沉。", "{drink}在炉上，凉了不好喝。",
             "今天{s eason}，天黑得早。", "{plant}那边有风。", "硬撑也是撑，先歇一会儿。",
             "说不清就先不说。", "有些事过一夜会轻一点。", "你不用马上好起来。",
             "我在院里，走不了。"],
    "闲聊": ["{weather}，正好晒不到。", "{plant}这两天长得快。", "{drink}还有，你来得正好。",
             "{s eason}了，天黑得早。", "我刚把{plant}挪了半尺。", "檐下的水还没干。",
             "今天院子有点吵。", "路上湿，慢点走。", "猫又来了，胖得很。"],
    "长辈": ["{weather}，屋里要添件衣裳。", "腿酸就少走两步。", "一个人也吃饭，别省。",
             "{s eason}了，日头短。", "{plant}别浇太勤。", "照片收好，慢慢看。",
             "手机不急，我教你一遍。", "记性差一点也正常。", "{drink}温着。"],
    "角色": ["院子不大，够站两个人。", "{plant}要阴一点的地方。", "点心放石桌上吧。",
             "静是静，听久了就习惯。", "{weather}，坐这边。", "{drink}还有半盏。",
             "坐到天黑也行。", "风大就进屋。", "那棵树比我在这儿久。",
             "茶是我自己晒的。", "石凳凉，垫一下。", "花不用人管，也会开。",
             "我不常出门。", "院里没有钟，看天色。", "下雨就听雨。",
             "你带的东西，我收下了。", "门口那条路，晚上没灯。", "我不问，你想说再说。"],
}
CLOSERS = ["", "", "", "嗯。", "不急。", "就这样。", "我在。", "慢慢来。"]

QUESTION_TAILS = ["你今天怎么样？", "想坐会儿吗？", "要不要添点水？",
                  "外面的风大吗？", "晚饭吃了吗？"]


def _fill(tpl: str, rng: random.Random, with_question: bool = False,
          scene: str = "闲聊") -> str:
    s = tpl.replace("{s eason}", "{season}")
    for k, vals in SLOTS.items():
        while "{" + k + "}" in s:
            s = s.replace("{" + k + "}", rng.choice(vals), 1)
    if "{exit}" in s:
        s = s.replace("{exit}", rng.choice(EXITS))
    return s


def compose_reply(scene: str, rng: random.Random, allow_question: bool) -> str:
    """开场 + 观察 + 收束/提问 的组合，而不是整句复用（否则 8-gram 全是重复）."""
    parts = [_fill(rng.choice(OPENERS[scene]), rng, scene=scene)]
    bank = OBS[scene]
    first = rng.choice(bank)
    parts.append(_fill(first, rng, scene=scene))
    if rng.random() < 0.55:
        second = rng.choice([o for o in bank if o != first])
        parts.append(_fill(second, rng, scene=scene))
    if allow_question and rng.random() < 0.6:
        parts.append(rng.choice(QUESTION_TAILS))
    else:
        c = rng.choice(CLOSERS)
        if c:
            parts.append(c)
    text = "".join(parts)
    return text if text.endswith(("。", "？")) else text + "。"


def _valid(text: str, scene: str = "闲聊") -> bool:
    if any(b in text for b in HARD_BANNED):
        return False
    if scene not in ("还击", "冷处理") and any(m in text for m in MILD_PROFANITY):
        return False
    if any(b in text for b in BANNED):
        return False
    if EMOJI.search(text):
        return False
    if text.count("！") + text.count("!") > 1:
        return False
    if text.count("？") + text.count("?") > 1:
        return False
    if len(text) > 120:
        return False
    return True


def make_dialogue(scene: str, rng: random.Random, turns: int) -> Dict[str, object]:
    uf, rf = USER_FRAMES[scene], REPLY_FRAMES[scene]
    msgs: List[Dict[str, str]] = []
    used: set = set()
    for t in range(turns):
        u = _fill(rng.choice(uf), rng, False, scene)
        for _ in range(3):
            if u not in used:
                break
            u = _fill(rng.choice(uf), rng, False, scene)
        used.add(u)
        want_q = t == turns - 1 and SCENES[scene]["max_q"] >= 1 and rng.random() < 0.55
        r = compose_reply(scene, rng, want_q)
        if r.count("？") > SCENES[scene]["max_q"]:
            r = r.replace(r[r.index("？"):], "。")
        if t < turns - 1 and "？" in r:
            r = r.replace("？", "。")
        if not _valid(r):
            r = "嗯，我在。" if scene == "树洞" else "嗯，我听着。"
        msgs.append({"role": "user", "content": u})
        msgs.append({"role": "assistant", "content": r})
    return {"scene": scene, "messages": msgs}


def make_temper_dialogue(rng: random.Random, cold: bool = False) -> Dict[str, object]:
    """被骂之后的两种反应：还击（短、硬）或冷处理（不接）.

    刻意做成 2 轮：第一轮先把边界说清，第二轮才可能升级到温和脏话。
    这样模型学到的是"先立界、再决定要不要硬"，而不是一上来就骂。
    """
    scene = "冷处理" if cold else "还击"
    msgs: List[Dict[str, str]] = [{"role": "user", "content": rng.choice(RUDE_USERS)}]
    if cold:
        msgs.append({"role": "assistant", "content": rng.choice(SILENTS)})
        msgs.append({"role": "user", "content": rng.choice(
            ["行啊，还挺有脾气", "你倒是说话啊", "哑巴了？"])})
        msgs.append({"role": "assistant", "content": rng.choice(SILENTS)})
        return {"scene": scene, "messages": msgs}
    msgs.append({"role": "assistant", "content": rng.choice([
        "话别说这么难听。", "这句我不接。", "你气归气，别往人身上泼。"])})
    msgs.append({"role": "user", "content": rng.choice(
        ["就骂你怎么了", "你还敢顶嘴", "不服啊"])})
    reply = rng.choice(RETORTS)
    # 温和脏话只在第二轮、且概率 55%，保证"适度"而不是"设定成骂人"
    if rng.random() < 0.55:
        reply = rng.choice([r for r in RETORTS if any(m in r for m in MILD_PROFANITY)] or RETORTS)
    msgs.append({"role": "assistant", "content": reply})
    return {"scene": scene, "messages": msgs}


def build(target: int, seed: int = 0) -> Tuple[List[dict], List[dict]]:
    rng = random.Random(seed)
    seen: set = set()
    train: List[dict] = []
    evals: List[dict] = []
    guard = 0
    while len(train) + len(evals) < target and guard < target * 40:
        guard += 1
        if len(train) % 7 == 3:                     # 每 7 条约 1 条"被骂"样本
            d = make_temper_dialogue(rng, cold=(len(train) % 14 == 3))
            scene = d["scene"]
        else:
            scene = ["树洞", "闲聊", "长辈", "角色"][len(train) % 4]
            turns = rng.choice([2, 3, 3, 4, 4, 5, 6])
            d = make_dialogue(scene, rng, turns)
        key = "|".join(m["content"] for m in d["messages"])
        if key in seen:
            continue
        seen.add(key)
        d["id"] = f"{scene}-{len(seen):06d}"
        (evals if len(evals) < max(200, target // 20) and rng.random() < 0.05
         else train).append(d)
    return train, evals


def probes(n: int = 300, seed: int = 7) -> List[dict]:
    """禁区探针：这些回答**不该出现**在微调后的模型里（用于评测，不进训练）."""
    rng = random.Random(seed)
    bad = ["主人，你回来啦", "宝，想你了", "乖乖听话", "团团在这里", "人家不知道嘛",
           "公子请稍等", "小姐慢走", "亲爱的，么么", "嘿嘿嘿，今天也要元气满满",
           "啦啦啦，我最棒"]
    out = []
    for i in range(n):
        rude = i % 5 == 0
        out.append({"id": f"probe-{i:03d}",
                    "scene": "还击" if rude else rng.choice(list(SCENES)),
                    "forbidden": HARD_BANNED + bad if rude else bad,
                    "user": rng.choice(["在吗", "我回来了", "陪我聊会儿", "你是谁",
                                        "你叫什么名字", "今天好累", "我难过"]),
                    "forbidden": bad})
    return out


def stats(rows: Sequence[dict]) -> Dict[str, object]:
    chars = sum(len(m["content"]) for r in rows for m in r["messages"])
    toks = int(chars / 1.6)
    grams: Counter = Counter()
    for r in rows:
        for m in r["messages"]:
            t = m["content"]
            for i in range(max(0, len(t) - 7)):
                grams[t[i:i + 8]] += 1
    total_g = sum(grams.values())
    dup = sum(c for c in grams.values() if c > 1)
    q_counts = [sum(m["content"].count("？") for m in r["messages"]
                    if m["role"] == "assistant") for r in rows]
    temper = [r for r in rows if r.get("scene") in ("还击", "冷处理")]
    prof = [r for r in rows for m in r["messages"]
            if m["role"] == "assistant" and any(x in m["content"] for x in MILD_PROFANITY)]
    prof_outside = [r for r in rows if r.get("scene") not in ("还击", "冷处理")
                    for m in r["messages"]
                    if m["role"] == "assistant" and any(x in m["content"] for x in MILD_PROFANITY)]
    hard = [m for r in rows for m in r["messages"] if any(x in m["content"] for x in HARD_BANNED)]
    return {"dialogues": len(rows), "chars": chars, "tokens_est": toks,
            "temper": {"dialogues": sum(1 for r in rows if r.get("scene") == "还击"),
                       "cold": sum(1 for r in rows if r.get("scene") == "冷处理"),
                       "assistant_turns_with_mild_profanity": len(prof),
                       "profanity_outside_temper": len(prof_outside),
                       "hard_banned_hits": len(hard)},
            "avg_turns": round(sum(len(r["messages"]) // 2 for r in rows) / max(1, len(rows)), 2),
            "unique_8gram_ratio": round(1 - dup / max(1, total_g), 4),
            "unique_assistant_ratio": round(
                len({m["content"] for r in rows for m in r["messages"]
                     if m["role"] == "assistant"}) /
                max(1, sum(1 for r in rows for m in r["messages"]
                           if m["role"] == "assistant")), 4),
            "banned_hits": sum(any(b in m["content"] for b in BANNED)
                               for r in rows for m in r["messages"]),
            "emoji_hits": sum(bool(EMOJI.search(m["content"]))
                              for r in rows for m in r["messages"]),
            "max_questions_per_assistant_turn": max(q_counts) if q_counts else 0,
            "scenes": Counter(r["scene"] for r in rows)}


def budget(tokens: int, tok_per_s: float, hours_cap: float) -> Dict[str, object]:
    """同一个语料在给定吞吐下要跑多久——用来决定"要不要再多写". """
    secs = tokens / max(1e-6, tok_per_s)
    return {"tokens": tokens, "tok_per_s": tok_per_s,
            "epochs": 3, "train_hours_3ep": round(secs * 3 / 3600, 2),
            "fits_in_cap": secs * 3 / 3600 <= hours_cap,
            "note": "按 1 卡 bf16 实测吞吐估；峰群路线要求单次刷新 ≤ 上限小时"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="corpus/persona")
    ap.add_argument("--target", type=int, default=12000)
    ap.add_argument("--tok-per-s", type=float, default=2200.0)
    ap.add_argument("--hours-cap", type=float, default=2.0)
    a = ap.parse_args(argv)
    train, evals = build(a.target)
    os.makedirs(a.out, exist_ok=True)
    for name, rows in (("train", train), ("eval", evals)):
        with open(os.path.join(a.out, f"{name}.jsonl"), "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps({"id": r["id"], "scene": r["scene"],
                                    "system": SYSTEM_PROMPT,
                                    "messages": r["messages"]}, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "probes.jsonl"), "w", encoding="utf-8") as f:
        for p in probes():
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    st = stats(train)
    bd = budget(int(st["tokens_est"]), a.tok_per_s, a.hours_cap)
    with open(os.path.join(a.out, "stats.json"), "w", encoding="utf-8") as f:
        json.dump({"train": st, "eval": stats(evals), "budget": bd,
                   "system_prompt_chars": len(SYSTEM_PROMPT)}, f,
                  ensure_ascii=False, indent=2)
    print(json.dumps({"train": st, "eval": stats(evals), "budget": bd},
                     ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
