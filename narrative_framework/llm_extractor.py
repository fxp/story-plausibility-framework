"""LLM 抽取后端（LLM Extraction Backend）—— 让框架"读得懂"真实文本。

解决规则抽取器（extractor.py）无法处理真实小说的问题：调用大模型（默认 Ollama
Cloud）把一段叙事文本转换为框架的 Story 结构（角色/事件/事实/公理），然后即可
交给现有六个检验器做合理性分析。

架构：
    文本  ->  [LLM: 结构化抽取]  ->  Story  ->  analyze()/verdict()

安全：
    API key 从环境变量 OLLAMA_API_KEY 或项目根目录 .env 文件读取（.env 已被
    .gitignore 忽略）。绝不硬编码 key，绝不提交 key。

用法：
    from narrative_framework import llm_extractor
    story = llm_extractor.extract_story("爱丽丝前往城堡，杀死了恶龙。")
    print(verdict(story))

命令行（分析整本书）：
    python -m narrative_framework.llm_extractor book.txt --chunk-size 2000
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

from .model import Character, Event, Fact, F, MutexAxiom, Story

DEFAULT_BASE_URL = "https://ollama.com/v1"
DEFAULT_MODEL = "glm-5.4"


@dataclass
class LLMConfig:
    """单次请求使用的 LLM 配置（供 Web App 等按请求传入，覆盖环境变量）。

    api_key 只在本次调用内使用，不会被写入磁盘或日志。
    """
    base_url: str
    model: str
    api_key: str
    reasoning_effort: Optional[str] = None
    extra: Optional[dict] = None


# ---------------------------------------------------------------------------
# 配置与 API 调用
# ---------------------------------------------------------------------------

def load_env(path: Optional[str] = None) -> dict[str, str]:
    """极简 .env 解析（无第三方依赖）。已存在的环境变量优先。"""
    path = path or os.path.join(os.getcwd(), ".env")
    out: dict[str, str] = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _merged_env() -> dict[str, str]:
    env: dict[str, str] = dict(os.environ)
    for k, v in load_env().items():
        env.setdefault(k, v)
    return env


def get_config() -> tuple[str, str, str]:
    """返回 (base_url, model, api_key)。

    优先使用通用 LLM_* 变量（可指向任意 OpenAI 兼容端点）；否则回退到 OLLAMA_*。
    """
    env = _merged_env()
    base_url = (env.get("LLM_BASE_URL") or env.get("OLLAMA_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    model = env.get("LLM_MODEL") or env.get("OLLAMA_MODEL") or DEFAULT_MODEL
    api_key = env.get("LLM_API_KEY") or env.get("OLLAMA_API_KEY") or ""
    return base_url, model, api_key


def chat(messages: list[dict], json_mode: bool = True,
         temperature: float = 0.0, max_tokens: Optional[int] = None,
         model: Optional[str] = None, config: Optional["LLMConfig"] = None) -> str:
    """调用 OpenAI 兼容的 /chat/completions，返回文本内容。

    config 给定时使用其 base_url/model/api_key（按请求配置，互不干扰）；
    否则回退到环境变量 / .env。
    """
    if config is not None:
        base_url = config.base_url.rstrip("/")
        api_key = config.api_key
        model = model or config.model
        effort = config.reasoning_effort
        extra = config.extra
    else:
        base_url, cfg_model, api_key = get_config()
        model = model or cfg_model
        effort = _merged_env().get("LLM_REASONING_EFFORT")
        extra_json = _merged_env().get("LLM_EXTRA_JSON")
        extra = json.loads(extra_json) if extra_json else None

    if not api_key:
        raise RuntimeError("未提供 API key：请在 Web 界面填写，或设置 LLM_API_KEY 环境变量 / 写入 .env")

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    # 关闭/调整思考（部分模型支持 reasoning_effort；对抽取更省时省 token）
    if effort:
        payload["reasoning_effort"] = effort
    # 额外请求体参数（如 enable_thinking）
    if extra:
        payload.update(extra)

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=600) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# 事实 / JSON 解析
# ---------------------------------------------------------------------------

def parse_fact(obj: Any) -> Fact:
    """把 LLM 输出的事实（列表或字典）解析为 Fact。"""
    if isinstance(obj, (list, tuple)):
        if not obj:
            raise ValueError(f"空事实: {obj!r}")
        return F(str(obj[0]), *[str(x) for x in obj[1:]])
    if isinstance(obj, dict):
        return F(str(obj.get("predicate", "")), *[str(x) for x in obj.get("args", [])])
    raise ValueError(f"无法解析事实: {obj!r}")


def _facts(obj: Any) -> list[Fact]:
    if obj is None:
        return []
    return [parse_fact(f) for f in obj]


# ---------------------------------------------------------------------------
# 抽取提示词
# ---------------------------------------------------------------------------

_SCHEMA_DOC = """\
你是一个叙事结构化抽取器。把给定的叙事文本转换为下面这个 JSON 结构，用于剧情合理性分析。

