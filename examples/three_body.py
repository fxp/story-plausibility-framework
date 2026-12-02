"""三体已知争议点的形式化检验。

不分析全书（框架当前无自动抽取后端），而是挑三个读者常讨论的"合理性争议"，
把每个争议编码为 Fact/Event/公理，用框架检验其逻辑自洽性。

每个争议点都给出"自洽版"与"bug 版"两个编码，对比展示：
    - 自洽版：原著实际的处理（有铺垫/动机匹配）→ 框架判定通过
    - bug 版  ：读者假设的"漏洞"（删掉铺垫/动机错配）→ 框架能抓到什么

三个争议点：
    ① 三体人思维透明，如何理解"欺骗"？（面壁计划）   —— 认知逻辑
    ② 古筝行动是否机械降神？                         —— 因果充分性
    ③ 程心的"圣母"决策是否动机自洽？                 —— 动机

重要边界说明（见文末）：框架检验的是"设定内部逻辑自洽 / 因果充分 / 动机一致 /
信息可达"，它**不判断**科学设定本身是否符合现实物理，也**不判断**价值取向
（如"和平主义在宇宙尺度下是否愚蠢"）——后者是价值/哲学问题，超出形式化范围。
"""
from narrative_framework import (
    Character, Event, F, MutexAxiom, Story, analyze,
)


def brief(story: Story) -> str:
    """只打印结论与关键问题（忽略 info 噪音）。"""
    r = analyze(story)
    issues = [v for v in r.violations if v.severity in ("error", "warning")]
    if not issues:
        return "✅ 自洽合理：未发现硬伤或警告"
    return "发现问题：" + " | ".join(f"{v.code}（{v.message}）" for v in issues)


# ---------------------------------------------------------------------------
# 争议点 ①：三体人思维透明，如何理解"欺骗"
# ---------------------------------------------------------------------------

def dispute_1():
    print("① 三体人思维透明，如何理解'欺骗'（面壁计划）")
    print("  读者质疑：思维透明的三体人从未有过'隐瞒'，却要识破人类的面壁计划，")
    print("            '欺骗'概念从何而来？")

    # 自洽版：伊文斯（降临派）第一次让三体人接触到"欺骗"概念（原著处理）
    san_zi = Character("三体", desires=["生存"], capabilities=["应对面壁"],
                       initial_beliefs=[F("思维", "三体", "透明")])
    yi_wen_si = Character("伊文斯", desires=[], capabilities=["接触"])
    self_consistent = Story(
        title="① 自洽版（有伊文斯铺垫）",
        characters=[san_zi, yi_wen_si],
        initial_facts=[F("思维", "三体", "透明")],
        events=[
            Event(id="e1", action="接触", actor="伊文斯", time=1,
                  observes=[F("概念", "欺骗")], observers=["三体"], goal="生存"),
            Event(id="e2", action="应对面壁", actor="三体", time=2, key=True,
                  knowledge=[F("概念", "欺骗")], goal="生存"),
        ],
    )

    # bug 版：删掉伊文斯铺垫，三体人凭空"理解欺骗"
    san_zi2 = Character("三体", desires=["生存"], capabilities=["应对面壁"],
                        initial_beliefs=[F("思维", "三体", "透明")])
    bug = Story(
        title="① bug 版（无伊文斯铺垫）",
        characters=[san_zi2],
        initial_facts=[F("思维", "三体", "透明")],
        events=[
            Event(id="e2", action="应对面壁", actor="三体", time=1, key=True,
                  knowledge=[F("概念", "欺骗")], goal="生存"),
        ],
    )

    print("  [自洽版]", brief(self_consistent))
    print("  [bug 版]", brief(bug))
    print("  结论：原著通过伊文斯接触给了'欺骗'概念认知铺垫，是自洽的；")
    print("        若删掉铺垫，框架会标出 PREMATURE_KNOWLEDGE（依赖未获知信息）。\n")


# ---------------------------------------------------------------------------
# 争议点 ②：古筝行动是否机械降神
# ---------------------------------------------------------------------------

