#!/usr/bin/env python3
"""PostToolUse / PostToolUseFailure hook (Bash): after a live oracle run, reminds Claude to build the report.

Silent (no output, exit 0) unless all of these hold:
- an `oracle-test.yml` exists in the event cwd or a parent folder (up to the git root);
- that config does not set `report_reminder: false` at the top level;
- one segment of the command (split on &&, ||, ;, | and newlines, after blanking quoted text, which is data
  such as a prompt or a tool list) is a live run: `make ... oracle-diff`
  (or the config's `make_target`) or `go run ... oracle-capture`, and not a help or dry run.
Never fails the tool call: any error ends in exit 0 with no output.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder from sys.path
from _common import find_config, setup_utf8  # noqa: E402

SPLIT = re.compile(r"&&|\|\||;|\||\n")
GO_RUN = re.compile(r"\bgo\s+run\b.*\boracle-capture\b")
MAKE = re.compile(r"\b(?:g?make)\b")
HELP_OR_DRY = re.compile(r"(?<![\w-])(?:-h|--help|-help|-n|--dry-run|--just-print)(?![\w-])")
REMINDER_OFF = re.compile(r"^report_reminder:\s*(?:false|no|off)\s*(?:#.*)?$", re.M | re.I)
MAKE_TARGET = re.compile(r"^\s+make_target:\s*[\"']?([\w.-]+)", re.M)
CI_WORKFLOW = re.compile(r"^\s+workflow:\s*[\"']?([\w. -]+?)[\"']?\s*(?:#.*)?$", re.M)
GH_RUN = re.compile(r"\bgh\s+workflow\s+run\b")
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
CI = ("A rodada do teste de comparação foi disparada no GitHub. Acompanhe a execução até terminar, baixe o "
      "resultado (artefato) e acione a skill report-whatsapp do plugin oracle-test para entregar o resumo "
      "simples e o report para o grupo.")

NOW = ("A rodada viva do teste de comparação acabou de rodar. Acione a skill report-whatsapp do plugin oracle-test "
       "e entregue o resumo simples no chat e o report pronto para colar no grupo, mesmo que a rodada tenha "
       "diferenças ou tenha falhado.")
LATER = ("A rodada viva do teste de comparação começou em segundo plano. Quando ela terminar, acione a skill "
         "report-whatsapp do plugin oracle-test e entregue o resumo simples e o report para o grupo.")


def unquoted(command: str) -> str:
    """The command with quoted text blanked: quoted text is data (a prompt, a tool list), not a command."""
    return QUOTED.sub('""', command)


def is_live(command: str, target: str) -> bool:
    for segment in SPLIT.split(unquoted(command)):
        if HELP_OR_DRY.search(segment):
            continue
        if GO_RUN.search(segment):
            return True
        if MAKE.search(segment) and re.search(rf"(?<![\w-]){re.escape(target)}(?![\w-])", segment):
            return True
    return False


def is_ci_dispatch(command: str, workflow: str | None) -> bool:
    for segment in SPLIT.split(command):
        bare = unquoted(segment)
        if GH_RUN.search(bare) and not HELP_OR_DRY.search(bare):
            # With live.ci.workflow set, only that workflow counts (a latency workflow is not a parity run).
            if workflow:
                if workflow in segment:
                    return True
            elif "oracle" in segment.lower():
                return True
    return False


def message(event: dict) -> str | None:
    tool_input = event.get("tool_input") or {}
    command = tool_input.get("command") or ""
    if not command.strip():
        return None
    config = find_config(event.get("cwd") or ".")
    if not config:
        return None
    text = config.read_text(encoding="utf-8", errors="replace")
    if REMINDER_OFF.search(text):
        return None
    w = CI_WORKFLOW.search(text)
    if is_ci_dispatch(command, w.group(1) if w else None):
        return CI
    m = MAKE_TARGET.search(text)
    if not is_live(command, m.group(1) if m else "oracle-diff"):
        return None
    return LATER if tool_input.get("run_in_background") else NOW


def main() -> None:
    setup_utf8()
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        text = message(event) if isinstance(event, dict) else None
    except Exception:  # a reminder must never break the tool call
        return
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event.get("hook_event_name", "PostToolUse"),
                                                 "additionalContext": text}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