输出 JSON 结构（严格遵守）：
{
  "title": "故事标题",
  "characters": [
    {"name": "角色名", "desires": ["想达成的目标，用短语"], "capabilities": ["该角色会做的动作类型"], "initial_beliefs": [["predicate", "arg"], ...]}
  ],
  "initial_facts": [["predicate", "arg1", "arg2"], ...],
  "events": [
    {
      "id": "e1", "action": "动作名", "actor": "角色名或 null",
      "time": 1,
      "preconditions": [["predicate", "arg"], ...],
      "adds": [["predicate", "arg"], ...],
      "deletes": [["predicate", "arg"], ...],
      "observes": [["predicate", "arg"], ...],
      "observers": ["旁观角色名"],
      "knowledge": [["predicate", "arg"], ...],
      "key": false,
      "goal": "该行动服务的欲望（来自角色的 desires，若无关填 null）",
      "goal_fact": ["predicate", "arg"] 或 null,
      "confidence": 1.0
    }
  ],
  "irreversible": [["predicate", "arg"], ...],
  "mutex_pairs": [[["predicate","arg"], ["predicate","arg"]], ...]
}

字段含义与规则：
- fact 一律用 ["predicate", "arg1", ...] 列表表示；谓词用英文小写动词或属性名。
- 每个事件：preconditions 是执行前必须为真的条件；adds 是执行后新增的事实；
  deletes 是执行后消失的事实（adds/deletes 要语义互补，如杀死会 adds dead 并 deletes alive）。
- 死亡是不可逆的：死亡事实要同时放进 irreversible。
- 互斥事实（如 alive(x) 与 dead(x) 不能同时为真）放进 mutex_pairs。
- knowledge 是该角色执行此行动时"必须已经知道"的事实；observes 是本次行动新获知的事实。
- key=true 表示关键转折点（需要充分铺垫）。goal 应取自角色的 desires，做不到就填 null。
- 角色能力 capabilities 若无法判断就留空数组。

【最重要】忠于原文，禁止补全：
- 只抽取文本中明确陈述或直接蕴含的事实。绝不为让故事"连贯"而编造或补全信息。
- initial_facts 只放故事一开始就成立的事实；initial_beliefs 只放文本明确说角色已知的事。
- 若某事件缺少必要前提（例如"没有剑却杀死了敌人""角色用了它根本不知道的弱点"），
  就让 preconditions/knowledge 保留该缺口，或干脆不把缺失的武器/知识写进 initial_facts 与
  initial_beliefs——让下游检验器去发现这些漏洞，而不是由你补上。
- 不要假设角色"应该知道"或"应该拥有"任何文本未提及的东西。
- 只输出 JSON，不要输出任何解释文字。"""

_EXAMPLE = """\
示例文本（自洽）："骑士爱丽丝住在村庄，她得知恶龙占据了城堡。爱丽丝前往城堡，用圣剑杀死了恶龙。"

