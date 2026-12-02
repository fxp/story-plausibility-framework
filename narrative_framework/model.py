"""数据模型：形式化叙事分析框架的核心类型。

本模块定义了一个故事的"形式化表示"所需的所有基础类型：
    - Fact        命题/事实（一阶原子式：predicate + args）
    - Event       事件（动作 + 前置条件 + 后果）
    - Character   角色（欲望 / 能力 / 初始信念）
    - Axiom       世界观公理（约束规则）
    - ActionTemplate  动作模板（供规划器使用）
    - Story       完整故事容器
    - Violation   检验出的"不合理"点
    - Report      汇总报告

设计原则（对应 FRAN 框架的第 2/3 层）：
    - 一切方法共享同一套中间表示（Fact / Event / Story）。
    - 冲突用公理(Mutex / Implication)显式声明，而非隐式否定。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional, Sequence, TYPE_CHECKING

if TYPE_CHECKING:
    from .ontology import Ontology

# ---------------------------------------------------------------------------
# 事实 / 命题
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Fact:
    """一个原子命题，例如 alive(alice)、at(alice, castle)、has(alice, sword)。

    以 `predicate(args...)` 的元组形式表达，可哈希、可放入集合。
    """
    predicate: str
    args: tuple = ()

    def __str__(self) -> str:
        if not self.args:
            return self.predicate
        return f"{self.predicate}({', '.join(map(str, self.args))})"

    def __repr__(self) -> str:
        return self.__str__()


def F(predicate: str, *args) -> Fact:
    """便捷构造器：F("alive", "alice") -> Fact(alive, (alice,))"""
    return Fact(predicate, tuple(args))


# ---------------------------------------------------------------------------
# 事件
# ---------------------------------------------------------------------------


@dataclass
class Event:
    """剧情中的一个事件/行动。

    字段说明：
        action       动作名（须属于角色的 capability 才能执行）
        actor        执行者（角色名，可为 None 表示"无人/天灾"）
        time         时间序号（用于排序，构建时间线）
        preconditions 执行前必须为真的事实（否则 = 不可能的动作 / 硬伤）
        adds         执行后新增的事实
        deletes      执行后移除的事实
        observes     执行者（及 observers）新学到的事实（认知更新）
        observers    旁观的其它角色名（他们也学到 observes）
        knowledge    执行者"必须已经知道"的事实（认知前提）
        key          是否关键转折点（关键事件需要充分铺垫）
        goal         该行动服务的欲望描述（动机标签）
        goal_fact    若可表达为事实，供规划器做可达性检验
        confidence   NLP 抽取置信度（0~1，供概率化扩展）
    """
    id: str
    action: str
    actor: Optional[str]
    time: int
    preconditions: list[Fact] = field(default_factory=list)
    adds: list[Fact] = field(default_factory=list)
    deletes: list[Fact] = field(default_factory=list)
    observes: list[Fact] = field(default_factory=list)
    observers: list[str] = field(default_factory=list)
    knowledge: list[Fact] = field(default_factory=list)
    key: bool = False
    goal: Optional[str] = None
    goal_fact: Optional[Fact] = None
    confidence: float = 1.0


# ---------------------------------------------------------------------------
# 角色
# ---------------------------------------------------------------------------


@dataclass
class Character:
    """角色：欲望(desires)、能力(capabilities)、初始信念(initial_beliefs)。"""
    name: str
    desires: list[str] = field(default_factory=list)
    capabilities: list[str] = field(default_factory=list)
    initial_beliefs: list[Fact] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 世界观公理（约束规则）
# ---------------------------------------------------------------------------


@dataclass
class Axiom:
    """世界观规则的基类。子类实现 violations(state) 返回冲突描述列表。"""
    name: str

    def violations(self, state: frozenset) -> list[str]:
        raise NotImplementedError


@dataclass
class MutexAxiom(Axiom):
    """互斥公理：给定若干事实不能同时为真（如 alive(x) 与 dead(x)）。"""
    facts: Sequence[Fact] = ()

    def violations(self, state: frozenset) -> list[str]:
        present = [f for f in self.facts if f in state]
        if len(present) >= 2:
            return [f"互斥冲突 [{self.name}]: " + " 与 ".join(map(str, present)) + " 同时成立"]
        return []


@dataclass
class ImplicationAxiom(Axiom):
    """蕴含公理：premise 为真则 conclusion 必须为真。"""
    premise: Fact = F("true")
    conclusion: Fact = F("true")

    def violations(self, state: frozenset) -> list[str]:
        if self.premise in state and self.conclusion not in state:
            return [f"蕴含违反 [{self.name}]: {self.premise} 成立但 {self.conclusion} 不成立"]
        return []


@dataclass
class FunctionAxiom(Axiom):
    """自定义公理：传入函数 state -> 冲突描述列表。

    用于处理数值约束、复杂规则等内置公理无法表达的情况。
    """
    fn: Callable[[frozenset], Iterable[str]] = lambda s: ()

    def violations(self, state: frozenset) -> list[str]:
        return list(self.fn(state))


# ---------------------------------------------------------------------------
# 数值资源（供 SMT / Z3 数值约束检验使用）
# ---------------------------------------------------------------------------


@dataclass
class Resource:
    """一个数值资源（如法力值、生命值、时间、金钱）。

    min_value / max_value 为不变式（invariant）：该资源在任何时刻都必须满足
    `min_value <= value <= max_value`。若为空则表示无此约束。
    """
    name: str
    initial: int
    min_value: Optional[int] = None
    max_value: Optional[int] = None


@dataclass
class ResourceEffect:
    """某事件对某数值资源的修改。

    delta       变化量（可为负，如施法消耗法力）。
    min_before  该事件执行前资源必须 >= min_before（数值前置条件/guard）。
    """
    event_id: str
    resource: str
    delta: int
    min_before: Optional[int] = None


# ---------------------------------------------------------------------------
# 动作模板（供动机规划器做可达性检验）
# ---------------------------------------------------------------------------


@dataclass
class ActionTemplate:
    """一条可执行的通用动作规则（类似 STRIPS 算子）。

    与具体 Event 不同，Template 是"类型级"的能力：某个 capability 允许
    在满足 preconditions 时产生 adds / deletes。
    """
    name: str
    capability: str
    preconditions: list[Fact] = field(default_factory=list)
    adds: list[Fact] = field(default_factory=list)
    deletes: list[Fact] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 故事容器
# ---------------------------------------------------------------------------


@dataclass
class Story:
    """一个故事的完整形式化表示（第 3 层：统一知识库）。"""
    title: str
    characters: list[Character] = field(default_factory=list)
    initial_facts: list[Fact] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    axioms: list[Axiom] = field(default_factory=list)
    templates: list[ActionTemplate] = field(default_factory=list)
    # 不可逆事实：一旦成立即不得再被推翻（如 dead(x)、destroyed(y)）。
    # 用于检验"死而复生""毁而复原"这类经典硬伤。
    irreversible: list[Fact] = field(default_factory=list)
    # 数值资源与数值效果（供 SMT/Z3 数值约束检验）。
    resources: list[Resource] = field(default_factory=list)
    resource_effects: list[ResourceEffect] = field(default_factory=list)
    # 世界观本体（描述逻辑 TBox+ABox，供 ontology_check 做概念分类与一致性检验）。
    # 类型为 ontology.Ontology，为避免循环导入以 Optional 对象持有。
    ontology: Optional["Ontology"] = None

    def character(self, name: str) -> Optional[Character]:
        for c in self.characters:
            if c.name == name:
                return c
        return None


# ---------------------------------------------------------------------------
# 检验结果
# ---------------------------------------------------------------------------

# 严重级别：error = 硬伤（自洽性破坏），warning = 铺垫不足/动机缺口/信息缺口，
#           info = 提示性信息
SEVERITY = ("error", "warning", "info")


@dataclass
class Violation:
    severity: str
    checker: str          # 来源检验器：consistency/causality/motivation/epistemic
    code: str             # 机器可读的错误码
    message: str          # 人类可读描述
    event_id: Optional[str] = None
    detail: Optional[str] = None
    confidence: float = 1.0  # 该违反的置信度（由相关事件的抽取置信度传播而来）

    def __str__(self) -> str:
        tag = {"error": "硬伤", "warning": "警告", "info": "提示"}[self.severity]
        loc = f"[事件 {self.event_id}] " if self.event_id else ""
        conf = f" (置信 {self.confidence:.2f})" if self.confidence < 0.999 else ""
        return f"{tag} {loc}{self.code}: {self.message}{conf}"


@dataclass
class Report:
    violations: list[Violation] = field(default_factory=list)

    @property
    def errors(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "error"]

    @property
    def warnings(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "warning"]

    @property
    def infos(self) -> list[Violation]:
        return [v for v in self.violations if v.severity == "info"]

    @property
    def is_consistent(self) -> bool:
        return not self.errors

    @property
    def is_plausible(self) -> bool:
        return not self.errors and not self.warnings

    def render(self) -> str:
        lines = []
        if not self.violations:
            lines.append("✅ 未发现任何不合理之处：故事逻辑自洽、因果充分、动机可信、信息合理。")
            return "\n".join(lines)

        lines.append(f"共发现 {len(self.errors)} 处硬伤、{len(self.warnings)} 处警告、{len(self.infos)} 处提示。\n")
        for v in self.violations:
            lines.append(f"  - {v}")
        return "\n".join(lines)
