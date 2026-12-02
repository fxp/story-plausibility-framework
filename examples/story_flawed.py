"""示例 2：一个故意埋了多种硬伤的故事。

与示例 1 相同的骑士屠龙故事，但注入五类问题，用于演示框架如何定位：

    1. 硬伤——前置条件不满足：艾丽斯在还没到城堡时就想屠龙（e3 之前）
    2. 硬伤——不可逆事实被推翻：恶龙死而复生（dead 不可逆）
    3. 机械降神——关键事件前提无铺垫：屠龙时凭空多出一把圣剑（无来源）
    4. 动机缺口——无动机且无能力：艾丽斯突然"施法"（她不会，也没欲望）
    5. 信息缺口——过早知悉：艾丽斯"知道"恶龙的弱点，但从未被告知

预期输出：❌ 不自洽，报告逐条定位上述问题。
"""
from narrative_framework import (
    Character, Event, F, MutexAxiom, Story, verdict,
)


def build_story() -> Story:
    alice = Character(
        name="alice",
        desires=["屠龙"],
        capabilities=["取剑", "赶路", "屠龙"],  # 注意：没有"施法"
        initial_beliefs=[F("at", "sword", "forge"), F("at", "dragon", "castle")],
    )

    story = Story(
        title="骑士屠龙记（硬伤版）",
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
        irreversible=[F("dead", "dragon"), F("dead", "alice")],
        events=[
            Event(
                id="e1", action="赶路", actor="alice", time=1,
                preconditions=[F("at", "alice", "village")],
                deletes=[F("at", "alice", "village")],
                adds=[F("at", "alice", "forge")],
                goal="屠龙",
            ),
            # 硬伤①：还没到城堡就屠龙（前置条件 at(alice, castle) 不成立）
            Event(
                id="e2", action="屠龙", actor="alice", time=2, key=True,
                preconditions=[
                    F("at", "alice", "castle"),      # 不成立：alice 仍在 forge
                    F("has", "alice", "sword"),      # 不成立：还没取剑
                ],
                adds=[F("dead", "dragon")],
                deletes=[F("alive", "dragon")],
                goal="屠龙",
            ),
            # 硬伤②：恶龙死而复生（不可逆事实 dead(dragon) 被推翻）
            Event(
                id="e3", action="复活", actor=None, time=3,
                preconditions=[],
                adds=[F("alive", "dragon")],
                deletes=[F("dead", "dragon")],
            ),
            # 机械降神③：屠龙依赖一把凭空出现的圣剑（无任何来源）
            Event(
                id="e4", action="取剑", actor="alice", time=4,
                preconditions=[F("at", "alice", "forge"), F("at", "sword", "forge")],
                adds=[F("has", "alice", "sword")],
                deletes=[F("at", "sword", "forge")],
                goal="屠龙",
            ),
            Event(
                id="e5", action="屠龙", actor="alice", time=5, key=True,
                preconditions=[
                    F("at", "alice", "castle"),           # 未铺垫：alice 从未赶路到城堡
                    F("has", "alice", "holy_sword"),      # 无来源：圣剑凭空出现
                ],
                adds=[F("dead", "dragon")],
                deletes=[F("alive", "dragon")],
                goal="屠龙",
            ),
            # 动机缺口④：施法既不在能力表，也无对应欲望
            Event(
                id="e6", action="施法", actor="alice", time=6,
                preconditions=[],
                adds=[F("cast", "spell")],
                goal=None,
            ),
            # 信息缺口⑤：依赖了"恶龙怕银器"这一从未获知的信息
            Event(
                id="e7", action="屠龙", actor="alice", time=7,
                preconditions=[],
                adds=[F("dead", "dragon")],
                deletes=[F("alive", "dragon")],
                knowledge=[F("weakness", "dragon", "silver")],  # 从未获知
                goal="屠龙",
            ),
        ],
    )
    return story


if __name__ == "__main__":
    print(verdict(build_story()))
