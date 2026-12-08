"""narrative_framework：形式化叙事合理性分析框架（FRAN）。

一个把"剧情是否合理"转化为可判定检验的分层框架：

    第 1 层 文本层        —— （此处略）原始小说文本，经 NLP 抽取进入下层
    第 2 层 抽取层        —— （此处略）事件/时间/因果/角色抽取
    第 3 层 统一知识库    —— model.Story + kb.NarrativeKB（中间表示）
    第 4 层 推理检验层    —— consistency / causality / motivation / epistemic
    第 5 层 判定层        —— verdict.analyze / verdict.verdict

用法：
    from narrative_framework import analyze, verdict
    report = analyze(story)      # 得到结构化报告
    print(verdict(story))        # 得到可读结论
"""
from .model import (
    ActionTemplate,
    Axiom,
    Character,
    Event,
    F,
    Fact,
    FunctionAxiom,
    ImplicationAxiom,
    MutexAxiom,
    Report,
    Resource,
    ResourceEffect,
    Story,
    Violation,
)
from .kb import NarrativeKB
from .ontology import Ontology, Issue
from .extractor import Extractor, extract_story
from .llm_extractor import (
    LLMConfig,
    build_story, chat, extract_book, extract_story as llm_extract_story,
    get_config, merge_stories, split_text,
)
from .report import build_report, run_analysis, test_llm
from .verdict import analyze, verdict, probabilistic_verdict, render_probabilistic

__all__ = [
    "ActionTemplate", "Axiom", "Character", "Event", "F", "Fact",
    "FunctionAxiom", "ImplicationAxiom", "MutexAxiom", "Report",
    "Resource", "ResourceEffect", "Story", "Violation", "NarrativeKB",
    "Ontology", "Issue", "Extractor", "extract_story",
    "LLMConfig", "build_story", "chat", "extract_book", "llm_extract_story",
    "get_config", "merge_stories", "split_text",
    "build_report", "run_analysis", "test_llm",
    "analyze", "verdict", "probabilistic_verdict", "render_probabilistic",
]
