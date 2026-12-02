"""描述逻辑本体（Description Logic Ontology）—— 纯 Python ALC 片段推理器。

把世界观的"概念分类"（谁是什么种族/职业、什么能力属于哪类人）建模为 TBox
（术语公理）+ ABox（个体断言），并做两类推理：

    1. 分类（classification）    ：由 TBox 推出每个个体的完整概念集
    2. 一致性检验（consistency）  ：检测 ABox 是否违反不相交性、或缺少存在性见证

支持的公理形式（TBox）：
    - subsumptions   (sub, super)      sub ⊑ super
    - disjoint       (a, b)            a ⊓ b ⊑ ⊥   （互斥，如 Human ⊓ Dragon）
    - obligations    (C, role, D)      C ⊑ ∃role.D （每个 C 必须拥有一个 D 作为 role 后继）
    - implications   (role, D, super)  ∃role.D ⊑ super（拥有 D 者即为 super，如"有法术即施法者"）

ABox：
    - types          individual -> [concept...]
    - roles          (i, role, j)

这是一个**受限但正确**的前向链式推理（tableaux 的简化），足以覆盖叙事中
"角色类型矛盾""能力与身份不匹配"这两类典型问题。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Issue:
    """本体推理发现的一个问题。"""
    kind: str           # 'disjoint' | 'missing_witness'
    individual: str
    message: str


@dataclass
class Ontology:
    subsumptions: list[tuple[str, str]] = field(default_factory=list)
    disjoint: list[tuple[str, str]] = field(default_factory=list)
    obligations: list[tuple[str, str, str]] = field(default_factory=list)
    implications: list[tuple[str, str, str]] = field(default_factory=list)
    types: dict[str, list[str]] = field(default_factory=dict)
    roles: list[tuple[str, str, str]] = field(default_factory=list)

    # -- 内部 ---------------------------------------------------------------

    def _atoms(self) -> set[str]:
        atoms: set[str] = set()
        for sub, sup in self.subsumptions:
            atoms.add(sub)
            atoms.add(sup)
        for a, b in self.disjoint:
            atoms.add(a)
            atoms.add(b)
        for c, _r, d in self.obligations:
            atoms.add(c)
            atoms.add(d)
        for _r, d, s in self.implications:
            atoms.add(d)
            atoms.add(s)
        for ts in self.types.values():
            atoms.update(ts)
        return atoms

    def _subsumption_closure(self) -> dict[str, set[str]]:
        """原子概念的传递闭包：closure[a] = a 及其所有超概念。"""
        atoms = self._atoms()
        closure = {a: {a} for a in atoms}
        # Floyd 式传递闭包
        for sub, sup in self.subsumptions:
            closure.setdefault(sub, {sub}).add(sup)
            closure.setdefault(sup, {sup})
        changed = True
        while changed:
            changed = False
            for a in atoms:
                for b in list(closure.get(a, ())):
                    for c in closure.get(b, ()):
                        if c not in closure[a]:
                            closure[a].add(c)
                            changed = True
        return closure

    # -- 推理 ---------------------------------------------------------------

    def classify(self) -> dict[str, set[str]]:
        """返回每个个体的完整概念集（断言类型 + 子类闭包 + 蕴含闭包）。"""
        closure = self._subsumption_closure()
        label: dict[str, set[str]] = {
            i: set().union(*(closure.get(c, {c}) for c in ts))
            for i, ts in self.types.items()
        }
        # 角色蕴含到不动点：∃role.D ⊑ super
        changed = True
        while changed:
            changed = False
            for i, role, j in self.roles:
                for r, d, super_ in self.implications:
                    if r == role and d in label.get(j, set()):
                        for c in closure.get(super_, {super_}):
                            if c not in label.setdefault(i, set()):
                                label[i].add(c)
                                changed = True
        return label

    def check(self) -> list[Issue]:
        """返回 ABox 一致性问题列表（不相交违反 + 缺失存在性见证）。"""
        label = self.classify()
        issues: list[Issue] = []

        # 1) 不相交违反
        for i, concepts in label.items():
            for a, b in self.disjoint:
                if a in concepts and b in concepts:
                    issues.append(Issue(
                        "disjoint", i,
                        f"个体「{i}」同时被归类为互斥概念 {a} 与 {b}（{a} ⊓ {b} ⊑ ⊥）"
                    ))

        # 2) 存在性见证缺失：C ⊑ ∃role.D
        for c, role, d in self.obligations:
            for i, concepts in label.items():
                if c not in concepts:
                    continue
                has_witness = any(
                    r == role and d in label.get(j, set())
                    for (i2, r, j) in self.roles if i2 == i
                )
                if not has_witness:
                    issues.append(Issue(
                        "missing_witness", i,
                        f"个体「{i}」是 {c}，按公理 {c} ⊑ ∃{role}.{d}，它必须有一个 {d} "
                        f"作为 {role} 后继，但未找到"
                    ))

        return issues
