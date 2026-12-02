"""数值/时间约束检验器（SMT Checker）—— 基于 Z3。

在符号事实检验之外，补充两类"真·数值/时间"检验：

1. 时间因果一致性（Temporal Causality）
   若事件 e 的某个前置条件 fact 是由"更晚"的事件提供的，则构成时间悖论
   （因果倒置）。用事件时间序的整数比较即可判定。

2. 数值资源不变式（Numeric Resource Invariants）
   把资源（法力、生命、时间、金钱）视为随时间变化的整数变量，用 Z3 建模：
       - init          r[0] = initial
       - transition    r[i+1] = r[i] + Σ delta（每个事件的资源效果）
       - guard         事件执行前 r[i] >= min_before
   然后逐点检验不变式 min_value <= r[i] <= max_value。
   若 transition+guard 本身不可满足，说明故事声称的资源变化相互矛盾（硬伤）。

输出统一为 Violation，接入 verdict.analyze。
"""
from __future__ import annotations

import z3

from .kb import NarrativeKB
from .model import Report, Story, Violation


def check(story: Story) -> Report:
    report = Report()

    if not story.events:
        return report

    kb = NarrativeKB(story)

    _check_temporal(story, kb, report)
    _check_resources(story, kb, report)

    return report


# ---------------------------------------------------------------------------
# 1. 时间因果一致性
# ---------------------------------------------------------------------------

def _check_temporal(story: Story, kb: NarrativeKB, report: Report) -> None:
    for i, step in enumerate(kb.steps):
        e = step.event
        for p in e.preconditions:
            src = kb.first_source_step(p)
            if src > i:
                # 前提要到更晚的事件才首次成立 -> 因果倒置（时间悖论）
                report.violations.append(
                    Violation("error", "z3", "TEMPORAL_PARADOX",
                              f"事件「{e.action}」依赖的事实 {p} 要到更晚的事件 #{src + 1} 才成立（时间悖论/因果倒置）",
                              event_id=e.id)
                )


# ---------------------------------------------------------------------------
# 2. 数值资源不变式（Z3）
# ---------------------------------------------------------------------------

def _check_resources(story: Story, kb: NarrativeKB, report: Report) -> None:
    if not story.resources:
        return

    n = len(kb.steps)  # 事件数，资源变量有 n+1 个时刻：0..n
    res_names = [r.name for r in story.resources]
    res_by_name = {r.name: r for r in story.resources}

    # 每个事件下标对应的资源效果（按事件 id 对齐）
    effects_at_step: list[dict[str, list]] = [{} for _ in range(n)]
    for eff in story.resource_effects:
        idx = kb.event_index.get(eff.event_id)
        if idx is None:
            continue
        effects_at_step[idx].setdefault(eff.resource, []).append(eff)

    s = z3.Solver()
    r = {name: [z3.Int(f"{name}_{i}") for i in range(n + 1)] for name in res_names}

    # init
    for name in res_names:
        s.add(r[name][0] == res_by_name[name].initial)

    # transition + guard
    for i in range(n):
        for name in res_names:
            delta = sum(eff.delta for eff in effects_at_step[i].get(name, []))
            s.add(r[name][i + 1] == r[name][i] + delta)
        # guards
        for name, effs in effects_at_step[i].items():
            for eff in effs:
                if eff.min_before is not None:
                    s.add(r[name][i] >= eff.min_before)

    # 1) 资源变化本身是否一致（guard 是否可满足）
    if s.check() == z3.unsat:
        # 找出最小的矛盾子集难以精确，这里报告整体矛盾并附上所有 guard 约束
        report.violations.append(
            Violation("error", "z3", "RESOURCE_UNSATISFIABLE",
                      "数值资源约束相互矛盾：故事声称的资源变化无法同时满足其前置条件（guard）")
        )
        for i in range(n):
            for name, effs in effects_at_step[i].items():
                for eff in effs:
                    if eff.min_before is not None:
                        report.violations.append(
                            Violation("info", "z3", "RESOURCE_GUARD",
                                      f"约束：事件执行前 {name} >= {eff.min_before}",
                                      event_id=eff.event_id)
                        )
        return

    # 2) 取模型，逐点检验不变式（每个资源只报首次违反，避免重复噪音）
    model = s.model()
    for name in res_names:
        spec = res_by_name[name]
        min_reported = False
        max_reported = False
        for i in range(n + 1):
            val = model.eval(r[name][i], model_completion=True).as_long()
            loc = f"事件「{kb.steps[i-1].event.id}」之后" if i > 0 else "初始状态"
            eid = kb.steps[i-1].event.id if i > 0 else None
            if spec.min_value is not None and val < spec.min_value and not min_reported:
                report.violations.append(
                    Violation("error", "z3", "INVARIANT_VIOLATION",
                              f"资源 {name} 在{loc}为 {val}，违反不变式 {name} >= {spec.min_value}",
                              event_id=eid)
                )
                min_reported = True
            if spec.max_value is not None and val > spec.max_value and not max_reported:
                report.violations.append(
                    Violation("error", "z3", "INVARIANT_VIOLATION",
                              f"资源 {name} 在{loc}为 {val}，违反不变式 {name} <= {spec.max_value}",
                              event_id=eid)
                )
                max_reported = True
            if min_reported and max_reported:
                break
