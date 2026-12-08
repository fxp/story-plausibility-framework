"""用有状态顺序抽取跑整本书并分析（对比旧架构）。

用法：
    python3 scripts/stateful_run.py data/time_machine_clean.txt \
        --title "The Time Machine" --max-chars 8000 --throttle 3
"""
import argparse
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from narrative_framework.stateful_extractor import stateful_extract   # noqa: E402
from narrative_framework.verdict import analyze, render_probabilistic  # noqa: E402

NOISE = {"NO_CAPABILITY", "GOAL_MISMATCH", "NO_GOAL", "ADD_REDUNDANT"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("text_file")
    ap.add_argument("--title", default="未命名")
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-chars", type=int, default=8000)
    ap.add_argument("--throttle", type=float, default=3.0)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "analysis", "stateful"))
    args = ap.parse_args()

    text = open(args.text_file, encoding="utf-8").read()
    story = stateful_extract(text, model=args.model, out_dir=args.out,
                             max_chars=args.max_chars, throttle=args.throttle,
                             title=args.title)

    report = analyze(story)
    real = [v for v in report.violations
            if v.severity in ("error", "warning") and v.code not in NOISE]
    by_code = collections.Counter(v.code for v in real)

    print("=" * 56)
    print(f"角色(归一): {len(story.characters)}  事件: {len(story.events)}")
    print(f"error+warning 总数: {len(report.errors) + len(report.warnings)}")
    print(f"去除动机噪声后剩余: {len(real)}")
    print("剩余按类型:")
    for code, n in by_code.most_common():
        print(f"  {code:24s} {n}")

    # 实质性残余明细（去认知/角色噪声）
    sub = [v for v in real if v.code in
           ("PRECONDITION_UNMET", "DELETE_ABSENT", "DEUS_EX_MACHINA",
            "TEMPORAL_PARADOX", "IRREVERSIBLE_VIOLATION")]
    ev = {e.id: e for e in story.events}
    print(f"\n实质性残余(去认知/角色噪声): {len(sub)}")
    for v in sub[:40]:
        e = ev.get(v.event_id)
        print(f"  {v.code:20s} [{v.event_id}] 动作={e.action if e else '?'!r}")
        print(f"      {v.message}")

    os.makedirs(args.out, exist_ok=True)
    out = os.path.join(args.out, "report.txt")
    lines = [f"角色 {len(story.characters)}, 事件 {len(story.events)}",
             f"error+warning {len(report.errors) + len(report.warnings)}",
             f"去动机噪声剩余 {len(real)}", "", "按类型:"]
    lines += [f"  {c}: {n}" for c, n in by_code.most_common()]
    lines += ["", "实质性残余:"]
    lines += [f"  {v.code} [{v.event_id}] {v.message}" for v in sub]
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())