"""示例 6：真实文本抽取（分词 + 指代消解）与概率化判定。

演示 FRAN 第 2 层（抽取）的两个新能力，以及置信度贯穿：

Part 1 —— 未分词中文 + 指代消解：
    输入是完全没有空格的连续中文，代词"她"指代"爱丽丝"。
    用 jieba 分词（tokenize=True），再回溯代词到最近执行者，抽取成 Story 并检验。
    预期：✅ 完全自洽。

Part 2 —— 置信度贯穿（概率化判定）：
    同一故事，但"杀死恶龙"这一事件是低置信(0.4)抽取的，它触发了一个
    前置条件问题。传统判定会报"硬伤"，而概率化判定会因低置信而判定为"不确定"，
    避免把抽取噪声当成剧情硬伤。

预期输出：
    Part 1 -> ✅ 完全自洽
    Part 2 -> 不一致度 = 0.40，判定为"uncertain"
"""
from narrative_framework import (
    F, MutexAxiom, Event, Story, Character,
    extract_story, verdict, render_probabilistic,
)

# ---------------------------------------------------------------------------
# Part 1：未分词文本 + 指代消解
# ---------------------------------------------------------------------------

RAW_TEXT = [
    "爱丽丝前往城堡",
    "她看到恶龙",
    "她获得圣剑",
    "她杀死恶龙",
]

USER_WORDS = ["爱丽丝", "城堡", "恶龙", "圣剑",
              "前往", "看到", "获得", "杀死"]


def part1():
    story = extract_story(
        title="屠龙（未分词文本 + 指代消解）",
        sentences=RAW_TEXT,
        axioms=[MutexAxiom("生死互斥", [F("alive", "恶龙"), F("dead", "恶龙")])],
        irreversible=[F("dead", "恶龙")],
        user_words=USER_WORDS,
        tokenize=True,
    )
    print("抽取到的事件（注意代词已被消解为“爱丽丝”）：")
    for e in story.events:
        print(f"  {e.id}: {e.actor} {e.action} -> adds={e.adds} deletes={e.deletes}")
    print()
    print(verdict(story))


# ---------------------------------------------------------------------------
# Part 2：置信度贯穿（概率化判定）
# ---------------------------------------------------------------------------

def part2():
    # 手动构建：杀死恶龙的前置条件 has(爱丽丝, 圣剑) 不满足，但该事件低置信
    alice = Character("爱丽丝", desires=["屠龙"], capabilities=["杀死"])
    story = Story(
        title="低置信抽取示例",
        characters=[alice],
        initial_facts=[F("alive", "爱丽丝"), F("alive", "恶龙")],
        events=[
            Event(id="e1", action="杀死", actor="爱丽丝", time=1,
                  preconditions=[F("has", "爱丽丝", "圣剑")],  # 不满足
                  adds=[F("dead", "恶龙")], deletes=[F("alive", "恶龙")],
                  goal="屠龙", confidence=0.4),  # 低置信抽取
        ],
    )
    print("传统判定：")
    print(verdict(story))
    print()
    print("概率化判定（置信度贯穿后）：")
    print(render_probabilistic(story))


if __name__ == "__main__":
    print("=" * 60)
    print("Part 1")
    print("=" * 60)
    part1()
    print()
    print("=" * 60)
    print("Part 2")
    print("=" * 60)
    part2()
