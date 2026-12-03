#!/usr/bin/env python3
"""Prepares a project for the oracle-test plugin, one step at a time (used by the oracle-setup skill).

Steps (each one is safe to run twice; a step that finds its work already done changes nothing):
  config   --detect <detect.json> [values]   writes oracle-test.yml from the detect output and the given values
  makefile [--target oracle-diff]            adds ORACLE_JSON_FILE and ORACLE_ARGS to the live make target
  filter   [--runner ./cmd/oracle-capture]   lets the runner --filter take a comma list and "METHOD /path" terms
  history  --path <file> [--import <old>]    creates the run history (optionally importing an old one)

Every step prints one JSON line: {"step", "status": changed|unchanged|skipped|refused, "files", "notes"}.
Exit codes: 0 changed/unchanged/skipped, 1 refused (the project has a shape this script does not know), 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder from sys.path
from _common import InputError, join_offset, load_jsonl, setup_utf8  # noqa: E402

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
CONTRACT_VARS = ("ORACLE_JSON_FILE", "ORACLE_ARGS")
CONTRACT_LINE = '$${ORACLE_JSON_FILE:+--json-file "$$ORACLE_JSON_FILE"} $$ORACLE_ARGS \\'
CONTRACT_COMMENT = [
    "# ORACLE_JSON_FILE (passed as --json-file only when set) and ORACLE_ARGS (extra runner flags, e.g. --three-way) are the",
    "# contract of the oracle-test plugin (oracle-test.yml); the run result JSON goes to a temp folder, outside the repository.",
]
OLD_FILTER = ("// matchesFilter: filtro vazio seleciona tudo; senão casa por ID ou categoria (substring).\n"
              "func matchesFilter(sc Scenario, filter string) bool {\n"
              "\treturn filter == \"\" || strings.Contains(sc.ID, filter) || strings.Contains(sc.Category, filter)\n"
              "}\n")
OLD_HELP = '"Filtro de cenários por ID ou categoria (vazio = todos)"'
NEW_HELP = ('"Filtro de cenários: lista separada por vírgula; cada termo é ID ou categoria (substring) ou um endpoint '
            '\\"MÉTODO /caminho\\" com {id} no lugar do id (vazio = todos)"')
SCENARIO_FIELDS = (r"\bMethod\s+string\b", r"\bLegacy\s+ScenarioEndpoint\b", r"\bNewService\s+ScenarioEndpoint\b",
                   r"\bPath\s+string\b")


def eol_of(path: Path) -> str:
    """The line end a file uses: a CRLF checkout must stay CRLF after the edit."""
    return "\r\n" if b"\r\n" in path.read_bytes() else "\n"


def write_eol(path: Path, text: str, eol: str) -> None:
    path.write_text(text, encoding="utf-8", newline=eol)


def result(step: str, status: str, files: list[str] | None = None, notes: list[str] | None = None) -> dict:
    return {"step": step, "status": status, "files": files or [], "notes": notes or []}


# ---------- config ----------

def yaml_str(value: str) -> str:
    """A YAML scalar: plain when safe, double-quoted otherwise."""
    if value == "" or re.search(r"^[\s\-?:,\[\]{}#&*!|>'\"%@`]|[:#]\s|\s$|^[+-]?\d", value):
        return json.dumps(value, ensure_ascii=False)
    return value


def ci_inputs(inputs: list[str]) -> list[tuple[str, str]]:
    """Logical name -> workflow input: filter, three_way and fail_on_diff by name, and test-data ids (`*_id`) as is.
    Other inputs (URLs, hosts, modes) stay out: the workflow defaults and the repository secrets decide them."""
    out: list[tuple[str, str]] = []
    for name in inputs:
        low = name.lower()
        key = ("filter" if "filter" in low else "three_way" if "three" in low
               else "fail_on_diff" if "fail" in low else name if low.endswith("_id") else None)
        if key and key not in (k for k, _ in out):
            out.append((key, name))
    return out


def make_has_target(root: Path, target: str) -> bool:
    mk = root / "Makefile"
    return mk.is_file() and re.search(rf"^{re.escape(target)}\s*:(?!=)", mk.read_text(encoding="utf-8"), re.M) is not None


def build_config(det: dict, a) -> str:
    root = Path(det["root"])
    runner = det["runner"]
    tags = a.tags
    offline = "make oracle-test" if make_has_target(root, "oracle-test") else f"go test -tags {tags} {runner}/..."
    lines = [
        "# oracle-test.yml: configuração do plugin oracle-test (github.com/lukeware-hub/plugin-oracle-test) neste projeto.",
        "# Sem segredo: só nomes de variáveis de ambiente.",
        "version: 1",
        f"project: {yaml_str(a.project)}",
    ]
    if a.github_repo:
        lines.append(f"github_repo: {yaml_str(a.github_repo)}")
    lines += [f"timezone: {yaml_str(a.timezone)}", f'utc_offset: "{a.utc_offset}"', "report_reminder: true", "",
              "harness:", f"  runner: {runner}", f"  build_tags: {tags}",
              f"  scenarios: {det.get('scenarios') or a.scenarios}", f"  offline: {offline}", "",
              "legacy:", f"  version: {yaml_str(a.legacy_version)}", f"  commit: {yaml_str(a.legacy_commit)}",
              f"  snapshot: {yaml_str(a.legacy_snapshot or '')}", "", "live:"]
    if det.get("make_target"):
        target = f"  make_target: {det['make_target']}"
        lines.append(f"{target:<33} # aceita ORACLE_FILTER, ORACLE_JSON_FILE e ORACLE_ARGS (Makefile)")
    lines.append('  command: ""')
    lines.append(f"  env_required: [{', '.join(a.env)}]")
    local = f"  local_allowed: {'true' if a.local_allowed else 'false'}"
    lines.append(f"{local:<33} # {a.local_reason}" if a.local_reason else local)
    wf = next((w for w in det.get("ci_workflows") or [] if w["file"] == a.ci_workflow), None)
    if a.ci_workflow and not wf:
        raise InputError(f"workflow {a.ci_workflow} não está em ci_workflows da detecção")
    if wf:
        head = "  ci:"
        lines.append(f"{head:<33} # workflow \"{wf['name']}\"; credenciais vêm dos secrets do repositório")
        lines += [f"    workflow: {wf['file']}", f"    ref: {wf['ref'] or 'main'}"]
        if wf.get("artifact_prefix"):
            lines.append(f"    artifact_prefix: {wf['artifact_prefix']}")
        if wf.get("json_name"):
            lines.append(f"    json_name: {wf['json_name']}")
        mapped = ci_inputs(wf["inputs"])
        if mapped:
            lines.append("    inputs:")
            lines += [f"      {k}: {v}" for k, v in mapped]
    lines += ["", f"guide: {a.guide}"]
    lines += ["docs:"] + [f"  - {d}" for d in a.doc] if a.doc else ["docs: []"]
    lines += ["", "report:", f"  title: {yaml_str(a.title or a.project)}", f"  history: {a.history}",
              f"  state_dir: {a.state_dir}"]
    labels = [lbl.partition("=") for lbl in a.label]
    if labels:
        lines.append("  labels:")
        lines += [f"    {k.strip()}: {yaml_str(v.strip())}" for k, _, v in labels]
    return "\n".join(lines) + "\n"


def step_config(a) -> tuple[dict, int]:
    det_path = Path(a.detect)
    if not det_path.is_file():
        raise InputError(f"saída da detecção não encontrada: {det_path}")
    det = json.loads(det_path.read_text(encoding="utf-8"))
    for flag in ("project", "legacy_version", "legacy_commit"):
        if not getattr(a, flag):
            raise InputError(f"--{flag.replace('_', '-')} é obrigatório")
    target = Path(det["root"]) / "oracle-test.yml"
    text = build_config(det, a)
    if target.is_file() and not a.force:
        same = target.read_text(encoding="utf-8") == text
        return result("config", "unchanged" if same else "skipped", [],
                      [] if same else ["oracle-test.yml já existe; use --force para reescrever"]), 0
    target.write_text(text, encoding="utf-8", newline="\n")
    return result("config", "changed", ["oracle-test.yml"]), 0


# ---------- makefile ----------

def patch_makefile(text: str, target: str) -> tuple[str | None, str]:
    """Returns (new text or None, note). None with an empty note means the contract is already there."""
    lines = text.split("\n")
    head = re.compile(rf"^{re.escape(target)}\s*:(?!=)")
    idx = [i for i, ln in enumerate(lines) if head.match(ln)]
    if not idx:
        return None, f"alvo {target} não encontrado no Makefile"
    recipe_at = next((i for i in idx if not re.match(rf"^{re.escape(target)}\s*:\s*export\b", lines[i])), None)
    if recipe_at is None:
        return None, f"alvo {target} sem receita"
    end = recipe_at + 1
    while end < len(lines) and lines[end].startswith("\t"):
        end += 1
    block = lines[idx[0]:end]
    if all(v in "\n".join(block) for v in CONTRACT_VARS):
        return None, ""
    summary = next((i for i in range(recipe_at + 1, end) if "--summary-file" in lines[i]), None)
    if summary is None or not lines[summary - 1].rstrip().endswith("\\"):
        return None, "a receita não tem a linha --summary-file no fim de um comando com continuação (\\)"
    indent = re.match(r"^\s*", lines[summary]).group(0)
    lines.insert(summary, indent + CONTRACT_LINE)
    exports = [f"{target}: export {v} := $({v})" for v in CONTRACT_VARS]
    lines[recipe_at:recipe_at] = exports
    first = idx[0]
    lines[first:first] = CONTRACT_COMMENT
    return "\n".join(lines), ""


def step_makefile(a) -> tuple[dict, int]:
    mk = Path(a.root) / "Makefile"
    if not mk.is_file():
        return result("makefile", "refused", notes=["Makefile não encontrado"]), 1
    text = mk.read_text(encoding="utf-8")
    new, note = patch_makefile(text, a.target)
    if new is None:
        return (result("makefile", "unchanged"), 0) if not note else (result("makefile", "refused", notes=[note]), 1)
    write_eol(mk, new, eol_of(mk))
    return result("makefile", "changed", ["Makefile"],
                  ["sem ORACLE_JSON_FILE e ORACLE_ARGS o comando do alvo é o mesmo de antes"]), 0


# ---------- filter ----------

def step_filter(a) -> tuple[dict, int]:
    runner = Path(a.root) / a.runner
    if not runner.is_dir():
        return result("filter", "refused", notes=[f"runner não encontrado: {a.runner}"]), 1
    sources = {p: p.read_text(encoding="utf-8") for p in sorted(runner.glob("*.go")) if not p.name.endswith("_test.go")}
    if any("func endpointMatches(" in t for t in sources.values()):
        return result("filter", "unchanged"), 0
    owner = next((p for p, t in sources.items() if OLD_FILTER in t), None)
    if owner is None:
        return result("filter", "refused", notes=["matchesFilter não tem a forma conhecida; nada foi mudado"]), 1
    code = sources[owner]
    eol = eol_of(owner)
    missing = [f for f in SCENARIO_FIELDS if not re.search(f, code)]
    if missing:
        return result("filter", "refused", notes=["o tipo Scenario não tem Method, Legacy.Path e NewService.Path"]), 1
    new_func = (TEMPLATES / "runner" / "filter.go.tmpl").read_text(encoding="utf-8")
    write_eol(owner, code.replace(OLD_FILTER, new_func), eol)
    files, notes = [owner.relative_to(a.root).as_posix()], []
    help_file = next((p for p, t in sources.items() if OLD_HELP in t), None)
    if help_file:
        text = help_file.read_text(encoding="utf-8")
        write_eol(help_file, text.replace(OLD_HELP, NEW_HELP), eol_of(help_file))
        files.append(help_file.relative_to(a.root).as_posix())
    else:
        notes.append("texto de ajuda do --filter não reconhecido: a detecção não vai saber que o filtro aceita "
                     "endpoints; ajuste o texto para citar \"MÉTODO /caminho\"")
    gomod = Path(a.root) / "go.mod"
    test = runner / "filter_test.go"
    if test.exists():
        notes.append("filter_test.go já existe; não foi trocado")
    elif gomod.is_file() and "github.com/stretchr/testify" in gomod.read_text(encoding="utf-8"):
        tags = re.search(r"^//go:build .+$", code, re.M)
        body = (TEMPLATES / "runner" / "filter_test.go.tmpl").read_text(encoding="utf-8")
        write_eol(test, (tags.group(0) + "\n\n" if tags else "") + body, eol)
        files.append(test.relative_to(a.root).as_posix())
    else:
        notes.append("sem testify no go.mod: o teste do filtro não foi criado")
    return result("filter", "changed", files, notes), 0


# ---------- history ----------

def step_history(a) -> tuple[dict, int]:
    path = Path(a.root) / a.path
    if path.is_file() and path.stat().st_size:
        return result("history", "unchanged"), 0
    rows = load_jsonl(Path(a.import_path)) if a.import_path else []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    notes = [f"{len(rows)} rodadas importadas"] if a.import_path else ["histórico vazio: a primeira rodada completa entra aqui"]
    return result("history", "changed", [a.path], notes), 0


def main(argv: list[str] | None = None) -> int:
    setup_utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="step", required=True)
    c = sub.add_parser("config")
    c.add_argument("--detect", required=True)
    c.add_argument("--project")
    c.add_argument("--github-repo")
    c.add_argument("--timezone", default="America/Sao_Paulo")
    c.add_argument("--utc-offset", default="-03:00")
    c.add_argument("--tags", default="oracle")
    c.add_argument("--scenarios", default="tests/oracle/scenarios.yml")
    c.add_argument("--legacy-version")
    c.add_argument("--legacy-commit")
    c.add_argument("--legacy-snapshot")
    c.add_argument("--env", action="append", default=[])
    c.add_argument("--local-allowed", action="store_true")
    c.add_argument("--local-reason")
    c.add_argument("--ci-workflow")
    c.add_argument("--guide", default="docs/oracle/ORACLE.md")
    c.add_argument("--doc", action="append", default=[])
    c.add_argument("--title")
    c.add_argument("--history", default="docs/oracle/historico.jsonl")
    c.add_argument("--state-dir", default=".claude/oracle-report")
    c.add_argument("--label", action="append", default=[])
    c.add_argument("--force", action="store_true")
    m = sub.add_parser("makefile")
    m.add_argument("--root", default=".")
    m.add_argument("--target", default="oracle-diff")
    f = sub.add_parser("filter")
    f.add_argument("--root", default=".")
    f.add_argument("--runner", default="./cmd/oracle-capture")
    h = sub.add_parser("history")
    h.add_argument("--root", default=".")
    h.add_argument("--path", default="docs/oracle/historico.jsonl")
    h.add_argument("--import", dest="import_path")
    a = ap.parse_args(join_offset(sys.argv[1:] if argv is None else argv))
    try:
        res, code = {"config": step_config, "makefile": step_makefile, "filter": step_filter,
                     "history": step_history}[a.step](a)
    except (InputError, json.JSONDecodeError) as err:
        print(f"erro: {err}", file=sys.stderr)
        return 2
    print(json.dumps(res, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
