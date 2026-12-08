"""有状态顺序抽取（Stateful Sequential Extraction）。

对朴素"分块独立抽取 + 合并"架构的根本改进：按剧情顺序逐段抽取，并把累积的
【世界状态】（角色规范名、生死/位置/持有、已用谓词）作为上下文注入下一段的
提示词，强制跨段一致。这解决了之前全书分析暴露的三类 artifact：

    1. 实体名不统一  -> 用角色注册表 + 别名映射 + 模糊合并
    2. 谓词/命名漂移  -> 把已用谓词喂回提示词，强制复用
    3. 跨段状态断裂  -> 把当前世界状态喂回提示词

按"章"切分（比 2000 字符小块更连贯），支持断点续跑与节流退避。
"""
from __future__ import annotations

import difflib
import json
import os
import re
import sys
import time
from typing import Optional

from . import llm_extractor
from .model import Character, Event, F, Fact, Story

# ---------------------------------------------------------------------------
# 世界状态
# ---------------------------------------------------------------------------

_LIFE = {"alive", "dead"}
_LOC = {"at", "in", "located", "at_location"}
_POSSESS = {"has", "owns", "carries", "holds"}


class WorldState:
    """跨段累积的世界状态：角色注册表、别名、谓词词表。"""

    def __init__(self) -> None:
        self.aliases: dict[str, str] = {}              # 变体 -> 规范名
        self.characters: dict[str, dict] = {}          # 规范名 -> {alive, location, has}
        self.predicates: set[str] = set()

    # -- 实体消解 -----------------------------------------------------------

    @staticmethod
    def _norm(s: str) -> str:
        return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", s.lower())

    def _register(self, name: str) -> dict:
        n = self.aliases.get(name, name)
        if n not in self.characters:
            self.characters[n] = {"alive": True, "location": None, "has": set()}
        return self.characters[n]

    def merge_entity(self, name: str) -> str:
        """把一个角色名映射到规范名（精确别名 / 归一相等 / 高相似模糊合并 / 新实体）。"""
        if not name:
            return name
        if name in self.aliases:
            return self.aliases[name]
        if name in self.characters:
            return name
        norm = self._norm(name)
        best, best_r = None, 0.0
        for canon in self.characters:
            cn = self._norm(canon)
            if cn == norm:
                self.aliases[name] = canon
                return canon
            r = difflib.SequenceMatcher(None, norm, cn).ratio()
            if r > best_r:
                best, best_r = canon, r
        if best is not None and best_r >= 0.85:
            self.aliases[name] = best
            return best
        self._register(name)
        return name

    def map_arg(self, arg: str) -> str:
        """事实参数映射：已知别名则替换，否则原样（不把非角色参数注册为角色）。"""
        return self.aliases.get(arg, arg)

    # -- 规范化 + 状态更新 --------------------------------------------------

    def _norm_fact(self, f) -> Optional[list]:
        if not f:
            return None
        pred = str(f[0])
        self.predicates.add(pred)
        return [pred] + [self.map_arg(str(a)) for a in f[1:]]

    def normalize_payload(self, payload: dict) -> dict:
        for c in payload.get("characters", []):
            if c.get("name"):
                c["name"] = self.merge_entity(c["name"])
        for e in payload.get("events", []):
            if e.get("actor"):
                e["actor"] = self.merge_entity(e["actor"])
            e["observers"] = [self.merge_entity(o) for o in e.get("observers", [])]
            for k in ("preconditions", "adds", "deletes", "observes", "knowledge"):
                e[k] = [x for x in (self._norm_fact(f) for f in (e.get(k) or [])) if x]
            if e.get("goal_fact"):
                e["goal_fact"] = self._norm_fact(e["goal_fact"])
        for k in ("initial_facts", "irreversible"):
            payload[k] = [x for x in (self._norm_fact(f) for f in (payload.get(k) or [])) if x]
        return payload

    def ingest(self, payload: dict) -> None:
        facts = list(payload.get("initial_facts") or [])
        for e in payload.get("events", []):
            facts += e.get("adds") or []
        for f in facts:
            if not f:
                continue
            pred, args = f[0], f[1:]
            if pred in _LIFE and args:
                self._register(args[0])["alive"] = (pred == "alive")
            elif pred in _LOC and len(args) >= 2:
                self._register(args[0])["location"] = args[1]
            elif pred in _POSSESS and len(args) >= 2:
                self._register(args[0])["has"].add(args[1])

    def context(self) -> str:
        if not self.characters:
            return "【已知角色】无（故事开头）\n【已用谓词】无"
        lines = ["【已知角色（务必复用这些规范名，禁止翻译人名或同人异名）】"]
        for name, info in self.characters.items():
            s = f"- {name}（{'在世' if info['alive'] else '已死'}"
            if info["location"]:
                s += f"，位于 {info['location']}"
            if info["has"]:
                s += f"，持有 {', '.join(sorted(info['has']))}"
            lines.append(s + "）")
        lines.append("【已用谓词（请沿用，勿为同义新造谓词）】" + (", ".join(sorted(self.predicates)) or "无"))
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# 提示词
# ---------------------------------------------------------------------------

