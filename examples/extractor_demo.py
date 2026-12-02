"""示例 4：NLP 事件抽取层（文本 -> 结构化 Story -> 检验）。

把一段（分词后的）中文叙事文本直接抽取为 Story 并检验，演示 FRAN 第 2 层
到第 5 层的完整链路。

句子采用"实体 动作 宾语"的空格分词形式，便于受控抽取（见 extractor.py 说明）。

抽取器识别的动作：前往/到达、杀死、获得、施法、看到/得知。

预期输出：✅ 完全自洽且合理（这段文本描述的剧情没有硬伤）。
"""
from narrative_framework import F, MutexAxiom, extract_story, verdict

TEXT = [
    "爱丽丝 前往 村庄",
    "爱丽丝 前往 城堡",
    "爱丽丝 看到 恶龙",
    "爱丽丝 获得 圣剑",
    "爱丽丝 杀死 恶龙",
]


if __name__ == "__main__":
    story = extract_story(
        title="屠龙（由文本抽取）",
        sentences=TEXT,
        axioms=[
            MutexAxiom("生死互斥", [F("alive", "恶龙"), F("dead", "恶龙")]),
        ],
        irreversible=[F("dead", "恶龙")],
    )

    print("抽取到的事件：")
    for e in story.events:
        print(f"  {e.id}: {e.actor} {e.action} -> adds={e.adds} deletes={e.deletes}")
    print()
    print(verdict(story))
