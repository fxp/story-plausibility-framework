# narrative_framework —— 形式化叙事合理性分析框架（FRAN）

把"剧情是否合理"转化为**可判定的检验问题**：将故事形式化为一组事实、事件、角色与
公理，再用四个并行检验器分别检查**逻辑自洽、因果充分、动机可信、信息可达**，最终
输出一份可定位到具体事件的结构化报告。

## 快速开始

```bash
PYTHONPATH=. python3 examples/story_sound.py   # 自洽的故事 -> ✅
PYTHONPATH=. python3 examples/story_flawed.py  # 埋了硬伤的故事 -> ❌
```

作为库使用：

```python
from narrative_framework import *

alice = Character("alice", desires=["屠龙"], capabilities=["取剑", "屠龙"])
story = Story(
    title="示例",
    characters=[alice],
    initial_facts=[F("alive", "dragon")],
    axioms=[MutexAxiom("生死互斥", [F("alive", "dragon"), F("dead", "dragon")])],
    irreversible=[F("dead", "dragon")],
    events=[
        Event(id="e1", action="屠龙", actor="alice", time=1,
              preconditions=[F("has", "alice", "sword")],
              adds=[F("dead", "dragon")], deletes=[F("alive", "dragon")],
              goal="屠龙"),
    ],
)
report = analyze(story)     # 结构化报告
print(verdict(story))       # 可读结论
```

## 架构（与理论的分层对应）

```
第 5 层 判定层      verdict.py        —— 汇总 + 分级结论
第 4 层 推理检验层  consistency.py     —— ① 逻辑自洽（公理/前置条件/不可逆）
                   causality.py       —— ② 因果充分（铺垫来源 / 机械降神）
                   motivation.py      —— ③ 动机可信（BDI + 规划可达性）
                   epistemic.py       —— ④ 信息可达（认知前提）
                   z3check.py         —— ⑤ 数值/时间约束（Z3 SMT）
                   ontology_check.py  —— ⑥ 概念分类一致性（描述逻辑）
第 3 层 统一知识库  model.py + kb.py  —— 共享中间表示（Fact/Event/Story/NarrativeKB）
第 2 层 抽取层      extractor.py      —— 规则式事件抽取（文本 -> Event）
                   llm_extractor.py  —— LLM 抽取（自由文本 -> Story，Ollama Cloud）
第 1 层 文本层      （原始小说文本）
```

## 四个检验器判定的问题

| 检验器 | 错误码 | 判定的问题 | 严重级别 |
|--------|--------|-----------|---------|
| consistency | `AXIOM_VIOLATION` | 世界观公理被违反 | 硬伤 |
| consistency | `IRREVERSIBLE_VIOLATION` | 不可逆事实被推翻（死而复生） | 硬伤 |
| consistency | `PRECONDITION_UNMET` | 动作的前置条件不成立 | 硬伤 |
| causality | `DEUS_EX_MACHINA` | 关键转折的前提无铺垫来源 | 警告 |
| motivation | `NO_CAPABILITY` | 角色不具备该能力 | 警告 |
| motivation | `NO_GOAL` / `GOAL_MISMATCH` | 行动缺少/错配动机 | 警告 |
| motivation | `GOAL_UNREACHABLE` | 目标经角色能力不可达（开挂） | 警告 |
| epistemic | `PREMATURE_KNOWLEDGE` | 依赖了尚未获知的信息 | 警告 |
| z3 | `INVARIANT_VIOLATION` | 数值资源违反不变式（如法力为负） | 硬伤 |
| z3 | `RESOURCE_UNSATISFIABLE` | 资源变化无法满足其前置条件 | 硬伤 |
| z3 | `TEMPORAL_PARADOX` | 依赖的事实要到更晚才成立（因果倒置） | 硬伤 |
| ontology | `CONCEPT_DISJOINT` | 个体被归类为互斥概念（如人与龙） | 硬伤 |
| ontology | `MISSING_WITNESS` | 存在性见证缺失（如巫师无法术） | 警告 |

