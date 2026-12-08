"""整本书 LLM 抽取 + 合理性分析（后台/可续跑）。

用法：
    python3 scripts/analyze_book.py <文本文件> [--chunk-size N] [--model M] [--out DIR]

流程：
    1. 分块（按段落，每块不超过 chunk_size 字符）
    2. 逐块调用 LLM 抽取，每块结果落盘为 JSON（断点续跑：已完成的块跳过）
    3. 全部完成后合并为单个 Story，跑全部检验器，输出报告

设计要点：
    - 每块独立落盘 + 重试，单块失败不中断整体，也不丢已完成的进度。
    - 结果目录默认 data/analysis。
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from narrative_framework import llm_extractor          # noqa: E402
from narrative_framework.verdict import verdict, render_probabilistic  # noqa: E402


def extract_with_retry(text: str, model: str, retries: int = 3) -> dict:
    last = None
    for attempt in range(1, retries + 1):
        try:
            return llm_extractor._extract_json(text, model=model)
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"    [重试 {attempt}/{retries}] 失败: {type(e).__name__}: {str(e)[:120]}",
                  file=sys.stderr, flush=True)
            time.sleep(2 * attempt)
    raise last  # type: ignore[misc]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("text_file")
    ap.add_argument("--chunk-size", type=int, default=2000)
    ap.add_argument("--model", default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "analysis"))
    ap.add_argument("--title", default="未命名")
    args = ap.parse_args()

    text = open(args.text_file, encoding="utf-8").read()
    chunks = llm_extractor.split_text(text, args.chunk_size)

    out_dir = args.out
    chunk_dir = os.path.join(out_dir, "chunks")
    os.makedirs(chunk_dir, exist_ok=True)

    model = args.model or llm_extractor.get_config()[1]
    print(f"模型={model}  分块数={len(chunks)}  块大小≈{args.chunk_size} 字符", file=sys.stderr, flush=True)

    payloads = []
    done = skipped = failed = 0
    for i, chunk in enumerate(chunks):
        path = os.path.join(chunk_dir, f"{i:04d}.json")
        if os.path.exists(path):
            payloads.append(json.load(open(path, encoding="utf-8")))
            skipped += 1
            continue
        print(f"[{i + 1}/{len(chunks)}] 抽取 {len(chunk)} 字符...", file=sys.stderr, flush=True)
        try:
            payload = extract_with_retry(chunk, model)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            payloads.append(payload)
            done += 1
        except Exception as e:  # noqa: BLE001
            payloads.append(None)
            failed += 1
            print(f"    [放弃] {i}: {str(e)[:120]}", file=sys.stderr, flush=True)

    print(f"完成：新抽取 {done}，续跑跳过 {skipped}，失败 {failed}", file=sys.stderr, flush=True)

    # 合并（跳过失败块）
    stories = [llm_extractor.build_story(p) for p in payloads if p is not None]
    if not stories:
        print("所有块均失败，无法合并。", file=sys.stderr)
        return 1
    merged = llm_extractor.merge_stories(stories, args.title)

    report = verdict(merged)
    prob = render_probabilistic(merged)
    out = f"{report}\n\n{prob}\n\n[统计] 角色 {len(merged.characters)}，事件 {len(merged.events)}，成功块 {done + skipped}，失败块 {failed}\n"
    open(os.path.join(out_dir, "report.txt"), "w", encoding="utf-8").write(out)
    print("\n" + out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
