"""本体一致性检验器（Ontology Checker）—— 用描述逻辑替换部分符号公理检验。

将 Story.ontology（一个 Ontology 对象）交给描述逻辑推理器做两类检验：
    - disjoint        概念互斥违反（如角色同时被归为人与龙）
    - missing_witness 存在性见证缺失（如巫师却没有任何法术）

并把推理得到的"分类"结果作为 info 提示附上（角色被归为哪些概念）。

输出统一为 Violation，接入 verdict.analyze。若 story.ontology 为空则直接返回空报告。
"""
from __future__ import annotations

from .model import Report, Story, Violation
from .ontology import Ontology


def check(story: Story) -> Report:
    report = Report()
    onto = story.ontology
    if not isinstance(onto, Ontology):
        return report

    # 分类结果（info）
    classification = onto.classify()
    for ind, concepts in sorted(classification.items()):
        report.violations.append(
            Violation("info", "ontology", "CLASSIFICATION",
                      f"角色「{ind}」被归类为：{'、'.join(sorted(concepts)) or '（无）'}")
        )

    # 一致性问题
    for issue in onto.check():
        if issue.kind == "disjoint":
            report.violations.append(
                Violation("error", "ontology", "CONCEPT_DISJOINT",
                          issue.message)
            )
        elif issue.kind == "missing_witness":
            report.violations.append(
                Violation("warning", "ontology", "MISSING_WITNESS",
                          issue.message)
            )

    return report
