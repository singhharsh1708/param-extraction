#!/usr/bin/env python3
"""Send the extraction prompt and snippet files to Claude Opus 4.8, print YAML.

    python extract.py snippets/priv_19_3_1.txt snippets/priv_2_1.txt
"""
from __future__ import annotations

import sys
from pathlib import Path

from anthropic import Anthropic

MODEL = "claude-opus-4-8"
HERE = Path(__file__).parent
SYSTEM_PROMPT = (HERE / "prompts" / "system_prompt.md").read_text()
USER_TEMPLATE = (HERE / "prompts" / "user_template.md").read_text()


def build_user_message(paths: list[Path]) -> str:
    blocks = [p.read_text().strip() for p in paths]
    return USER_TEMPLATE.replace("{{SNIPPETS}}", "\n\n".join(blocks))


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv]
    if not paths:
        print("usage: python extract.py <snippet.txt> [snippet.txt ...]", file=sys.stderr)
        return 2

    client = Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": build_user_message(paths)}],
    )
    for block in response.content:
        if block.type == "text":
            print(block.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
