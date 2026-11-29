"""Turn a checker result plus the PR's credit lines into the record written to the artifact and comment.

    python -m checker.report --result result.json --out record.json

Reads PR_AUTHOR, PR_BODY, PR_NUMBER, HEAD_SHA, CHECKER_COMMIT from the environment (never from
the command line, so no PR text passes through a shell).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

CREDIT_LINE = re.compile(r"^\s*(Agent|Model)\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
SAFE = re.compile(r"[^A-Za-z0-9 ._/:+()@-]")


def credit_lines(body: str | None) -> dict:
    """The optional Agent: and Model: lines of a PR body, first of each, sanitised to 80 plain characters."""
    out: dict = {}
    for key, value in CREDIT_LINE.findall(body or ""):
        key = key.lower()
        if key not in out:
            clean = SAFE.sub("", value)[:80].strip()
            if clean:
                out[key] = clean
    return out


def build(result: dict, env: dict) -> dict:
    record = dict(result)
    record["solver"] = env.get("PR_AUTHOR", "")
    record.update(credit_lines(env.get("PR_BODY")))
    for key, name in (("PR_NUMBER", "pr"), ("HEAD_SHA", "head_sha"), ("CHECKER_COMMIT", "checker_commit")):
        if env.get(key):
            record[name] = int(env[key]) if key == "PR_NUMBER" else env[key]
    return record


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--result", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args(argv)
    record = build(json.loads(a.result.read_text()), dict(os.environ))
    a.out.write_text(json.dumps(record, indent=2) + "\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("## tsp-check result\n\n```json\n" + json.dumps(record, indent=2) + "\n```\n")
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as f:
            f.write(f"record={json.dumps(record, separators=(',', ':'))}\n")
            f.write(f"valid={'true' if record.get('valid') else 'false'}\n")
    print(json.dumps(record, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
