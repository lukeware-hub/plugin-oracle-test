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


BLOCK_START = re.compile(r"^(\s*)-\s+id:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", re.M)
FIELD = r"^\s+{name}:\s*[\"']?([^\"'\n#]+?)[\"']?\s*(?:#.*)?$"
FILTER_ENDPOINTS = re.compile(r"M[ÉE]TODO /caminho|METHOD /path", re.I)
ID_SEGMENT = re.compile(r"^(\{\{.*\}\}|\d+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27})$")


def norm_path(path: str) -> str:
    """Endpoint shape of a scenario path: no query string, {id} for a {{variable}}, a number or a UUID."""
    path = path.split("?", 1)[0]
    return "/".join("{id}" if ID_SEGMENT.match(s) else s for s in path.split("/"))


def scenario_blocks(text: str) -> list[tuple[str, str]]:
    starts = list(BLOCK_START.finditer(text))
    return [(m.group(2), text[m.start():starts[i + 1].start() if i + 1 < len(starts) else len(text)])
            for i, m in enumerate(starts)]


def side_path(block: str, side: str) -> str | None:
    m = re.search(rf"^\s+{side}:\s*\n((?:\s+.*\n?)*?)\s+path:\s*[\"']?([^\"'\n]+?)[\"']?\s*$", block, re.M)
    return m.group(2) if m else None


def endpoints(text: str) -> list[dict]:
    """Endpoints the scenarios call, grouped by method and legacy path shape, biggest first."""
    groups: dict[tuple[str, str], dict] = {}
    for sid, block in scenario_blocks(text):
        method = re.search(FIELD.format(name="method"), block, re.M)
        legacy = side_path(block, "legacy")
        if not method or not legacy:
            continue
        new = side_path(block, "new_service")
        key = (method.group(1).upper(), norm_path(legacy))
        g = groups.setdefault(key, {"method": key[0], "legacy_path": key[1],
                                    "new_path": norm_path(new) if new else None, "count": 0,
                                    "filter_term": f"{key[0]} {key[1]}"})
        g["count"] += 1
    return sorted(groups.values(), key=lambda g: (-g["count"], g["legacy_path"], g["method"]))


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


WF_NAME = re.compile(r"^name:\s*[\"']?(.+?)[\"']?\s*$", re.M)
WF_REF = re.compile(r"github\.ref\s*==\s*'refs/heads/([\w./-]+)'")
WF_ARTIFACT = re.compile(r"^\s*name:\s*([\w.-]*)\$\{\{\s*github\.run_id\s*\}\}", re.M)
WF_JSON = re.compile(r"--json-file\s+\"?[^\"\s]*?([\w.-]+\.json)")
SECRET_INPUT = re.compile(r"secret|token|password|client_id|api_key", re.I)


def dispatch_inputs(text: str) -> list[str]:
    """Input names under `workflow_dispatch: inputs:` (indentation based, no YAML parser)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s*workflow_dispatch:\s*$", line):
            base = len(line) - len(line.lstrip())
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j >= len(lines) or not re.match(r"^\s*inputs:\s*$", lines[j]):
                return []
            inputs_indent = len(lines[j]) - len(lines[j].lstrip())
            names, child = [], None
            for ln in lines[j + 1:]:
                if not ln.strip() or ln.lstrip().startswith("#"):
                    continue
                indent = len(ln) - len(ln.lstrip())
                if indent <= inputs_indent or indent <= base:
                    break
                child = indent if child is None else child
                m = re.match(r"^\s*([\w-]+):\s*$", ln)
                if indent == child and m:
                    names.append(m.group(1))
            return names
    return []


def ci_workflows(root: Path) -> list[dict]:
    """GitHub workflows that run the oracle runner and can be started by hand (workflow_dispatch)."""
    out = []
    folder = root / ".github" / "workflows"
    for wf in sorted(folder.glob("*.y*ml")) if folder.is_dir() else []:
        text = wf.read_text(encoding="utf-8", errors="replace")
        if "oracle-capture" not in text or "workflow_dispatch" not in text:
            continue
        inputs = dispatch_inputs(text)
        name = WF_NAME.search(text)
        ref = WF_REF.search(text)
        artifact = WF_ARTIFACT.search(text)
        json_file = WF_JSON.search(text)
        out.append({"file": wf.name, "name": name.group(1) if name else wf.stem,
                    "ref": ref.group(1) if ref else None,
                    "inputs": [i for i in inputs if not SECRET_INPUT.search(i)],
                    "secret_inputs_never_use": [i for i in inputs if SECRET_INPUT.search(i)],
                    "artifact_prefix": artifact.group(1) if artifact else None,
                    "json_name": json_file.group(1) if json_file else None})
    return out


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
    summary["filter_supports_endpoints"] = bool(help_text and FILTER_ENDPOINTS.search(help_text))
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
        summary["endpoints"] = endpoints(text)
    else:
        problems.append(f"arquivo de cenários não encontrado: {args.scenarios}")

    makefile = root / "Makefile"
    block = make_block(makefile.read_text(encoding="utf-8", errors="replace"), args.make_target) \
        if makefile.is_file() else None
    summary["make_target"] = args.make_target if block else None
    summary["make_contract"] = bool(block) and all(v in block for v in CONTRACT_VARS)
    summary["make_contract_missing"] = [v for v in CONTRACT_VARS if not block or v not in block]

    summary["ci_workflows"] = ci_workflows(root)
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
