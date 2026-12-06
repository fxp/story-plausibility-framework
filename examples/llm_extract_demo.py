"""示例 7：LLM 抽取后端（文本 -> Story -> 检验）。

演示用大模型（Ollama Cloud）把自然语言文本抽取为结构化 Story，再交给框架检验。

这是让框架"真正读小说"的关键一步：不同于规则抽取器（只有 5 个动词），LLM 抽取
能处理自由文本，并忠于原文地保留"漏洞"（不补全信息），从而让下游检验器抓到问题。

使用前需配置 API key：
    export OLLAMA_API_KEY=你的key    # 或写入项目根目录 .env（已 gitignore）

运行：
    PYTHONPATH=. python3 examples/llm_extract_demo.py
"""
from narrative_framework import llm_extractor, verdict

COHERENT = (
    "骑士爱丽丝住在村庄。她得知恶龙占据了城堡。"
    "爱丽丝前往城堡，用圣剑杀死了恶龙。"
)

FLAWED = (
    "骑士爱丽丝住在村庄。爱丽丝没有去城堡，却突然杀死了城堡里的恶龙。"
    "她用了恶龙怕银器的弱点。"
)


def run(title, text):
    print("=" * 60)
    print(f"文本：{text}")
    story = llm_extractor.extract_story(text)
    print(f"抽取：{len(story.characters)} 角色，{len(story.events)} 事件")
    for e in story.events:
        print(f"  {e.id}: {e.actor} {e.action} pre={e.preconditions} adds={e.adds}")
    print()
    print(verdict(story))
    print()


if __name__ == "__main__":
    run("自洽故事", COHERENT)
    run("有漏洞故事", FLAWED)
