"""NLP 事件抽取层（Extraction Layer）—— 对应 FRAN 第 2 层。

把自然语言句子（受控/分词形式）转换为结构化 Event，桥接"文本层"与"统一知识库"。

这是一个**基于规则的受控抽取器**（controlled extraction），而非开放域 NLP：
    - 动词词典（lexicon）把动作映射为 STRIPS 式的前置/添加/删除。
    - 维护"当前位置"等运行状态，自动推断删除效果（如"到达"会删除旧地点）。
    - 指代消解：代词（他/她/它/他们）回溯到最近的执行者。
    - 中文分词：可选地用 jieba 对未分词句子做切分（tokenize=True）。

扩展方式：向 RULES 追加一条 Rule(正则, 构建函数) 即可支持新的动作句型。

说明：真实开放域小说文本需要分词/指代消解/关系抽取（spaCy/LLM 等），本模块
演示的是"抽取层"与推理层的接口，规则本身可替换为任意抽取后端。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from .model import Character, Event, F, Fact, Story

# 代词（指代消解时回溯到最近执行者）
_PRONOUNS = {"他", "她", "它", "他们", "她们", "它们"}


# ---------------------------------------------------------------------------
# 规则定义：每条规则 = 正则（带命名组）+ 构建函数
# ---------------------------------------------------------------------------


@dataclass
class Rule:
    name: str
    pattern: re.Pattern
    build: Callable[["Extractor", "re.Match", str, int], Event]


def _build_travel(ex: "Extractor", m: "re.Match", eid: str, time: int) -> Event:
    subj, loc = m.group("subj"), m.group("loc")
    pre, deletes = [], []
    if subj in ex.location:
        pre.append(F("at", subj, ex.location[subj]))
        deletes.append(F("at", subj, ex.location[subj]))
    ex.location[subj] = loc
    return Event(id=eid, action="赶路", actor=subj, time=time,
                 preconditions=pre, adds=[F("at", subj, loc)], deletes=deletes)


def _build_kill(ex: "Extractor", m: "re.Match", eid: str, time: int) -> Event:
    subj, obj = m.group("subj"), m.group("obj")
    return Event(id=eid, action="杀死", actor=subj, time=time,
                 preconditions=[F("alive", obj)],
                 adds=[F("dead", obj)], deletes=[F("alive", obj)])


def _build_get(ex: "Extractor", m: "re.Match", eid: str, time: int) -> Event:
    subj, obj = m.group("subj"), m.group("obj")
    return Event(id=eid, action="获取", actor=subj, time=time,
                 adds=[F("has", subj, obj)])


def _build_cast(ex: "Extractor", m: "re.Match", eid: str, time: int) -> Event:
    subj = m.group("subj")
    return Event(id=eid, action="施法", actor=subj, time=time)


def _build_observe(ex: "Extractor", m: "re.Match", eid: str, time: int) -> Event:
    subj, obj = m.group("subj"), m.group("obj")
    return Event(id=eid, action="观察", actor=subj, time=time,
                 observes=[F("known", subj, obj)])


# 动作动词词典：中文 + 英文。实体用 \S+（分词后的非空白串）匹配。
RULES: list[Rule] = [
    Rule("travel", re.compile(
        r"(?P<subj>\S+) (?:前往|到达|来到|去了|goes to|arrives at|travels to) (?P<loc>\S+)"),
        _build_travel),
    Rule("kill", re.compile(
        r"(?P<subj>\S+) (?:杀死|杀|kills) (?P<obj>\S+)"),
        _build_kill),
    Rule("get", re.compile(
        r"(?P<subj>\S+) (?:获得|拿到|得到|gets|picks up) (?P<obj>\S+)"),
        _build_get),
    Rule("cast", re.compile(
        r"(?P<subj>\S+) (?:施法|施放魔法|casts a spell)"),
        _build_cast),
    Rule("observe", re.compile(
        r"(?P<subj>\S+) (?:遇见|看到|得知|sees|learns of) (?P<obj>\S+)"),
        _build_observe),
]


# ---------------------------------------------------------------------------
# 抽取器
# ---------------------------------------------------------------------------


class Extractor:
    """把句子序列解析为 Event 列表，维护运行状态（当前位置、最近执行者）。"""

    def __init__(self, characters: list[Character], user_words: Optional[list[str]] = None):
        self.characters = {c.name: c for c in characters}
        self.location: dict[str, str] = {}
        self.last_actor: Optional[str] = None
        self.user_words: list[str] = user_words or []
        self._counter = 0

    # -- 预处理：指代消解 / 分词 -------------------------------------------

    def _resolve_pronouns(self, sent: str) -> str:
        if not self.last_actor:
            return sent
        tokens = [self.last_actor if t in _PRONOUNS else t for t in sent.split()]
        return " ".join(tokens)

    def _segment(self, sent: str) -> str:
        """用 jieba 对未分词中文句子切分，并加入用户词（角色名/专名）。"""
        import jieba
        for name in self.characters:
            jieba.add_word(name)
        for w in self.user_words:
            jieba.add_word(w)
        return " ".join(jieba.cut(sent))

    # -- 解析 ---------------------------------------------------------------

    def parse(self, sentences: list[str], tokenize: bool = False) -> list[Event]:
        events: list[Event] = []
        for i, sent in enumerate(sentences):
            if tokenize:
                sent = self._segment(sent)
            sent = self._resolve_pronouns(sent)
            ev = self._parse_one(sent, time=i + 1)
            if ev is not None:
                events.append(ev)
                if ev.actor is not None and ev.actor not in _PRONOUNS:
                    self.last_actor = ev.actor
        return events

    def _parse_one(self, sent: str, time: int) -> Optional[Event]:
        for rule in RULES:
            m = rule.pattern.search(sent)
            if m:
                self._counter += 1
                return rule.build(self, m, f"e{self._counter}", time)
        return None


def extract_story(
    title: str,
    sentences: list[str],
    characters: Optional[list[Character]] = None,
    axioms: Optional[list] = None,
    irreversible: Optional[list[Fact]] = None,
    resources: Optional[list] = None,
    resource_effects: Optional[list] = None,
    user_words: Optional[list[str]] = None,
    tokenize: bool = False,
) -> Story:
    """从句子直接构建一个 Story（自动补充角色存活初始事实）。

    tokenize=True 时，先用 jieba 对中文句子分词（配合 user_words 提供专名）。
    """
    chars = list(characters or [])
    names = {c.name for c in chars}

    # 从句子中自动发现未声明的人物名（视为普通角色，无能力/欲望）
    def _preprocess(sent: str) -> str:
        if tokenize:
            # 提前切分以便发现实体；但需要 jieba，这里先原样，发现逻辑在 parse 后补
            pass
        return sent

    # 发现实体：先做一次（不切分）粗略扫描，再从分词结果补
    discovered = set()
    probe = Extractor(chars, user_words)
    for sent in sentences:
        s = probe._segment(sent) if tokenize else sent
        for rule in RULES:
            m = rule.pattern.search(s)
            if m:
                discovered.add(m.group("subj"))
                if m.groupdict().get("obj"):
                    discovered.add(m.group("obj"))
    for n in discovered:
        if n not in names:
            chars.append(Character(name=n))
            names.add(n)

    initial_facts = [F("alive", c.name) for c in chars]
    extractor = Extractor(chars, user_words)
    events = extractor.parse(sentences, tokenize=tokenize)

    return Story(
        title=title,
        characters=chars,
        initial_facts=initial_facts,
        events=events,
        axioms=axioms or [],
        irreversible=irreversible or [],
        resources=resources or [],
        resource_effects=resource_effects or [],
    )
