"""示例 5：描述逻辑本体（Ontology）检验。

用 TBox（术语公理）+ ABox（个体断言）建模世界观，检测概念分类矛盾与
存在性见证缺失：

TBox：
    - Dragon ⊑ Monster          （龙是怪物）
    - Wizard ⊑ Caster           （巫师是施法者）
    - Human ⊓ Dragon ⊑ ⊥        （人与龙互斥）
    - Wizard ⊑ ∃has.Spell       （每个巫师必须拥有法术）
    - ∃has.Spell ⊑ Caster       （拥有法术者即为施法者）

ABox（故意埋两个问题）：
    - alice 被同时断言为 Human 与 Dragon -> 互斥违反（硬伤）
    - bob 是 Wizard 但没有任何 has 后继 -> 存在性见证缺失（警告）
    - carol 是 Wizard 且 has Spell -> 应被正确推出为 Caster（分类）

预期输出：
    - error   CONCEPT_DISJOINT: alice 同时是 Human 与 Dragon
    - warning MISSING_WITNESS: bob 是 Wizard 却没有 Spell
    - info    CLASSIFICATION: carol 被推出为 Caster
"""
from narrative_framework import Ontology, Story, verdict


def build_story() -> Story:
    onto = Ontology(
        subsumptions=[("Dragon", "Monster"), ("Wizard", "Caster")],
        disjoint=[("Human", "Dragon")],
        obligations=[("Wizard", "has", "Spell")],
        implications=[("has", "Spell", "Caster")],
        types={
            "alice": ["Human", "Dragon"],   # 问题①：人与龙互斥
            "bob": ["Wizard"],              # 问题②：巫师却无法术
            "carol": ["Wizard"],            # 正确：巫师且拥有法术
        },
        roles=[("carol", "has", "spell1")],
    )

    # 注意：spell1 需要被归类为 Spell，这里把 spell 也作为个体类型断言
    onto.types["spell1"] = ["Spell"]

    return Story(
        title="世界观本体一致性",
        characters=[],
        ontology=onto,
    )


if __name__ == "__main__":
    story = build_story()
    print("角色分类结果：")
    for ind, concepts in sorted(story.ontology.classify().items()):
        print(f"  {ind}: {'、'.join(sorted(concepts)) or '（无）'}")
    print()
    print(verdict(story))
