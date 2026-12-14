#!/usr/bin/env python3
"""research-paper-translation 入口（纯标准库，无第三方依赖）。

用法：
  python run.py --input /input --output /app/output [--finalize]

  --extract（默认）  从材料抽取结构、掩码、术语，写出 result.json 骨架与 fill.json 模板。
  --finalize         合并 fill.json 的译文/译名，重新审计并写出最终 result.json。

详见 SKILL.md 与 references/。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))

import solve  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--topic", default="01-translate")
    ap.add_argument("--finalize", action="store_true")
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()

    solve.run(input_dir=args.input, output_dir=args.output,
              work_dir=args.work, finalize_mode=args.finalize)


if __name__ == "__main__":
    main()