示例输出：
{
  "title": "屠龙",
  "characters": [
    {"name": "爱丽丝", "desires": ["屠龙"], "capabilities": ["赶路", "杀死"], "initial_beliefs": [["at","dragon","castle"]]}
  ],
  "initial_facts": [["alive","爱丽丝"], ["alive","恶龙"], ["at","爱丽丝","village"], ["at","dragon","castle"], ["has","爱丽丝","圣剑"]],
  "events": [
    {"id":"e1","action":"赶路","actor":"爱丽丝","time":1,
     "preconditions":[["at","爱丽丝","village"]],
     "adds":[["at","爱丽丝","castle"]],"deletes":[["at","爱丽丝","village"]],
     "observes":[],"observers":[],"knowledge":[],"key":false,"goal":"屠龙","goal_fact":null,"confidence":1.0},
    {"id":"e2","action":"杀死","actor":"爱丽丝","time":2,
     "preconditions":[["at","爱丽丝","castle"],["at","dragon","castle"],["has","爱丽丝","圣剑"],["alive","恶龙"]],
     "adds":[["dead","恶龙"]],"deletes":[["alive","恶龙"]],
     "observes":[],"observers":[],"knowledge":[],"key":true,"goal":"屠龙","goal_fact":null,"confidence":1.0}
  ],
  "irreversible":[["dead","恶龙"]],
  "mutex_pairs":[[["alive","恶龙"],["dead","恶龙"]]]
}"""

_FLAWED_EXAMPLE = """\
反例文本（有漏洞）："骑士爱丽丝住在村庄。她没有去城堡，却突然杀死了城堡里的恶龙，用的是恶龙怕银器的弱点。"