def dispute_2():
    print("② 古筝行动（纳米飞刃切割审判日号）是否机械降神")
    print("  读者质疑：能切割巨轮的'飞刃'是不是凭空出现的神器？")

    # 自洽版：汪淼的纳米材料研究提供了"飞刃"（贯穿第一部的铺垫）
    wang_miao = Character("汪淼", desires=["对抗三体"], capabilities=["研究纳米"])
    self_consistent = Story(
        title="② 自洽版（有纳米研究铺垫）",
        characters=[wang_miao],
        initial_facts=[F("经过", "审判日号", "运河"), F("在船上", "伊文斯")],
        events=[
            Event(id="e1", action="研究纳米", actor="汪淼", time=1,
                  adds=[F("存在", "纳米飞刃")], goal="对抗三体"),
            Event(id="e2", action="飞刃切割", actor=None, time=2, key=True,
                  preconditions=[F("存在", "纳米飞刃"),
                                 F("经过", "审判日号", "运河"),
                                 F("在船上", "伊文斯")],
                  adds=[F("死亡", "伊文斯")], deletes=[F("在船上", "伊文斯")]),
        ],
    )

    # bug 版：删掉纳米研究，"飞刃"凭空出现
    bug = Story(
        title="② bug 版（无纳米研究铺垫）",
        characters=[Character("汪淼", desires=["对抗三体"], capabilities=["研究纳米"])],
        initial_facts=[F("经过", "审判日号", "运河"), F("在船上", "伊文斯")],
        events=[
            Event(id="e2", action="飞刃切割", actor=None, time=1, key=True,
                  preconditions=[F("存在", "纳米飞刃"),
                                 F("经过", "审判日号", "运河"),
                                 F("在船上", "伊文斯")],
                  adds=[F("死亡", "伊文斯")], deletes=[F("在船上", "伊文斯")]),
        ],
    )

    print("  [自洽版]", brief(self_consistent))
    print("  [bug 版]", brief(bug))
    print("  结论：飞刃有汪淼的纳米研究做因果铺垫，古筝行动不是机械降神；")
    print("        若删掉铺垫，框架会标出 DEUS_EX_MACHINA（关键事件前提无来源）。\n")


# ---------------------------------------------------------------------------
# 争议点 ③：程心的"圣母"决策是否动机自洽
# ---------------------------------------------------------------------------

def dispute_3():
    print("③ 程心不按按钮（威慑失败）是否动机自洽")
    print("  读者质疑：口口声声要保护人类，却做出导致人类被奴役的选择。")

    # 自洽版：程心的真实欲望是"和平/不杀戮"，不按按钮服务于该欲望
    cheng_xin = Character("程心", desires=["和平", "拒绝杀戮"],
                          capabilities=["按下按钮", "不按按钮"])
    self_consistent = Story(
        title="③ 自洽版（欲望=和平）",
        characters=[cheng_xin],
        events=[
            Event(id="e1", action="不按按钮", actor="程心", time=1, key=True,
                  goal="和平", adds=[F("威慑", "失败")]),
        ],
    )

    # bug 版：程心宣称欲望是"保护人类存续"，行动却服务于"和平"
    cheng_xin2 = Character("程心", desires=["保护人类存续"],
                           capabilities=["按下按钮", "不按按钮"])
    bug = Story(
        title="③ bug 版（宣称欲望=保护人类）",
        characters=[cheng_xin2],
        events=[
            Event(id="e1", action="不按按钮", actor="程心", time=1, key=True,
                  goal="和平", adds=[F("威慑", "失败")]),
        ],
    )

    print("  [自洽版]", brief(self_consistent))
    print("  [bug 版]", brief(bug))
    print("  结论：若程心的真实动机是'和平/不杀戮'，则不按按钮是动机自洽的；")
    print("        若她宣称'保护人类'却选择和平，框架会标出 GOAL_MISMATCH（动机与目标错配）。")
    print("        ——注意：框架能检验'动机是否自洽'，但无法判断'和平主义在黑暗森林")
    print("          下是否正确'，后者是价值判断，超出形式化范围。\n")


if __name__ == "__main__":
    print("=" * 60)
    print("三体已知争议点的形式化检验")
    print("=" * 60 + "\n")
    dispute_1()
    dispute_2()
    dispute_3()