_EXTRA = """
【跨段一致性要求（极重要）】
- 必须复用下方"已知角色"给出的规范名；禁止翻译人名、禁止同一个人用不同名字。
- 必须复用"已用谓词"；不要为同一含义新造谓词（已有 at 就不要再造 located/in）。
- initial_facts 只放本段新引入、且在本段事件之前就成立的世界设定；不要重复罗列上文已建立的事实。
- knowledge 只放角色作出该行动真正依赖的、且文本未表明其已知的关键信息；
  不要把"他知道自己在哪、自己有什么"这类常识放进 knowledge。

【移动与场景（减少地点类误报）】
- 角色从 A 地到 B 地时，必须发出显式移动事件：deletes ["at", 角色, A]，adds ["at", 角色, B]。
  这样后续事件的 at 前置条件才有来源。
- 每个事件只涉及该段场景中实际出现的人物；不要把其他场景/时间线的人物牵扯进来。

【物品（减少持有类误报）】
- 日常随身物品（衣物、鞋子、常用工具、火柴等）不要作为行动成立的必要 precondition；
  只有当剧情明确写了"获得 / 失去 / 使用某关键物品"时才用 has 谓词建模。
"""


def _contextual_prompt(text: str, state: WorldState) -> list[dict]:
    system = llm_extractor._SCHEMA_DOC + _EXTRA
    user = f"{state.context()}\n\n{llm_extractor._EXAMPLE}\n\n现在请抽取以下文本（只输出 JSON）：\n\n{text}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


# ---------------------------------------------------------------------------
# 章节切分
# ---------------------------------------------------------------------------

_CHAPTER_RE = re.compile(
    r"^\s*(?:[IVXLC]+\.|[Cc][Hh][Aa][Pp][Tt][Ee][Rr]\s+[0-9IVXLC]+\.?|第[一二三四五六七八九十百]+章)\s*$",
    re.M,
)


def split_chapters(text: str) -> list[str]:
    marks = [m.start() for m in _CHAPTER_RE.finditer(text)]
    if len(marks) < 2:
        return [text]
    chapters = []
    for i, pos in enumerate(marks):
        end = marks[i + 1] if i + 1 < len(marks) else len(text)
        chapters.append(text[pos:end])
    return chapters


def split_units(text: str, max_chars: int = 8000) -> list[str]:
    """先按章切分；超长章节再按段落切分，使每单元不超过 max_chars。"""
    units: list[str] = []
    for ch in split_chapters(text):
        if len(ch) <= max_chars:
            units.append(ch)
        else:
            units.extend(llm_extractor.split_text(ch, max_chars))
    return [u for u in units if u.strip()]


# ---------------------------------------------------------------------------
# 抽取调用（节流 + 退避）
# ---------------------------------------------------------------------------

def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3]
    return json.loads(raw)