最终结论：有硬伤 → 不自洽；无硬伤但有警告 → 自洽但不够合理；两者皆无 → 完全自洽且合理。

## 核心设计要点

1. **统一中间表示**：所有检验器读写同一份 `NarrativeKB`，而非互相调用。
2. **冲突显式声明**：否定用 `MutexAxiom` 表达，避免引入隐式否定语义。
3. **错误信念分离**：`Story` 里的客观事实与角色的 `knowledge` 分开维护，
   角色只能依据自己已知的信息行动（`knowledge` 字段）。
4. **不可逆性**：`Story.irreversible` 建模"已发生不可改变"。
5. **置信度贯穿**：`Event.confidence` 传播到其引发的问题，`probabilistic_verdict`
   用可能度语义（而非硬阈值）判定自洽性，避免把抽取噪声误报为硬伤。
6. **指代消解 + 中文分词**：抽取层支持代词回溯与 jieba 分词（`tokenize=True`）。

## 局限与待扩展

- 目前事实为**无类型一阶原子式**，未做类型/存在量词推理；可接描述逻辑本体（OWL）。
- 世界观公理需**手工书写**；从文本自动归纳规则是开放问题（对应"开放世界假设"）。
- 未处理**隐喻 / 反讽 / 不可靠叙述者**，这些应标记为"超出形式化范围"。
- 未实现数值约束（如魔力值、时间戳大小比较）；可在 `FunctionAxiom` 中补充。
- 规划器为**有限 BFS 可达性**，非完整 STRIPS 规划。

## 文件结构

```
narrative_framework/
  model.py        数据模型、公理类型、数值资源、本体字段
  kb.py           时间线 / 认知状态构建器
  consistency.py  ① 一致性检验器
  causality.py    ② 因果充分性检验器
  motivation.py   ③ 动机合理性检验器（含 BDI + 规划器）
  epistemic.py    ④ 认知合理性检验器
  z3check.py      ⑤ 数值/时间约束检验器（Z3 SMT）
  ontology.py     描述逻辑推理器（纯 Python ALC 片段）
  ontology_check.py ⑥ 本体一致性检验器
  extractor.py    NLP 事件抽取层（规则式）
  llm_extractor.py LLM 抽取后端（Ollama Cloud，自由文本 -> Story）
  verdict.py      判定层（汇总）
examples/
  story_sound.py      自洽故事示例
  story_flawed.py     硬伤故事示例
  z3_demo.py          数值/时间约束示例
  extractor_demo.py   文本抽取示例
  ontology_demo.py    描述逻辑本体示例
  nlp_demo.py         分词/指代消解 + 概率化判定示例
  three_body.py       三体已知争议点形式化检验示例
  llm_extract_demo.py LLM 抽取后端示例（需配置 Ollama API key）
```

## 依赖

- 核心框架：纯 Python 标准库，无第三方依赖。
- `z3check.py`（数值/时间约束）：需 `pip install z3-solver`。
- 抽取层中文分词（`tokenize=True`）：需 `pip install jieba`。
- `llm_extractor.py`（LLM 抽取）：需 Ollama Cloud API key，配置见 `.env.example`。
- 描述逻辑与规则抽取层（不含分词）：纯 Python，无第三方依赖。

## LLM 抽取后端（让框架读真实小说）

`llm_extractor.py` 调用 Ollama Cloud 把自由文本抽取为 Story：

```python
from narrative_framework import llm_extractor, verdict
story = llm_extractor.extract_story("爱丽丝前往城堡，杀死了恶龙。")
print(verdict(story))
```

- 配置：复制 `.env.example` 为 `.env`，填入 `OLLAMA_API_KEY`（`.env` 已被 gitignore）。
- 分析整本书：`python -m narrative_framework.llm_extractor 书.txt --chunk-size 2000`
  （自动分块抽取后合并，再跑全部检验器）。
- 抽取原则：忠于原文、不补全信息，把"漏洞"留给下游检验器发现。
