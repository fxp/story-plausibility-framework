"""示例 1：一个自洽、合理的故事。

故事梗概：
    骑士艾丽斯得知恶龙占据了城堡，她需要一把剑才能屠龙。
    她先去铁匠铺取剑（她此前已被告知剑在那里），再前往城堡屠龙。
    每一步都有铺垫、有动机、信息可达。

预期输出：✅ 完全自洽且合理（无硬伤、无警告）。
"""
from narrative_framework import (
    Character, Event, F, FunctionAxiom, MutexAxiom, Story, verdict,
)


def build_story() -> Story:
    alice = Character(
        name="alice",
        desires=["屠龙", "拯救村庄"],
        capabilities=["取剑", "赶路", "屠龙"],
        initial_beliefs=[F("at", "sword", "forge"), F("at", "dragon", "castle")],
    )

    story = Story(
        title="骑士屠龙记（自洽版）",
        characters=[alice],
        initial_facts=[
            F("alive", "alice"),
            F("alive", "dragon"),
            F("at", "alice", "village"),
            F("at", "sword", "forge"),
            F("at", "dragon", "castle"),
        ],
        axioms=[
            MutexAxiom("生死互斥", [F("alive", "alice"), F("dead", "alice")]),
            MutexAxiom("生死互斥", [F("alive", "dragon"), F("dead", "dragon")]),
        ],
        events=[
            Event(
                id="e1", action="赶路", actor="alice", time=1,
                preconditions=[F("at", "alice", "village")],
                deletes=[F("at", "alice", "village")],
                adds=[F("at", "alice", "forge")],
                goal="屠龙",
            ),
            Event(
                id="e2", action="取剑", actor="alice", time=2,
                preconditions=[F("at", "alice", "forge"), F("at", "sword", "forge")],
                adds=[F("has", "alice", "sword")],
                deletes=[F("at", "sword", "forge")],
                goal="屠龙",
            ),
            Event(
                id="e3", action="赶路", actor="alice", time=3,
                preconditions=[F("at", "alice", "forge")],
                deletes=[F("at", "alice", "forge")],
                adds=[F("at", "alice", "castle")],
                goal="屠龙",
            ),
            Event(
                id="e4", action="屠龙", actor="alice", time=4, key=True,
                preconditions=[
                    F("at", "alice", "castle"),
                    F("has", "alice", "sword"),
                    F("at", "dragon", "castle"),
                ],
                adds=[F("dead", "dragon")],
                deletes=[F("alive", "dragon")],
                goal="屠龙",
            ),
        ],
    )
    return story


if __name__ == "__main__":
    print(verdict(build_story()))
