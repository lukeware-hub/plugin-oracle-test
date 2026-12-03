#!/usr/bin/env python3
"""Inspects a project for the oracle harness and prints a JSON summary (used by the oracle-setup skill).

Usage: detect_harness.py --root <project> [--runner ./cmd/oracle-capture] [--tags oracle]
       [--scenarios tests/oracle/scenarios.yml] [--make-target oracle-diff] [--state-dir .claude/oracle-report]
       [--help-file <saved -h output>] [--source-scan]

Flags come from the real `go run -tags <tags> <runner> -h` output. If Go cannot build the runner,
`flags` is null and `problems` says why; scanning main.go instead happens only with --source-scan,
and the summary marks it.
Exit codes: 0 the minimum contract holds, 1 something is missing (see `problems`), 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder from sys.path
from _common import setup_utf8  # noqa: E402

REQUIRED_FLAGS = ("filter", "json-file", "summary-file")
HELP_FLAG = re.compile(r"^\s{1,4}-{1,2}([a-z0-9][a-z0-9-]*)\b", re.M)
SOURCE_FLAG = re.compile(r"\.(?:String|Bool|Int|Int64|Float64|Duration|Uint)?Var\([^,]+,\s*\"([a-z0-9][a-z0-9-]*)\"")
CATEGORY = re.compile(r"^\s*category:\s*[\"']?([A-Za-z0-9_-]+)", re.M)
CONTRACT_VARS = ("ORACLE_JSON_FILE", "ORACLE_ARGS")


def parse_help(text: str) -> list[str]:
    return sorted(set(HELP_FLAG.findall(text)) - {"h", "help"})


def parse_source(text: str) -> list[str]:
    return sorted(set(SOURCE_FLAG.findall(text)))


def categories(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in CATEGORY.findall(text):
        out[c] = out.get(c, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def make_block(text: str, target: str) -> str | None:
    """Recipe lines and target-specific variable lines of `target` in a Makefile."""
    head = re.compile(rf"^{re.escape(target)}\s*:(?!=)")
    block: list[str] = []
    inside = False
    for line in text.splitlines():
        if head.match(line):
            block.append(line)
            inside = True
        elif inside and line.startswith("\t"):
            block.append(line)
        else:
            inside = False
    return "\n".join(block) if block else None


def run_help(root: Path, runner: str, tags: str) -> tuple[str | None, str | None]:
    go = shutil.which("go")
    if not go:
        return None, "Go não encontrado no PATH"
    try:
        proc = subprocess.run([go, "run", "-tags", tags, runner, "-h"], cwd=root, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=300)
    except subprocess.TimeoutExpired:
        return None, "go run -h passou de 5 minutos"
    text = (proc.stderr or "") + (proc.stdout or "")
    if not HELP_FLAG.search(text):
        first = next((ln for ln in text.splitlines() if ln.strip()), "sem saída")
        return None, f"go run -h não listou as flags ({first[:200]}); rode `go mod download` e tente de novo"
    return text, None


def gitignored(root: Path, path: str) -> bool | None:
    git = shutil.which("git")
    if not git:
        return None
    proc = subprocess.run([git, "check-ignore", "-q", path.rstrip("/") + "/x"], cwd=root, capture_output=True)
    return {0: True, 1: False}.get(proc.returncode)


def detect(args) -> tuple[dict, int, list[str]]:
    root = Path(args.root).resolve()
    problems: list[str] = []
    summary: dict = {"root": str(root), "runner": args.runner, "flags": None, "flags_source": None}

    if not (root / args.runner).is_dir():
        problems.append(f"runner não encontrado: {args.runner}")
    help_text, why = (Path(args.help_file).read_text(encoding="utf-8"), None) if args.help_file else (None, None)
    if help_text is None and (root / args.runner).is_dir():
        help_text, why = run_help(root, args.runner, args.tags)
    if help_text is not None:
        summary["flags"], summary["flags_source"] = parse_help(help_text), "go run -h"
    elif args.source_scan:
        src = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted((root / args.runner).glob("*.go"))
                        if not p.name.endswith("_test.go"))
        summary["flags"], summary["flags_source"] = parse_source(src), "main.go (varredura do código, menos confiável)"
        problems.append(f"flags lidas do código porque {why}")
    else:
        problems.append(why or "não foi possível ler as flags do runner")

    flags = summary["flags"] or []
    if summary["flags"] is not None:
        missing = [f for f in REQUIRED_FLAGS if f not in flags]
        if missing:
            problems.append("o runner não tem as flags mínimas: " + ", ".join("--" + f for f in missing))
    summary["attest_flag"] = next(("--" + f for f in flags if f.startswith("attest-")), None)
    summary["has_three_way"] = "three-way" in flags
    summary["has_var"] = "var" in flags

    scen = root / args.scenarios
    summary["scenarios"] = args.scenarios if scen.is_file() else None
    if scen.is_file():
        text = scen.read_text(encoding="utf-8", errors="replace")
        summary["categories"] = categories(text)
        summary["scenario_count"] = len(re.findall(r"^\s*-\s+id:", text, re.M))
    else:
        problems.append(f"arquivo de cenários não encontrado: {args.scenarios}")

    makefile = root / "Makefile"
    block = make_block(makefile.read_text(encoding="utf-8", errors="replace"), args.make_target) \
        if makefile.is_file() else None
    summary["make_target"] = args.make_target if block else None
    summary["make_contract"] = bool(block) and all(v in block for v in CONTRACT_VARS)
    summary["make_contract_missing"] = [v for v in CONTRACT_VARS if not block or v not in block]

    summary["state_dir_ignored"] = gitignored(root, args.state_dir)
    return summary, (1 if problems else 0), problems


def main(argv: list[str] | None = None) -> int:
    setup_utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--runner", default="./cmd/oracle-capture")
    ap.add_argument("--tags", default="oracle")
    ap.add_argument("--scenarios", default="tests/oracle/scenarios.yml")
    ap.add_argument("--make-target", default="oracle-diff")
    ap.add_argument("--state-dir", default=".claude/oracle-report")
    ap.add_argument("--help-file")
    ap.add_argument("--source-scan", action="store_true")
    args = ap.parse_args(argv)
    if not Path(args.root).is_dir():
        print(f"erro: pasta do projeto não encontrada: {args.root}", file=sys.stderr)
        return 2
    summary, code, problems = detect(args)
    summary["problems"] = problems
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