def _call_with_retry(messages: list[dict], model: Optional[str],
                     max_tokens: int = 24000, temperature: float = 0.0,
                     retries: int = 5) -> str:
    for attempt in range(1, retries + 1):
        try:
            return llm_extractor.chat(messages, json_mode=True, model=model,
                                      max_tokens=max_tokens, temperature=temperature)
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            wait = 15 * attempt if "429" in msg else 5 * attempt
            print(f"  [重试 {attempt}/{retries}] {type(e).__name__}: {msg[:90]} (等待 {wait}s)",
                  file=sys.stderr, flush=True)
            if attempt == retries:
                raise
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _extract_payload(messages: list[dict], model: Optional[str], parse_retries: int = 4) -> dict:
    """调用 LLM 并解析 JSON；若输出被截断/非法，纠偏重试。"""
    last: Optional[Exception] = None
    for attempt in range(1, parse_retries + 1):
        temp = 0.0 if attempt == 1 else 0.4  # 首次确定，重试打破确定性
        raw = _call_with_retry(messages, model, max_tokens=24000, temperature=temp)
        try:
            return _parse_json(raw)
        except json.JSONDecodeError as e:
            last = e
            print(f"  [JSON 不完整 {attempt}/{parse_retries}] {str(e)[:80]}，纠偏重试...",
                  file=sys.stderr, flush=True)
            messages = list(messages) + [{
                "role": "user",
                "content": "上次输出被截断，不是合法 JSON。请重新输出【完整合法】的 JSON："
                           "保持简洁、避免冗长，确保所有括号与引号闭合。",
            }]
    raise last  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def stateful_extract(text: str, model: Optional[str] = None,
                     out_dir: Optional[str] = None, max_chars: int = 8000,
                     throttle: float = 2.0, title: str = "未命名",
                     progress: bool = True) -> Story:
    units = split_units(text, max_chars)
    state = WorldState()
    payloads: list[dict] = []

    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    for i, unit in enumerate(units):
        path = os.path.join(out_dir, f"unit_{i:03d}.json") if out_dir else None
        cached = path and os.path.exists(path)
        if progress:
            tag = "续跑" if cached else "抽取"
            print(f"[{i + 1}/{len(units)}] {tag} {len(unit)} 字符...", file=sys.stderr, flush=True)

        if cached:
            payload = json.load(open(path, encoding="utf-8"))
        else:
            payload = _extract_payload(_contextual_prompt(unit, state), model)

        payload = state.normalize_payload(payload)
        if path and not cached:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        state.ingest(payload)
        payloads.append(payload)

        if not cached and throttle:
            time.sleep(throttle)

    return _build_story(payloads, title)


def _to_fact(f) -> Optional[Fact]:
    if not f:
        return None
    return F(str(f[0]), *[str(a) for a in f[1:]])


def _build_story(payloads: list[dict], title: str) -> Story:
    chars: dict[str, Character] = {}
    for p in payloads:
        for c in p.get("characters", []):
            n = c.get("name")
            if n and n not in chars:
                chars[n] = Character(name=n,
                                     desires=[str(d) for d in c.get("desires", [])],
                                     capabilities=[],  # 丢弃能力表，避免动作粒度噪声
                                     initial_beliefs=[])

    initial, seen = [], set()
    for p in payloads:
        for f in p.get("initial_facts") or []:
            ff = _to_fact(f)
            if ff and ff not in seen:
                seen.add(ff)
                initial.append(ff)

    events, t = [], 0
    for p in payloads:
        for e in sorted(p.get("events", []), key=lambda x: x.get("time", 0)):
            t += 1
            events.append(Event(
                id=f"e{t}", action=str(e.get("action", "")),
                actor=e.get("actor") if e.get("actor") else None,
                time=t,
                preconditions=[x for x in (_to_fact(f) for f in e.get("preconditions") or []) if x],
                adds=[x for x in (_to_fact(f) for f in e.get("adds") or []) if x],
                deletes=[x for x in (_to_fact(f) for f in e.get("deletes") or []) if x],
                observes=[x for x in (_to_fact(f) for f in e.get("observes") or []) if x],
                observers=[str(o) for o in e.get("observers", [])],
                knowledge=[x for x in (_to_fact(f) for f in e.get("knowledge") or []) if x],
                key=bool(e.get("key")),
                goal=None,
                confidence=float(e.get("confidence", 1.0)),
            ))

    irreversible, seen_irr = [], set()
    for p in payloads:
        for f in p.get("irreversible") or []:
            ff = _to_fact(f)
            if ff and ff not in seen_irr:
                seen_irr.add(ff)
                irreversible.append(ff)

    # 不合并各段 mutex_pairs（跨段并集会造成 alive/dead 假互斥刷屏）；
    # 改用事件 add/delete 语义 + irreversible 检查。
    return Story(title=title, characters=list(chars.values()),
                 initial_facts=initial, events=events, irreversible=irreversible)