正确抽取（注意：缺口要保留，不要补全）：
{
  "title": "屠龙",
  "characters": [
    {"name": "爱丽丝", "desires": ["屠龙"], "capabilities": ["杀死"], "initial_beliefs": []}
  ],
  "initial_facts": [["alive","爱丽丝"], ["alive","恶龙"], ["at","爱丽丝","village"], ["at","dragon","castle"]],
  "events": [
    {"id":"e1","action":"杀死","actor":"爱丽丝","time":1,
     "preconditions":[["alive","恶龙"],["at","dragon","castle"]],
     "adds":[["dead","恶龙"]],"deletes":[["alive","恶龙"]],
     "observes":[],"observers":[],
     "knowledge":[["fears","dragon","silver"]],
     "key":true,"goal":"屠龙","goal_fact":null,"confidence":1.0}
  ],
  "irreversible":[["dead","恶龙"]],
  "mutex_pairs":[[["alive","恶龙"],["dead","恶龙"]]]
}
注意：文本说"她用了恶龙怕银器的弱点"，但从未说爱丽丝知道这一点，所以 fears(dragon,silver) 应放进 e1 的 knowledge（表示该行动依赖了未获知的信息），而【不要】放进 initial_beliefs；文本也没说她有银器，所以不要补进 initial_facts。"""


def _extract_prompt(text: str) -> list[dict]:
    system = _SCHEMA_DOC
    user = f"{_EXAMPLE}\n\n{_FLAWED_EXAMPLE}\n\n现在请抽取以下文本（只输出 JSON）：\n\n{text}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


# ---------------------------------------------------------------------------
# 抽取入口
# ---------------------------------------------------------------------------

def _extract_json(text: str, model: Optional[str] = None,
                  config: Optional["LLMConfig"] = None) -> dict:
    raw = chat(_extract_prompt(text), json_mode=True, temperature=0.0,
               model=model, max_tokens=24000, config=config)
    # 剥离可能的 markdown 代码围栏
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3]
    return json.loads(raw)


def build_story(payload: dict) -> Story:
    """把 LLM 输出的 JSON 字典构建为 Story 对象（含校验）。"""
    characters = [
        Character(
            name=str(c.get("name", "")),
            desires=[str(d) for d in c.get("desires", [])],
            capabilities=[str(x) for x in c.get("capabilities", [])],
            initial_beliefs=_facts(c.get("initial_beliefs")),
        )
        for c in payload.get("characters", [])
    ]

    events = []
    for e in payload.get("events", []):
        events.append(Event(
            id=str(e.get("id", "")),
            action=str(e.get("action", "")),
            actor=e.get("actor") if e.get("actor") else None,
            time=int(e.get("time", len(events) + 1)),
            preconditions=_facts(e.get("preconditions")),
            adds=_facts(e.get("adds")),
            deletes=_facts(e.get("deletes")),
            observes=_facts(e.get("observes")),
            observers=[str(o) for o in e.get("observers", [])],
            knowledge=_facts(e.get("knowledge")),
            key=bool(e.get("key", False)),
            goal=e.get("goal") if e.get("goal") else None,
            goal_fact=parse_fact(e["goal_fact"]) if e.get("goal_fact") else None,
            confidence=float(e.get("confidence", 1.0)),
        ))

    mutex_axioms = [
        MutexAxiom(f"互斥{m + 1}", _facts(pair))
        for m, pair in enumerate(payload.get("mutex_pairs", []))
    ]

    return Story(
        title=str(payload.get("title", "未命名")),
        characters=characters,
        initial_facts=_facts(payload.get("initial_facts")),
        events=events,
        axioms=mutex_axioms,
        irreversible=_facts(payload.get("irreversible")),
    )


def extract_story(text: str, model: Optional[str] = None,
                  config: Optional["LLMConfig"] = None) -> Story:
    """从一段叙事文本抽取一个 Story。model/config 可覆盖默认配置。"""
    payload = _extract_json(text, model=model, config=config)
    return build_story(payload)


# ---------------------------------------------------------------------------
# 长文本分块（"读一本书"）
# ---------------------------------------------------------------------------

def split_text(text: str, chunk_size: int = 2000) -> list[str]:
    """按段落粗分块，每块不超过 chunk_size 字符。"""
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        if cur and len(cur) + len(p) + 1 > chunk_size:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur}\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks


def merge_stories(stories: list[Story], title: str) -> Story:
    """把多个分块的 Story 合并为一个（拼接事件、去重角色、并集事实与公理）。"""
    chars: dict[str, Character] = {}
    events: list[Event] = []
    initial: set[Fact] = set()
    mutex: list[MutexAxiom] = []
    irreversible: set[Fact] = set()

    for s in stories:
        for c in s.characters:
            if c.name and c.name not in chars:
                chars[c.name] = c
        initial.update(s.initial_facts)
        mutex.extend(s.axioms)
        irreversible.update(s.irreversible)

    t = 0
    for s in stories:
        for e in sorted(s.events, key=lambda x: x.time):
            t += 1
            e.time = t
            e.id = f"e{t}"
            events.append(e)

    return Story(
        title=title,
        characters=list(chars.values()),
        initial_facts=list(initial),
        events=events,
        axioms=mutex,
        irreversible=list(irreversible),
    )


def extract_book(text: str, chunk_size: int = 2000,
                 title: str = "未命名", progress: bool = True) -> Story:
    """把长文本分块抽取并合并为单个 Story（"读一本书"）。"""
    chunks = split_text(text, chunk_size)
    stories: list[Story] = []
    for i, chunk in enumerate(chunks):
        if progress:
            print(f"抽取分块 {i + 1}/{len(chunks)}（{len(chunk)} 字符）...", file=sys.stderr)
        stories.append(extract_story(chunk))
    return merge_stories(stories, title)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _main(argv: list[str]) -> int:
    args = argv[1:]
    if not args:
        print("用法: python -m narrative_framework.llm_extractor <文本文件> [--chunk-size N] [--title 标题]")
        return 2

    path = args[0]
    chunk_size = 2000
    title = "未命名"
    if "--chunk-size" in args:
        chunk_size = int(args[args.index("--chunk-size") + 1])
    if "--title" in args:
        title = args[args.index("--title") + 1]

    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    # 延迟导入避免循环依赖
    from .verdict import verdict, render_probabilistic
    story = extract_book(text, chunk_size=chunk_size, title=title)
    print(verdict(story))
    print()
    print(render_probabilistic(story))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
