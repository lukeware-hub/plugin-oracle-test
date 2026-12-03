#!/usr/bin/env python3
"""Builds the oracle report for a chat group (WhatsApp formatting, pt-BR), from the runner JSON.

Plain language for any reader: what the test is, how today went, whether it improved, what is
still different and the next step. Every number comes from here; nobody types one by hand.

Usage:
  report_whatsapp.py --json <runner.json> --history <historico.jsonl> --title "<projeto>"
      [--timezone America/Sao_Paulo] [--utc-offset -03:00] [--scope auto|full|partial]
      [--filter-label "<texto>"] [--label categoria=texto ...] [--notes notes.json]
      [--intro "<texto>"] [--next "<texto>"] [--link <url>] [--out <arquivo>]
      [--import-history <historico antigo>] [--no-save]
      [--endpoint "MÉTODO /caminho" ... --scenarios tests/oracle/scenarios.yml]

notes.json maps a scenario id to one plain sentence ("o que difere · situação"); without a note
the item shows the scenario name and "em análise".
--endpoint keeps only the scenarios of those endpoints ({id} in place of an id) and recounts the
totals; it is for a runner whose --filter cannot select endpoints, and it makes the round partial.
Exit codes: 0 ok, 2 bad input, 3 the text broke a plain-language rule.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder from sys.path
from _common import InputError, load_jsonl, load_runner_json, resolve_tz, setup_utf8  # noqa: E402
from detect_harness import FIELD, norm_path, scenario_blocks, side_path  # noqa: E402

MAX_LINES = 20
MAX_ITEMS = 5
PARTIAL_SHARE = 0.9  # fallback only: --scope auto with no filter information
SLOW_MIN_MS = 1000
SLOW_FACTOR = 3
DEFAULT_INTRO = ("enviamos os mesmos pedidos ao sistema antigo e ao novo e comparamos as respostas. "
                 "Resposta igual = o novo já faz o mesmo que o antigo.")

# Words a lay reader does not know. The report fails (exit 3) instead of sending them.
FORBIDDEN = [
    (re.compile(r"\bMATCH\b|\bDIVERGENCE\b"), "MATCH/DIVERGENCE"),
    (re.compile(r"paridade", re.I), "paridade"),
    (re.compile(r"\bp\.p\.", re.I), "p.p."),
    (re.compile(r"\bADR(-\d+)?\b"), "ADR"),
    (re.compile(r"three[- ]way", re.I), "three-way"),
    (re.compile(r"known_diff", re.I), "known_diff"),
    (re.compile(r"(?<![\w-])--[a-z][a-z-]+"), "nome de flag"),
    (re.compile(r"\b(?:HTTP\s*)?[1-5]\d\d\s*[x×]\s*[1-5]\d\d\b"), "status HTTP"),
    (re.compile(r"\bstatus\s+[1-5]\d\d\b", re.I), "status HTTP"),
]


def pct(part: int, whole: int) -> float:
    return part / whole * 100 if whole else 0.0


def fmt_pct(value: float) -> str:
    # 99.96% must not print as "100%" and 0.4% not as "0%": one decimal, cut (never rounded up), near the ends.
    if 99 <= value < 100 or 0 < value < 1:
        text = f"{int(value * 10) / 10:.1f}"
    else:
        text = f"{int(value + 0.5)}"  # half up: 62.5% shows 63%
    return text.replace(".", ",") + "%"


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def endpoint_of(scenarios_text: str) -> dict[str, set[str]]:
    """Scenario id -> its endpoint terms ("MÉTODO /caminho"), legacy and new path shapes."""
    out: dict[str, set[str]] = {}
    for sid, block in scenario_blocks(scenarios_text):
        method = re.search(FIELD.format(name="method"), block, re.M)
        if not method:
            continue
        paths = [p for p in (side_path(block, "legacy"), side_path(block, "new_service")) if p]
        out[sid] = {f"{method.group(1).upper()} {norm_path(p)}" for p in paths}
    return out


def filter_endpoints(rep: dict, scenarios_text: str, terms: list[str]) -> dict:
    """Keeps the scenarios of the given endpoints and recounts the totals from them."""
    wanted = {f"{m.upper()} {p.strip()}" for m, _, p in (t.strip().partition(" ") for t in terms) if p.strip()}
    if not wanted:
        raise InputError("--endpoint precisa ser \"MÉTODO /caminho\"")
    ends = endpoint_of(scenarios_text)
    kept = [s for s in rep["scenarios"] if ends.get(s["id"], set()) & wanted]
    if not kept:
        raise InputError("nenhum teste da rodada é desses endpoints: " + ", ".join(sorted(wanted)))
    count = lambda outcome: sum(1 for s in kept if s["outcome"] == outcome)  # noqa: E731
    totals = dict(rep["totals"], executed=len(kept), match=count("match"), divergence=count("divergence"),
                  error=count("error"),
                  match_symmetric_error=sum(1 for s in kept if s["outcome"] == "match" and s.get("symmetric_error")),
                  non_deterministic=sum(1 for s in kept if s.get("determinism") == "non_deterministic"))
    return dict(rep, totals=totals, scenarios=kept)


def run_row(rep: dict, scope: str) -> dict:
    t = rep["totals"]
    return {"generated_at": rep["generated_at"], "date": "", "executed": t["executed"], "match": t["match"],
            "divergence": t["divergence"], "error": t["error"],
            "match_symmetric_error": t["match_symmetric_error"], "scope": scope, "source": "oracle-capture"}


def decide_scope(arg: str, rep: dict, history: list[dict]) -> str:
    if arg in ("full", "partial"):
        return arg
    full = [r for r in history if r.get("scope") == "full" and r.get("generated_at") != rep["generated_at"]]
    last = full[-1]["executed"] if full else 0
    return "partial" if last and rep["totals"]["executed"] < last * PARTIAL_SHARE else "full"


def previous_full(history: list[dict], generated_at: str) -> dict | None:
    full = [r for r in history if r.get("scope") == "full" and r.get("generated_at") < generated_at]
    return full[-1] if full else None


def block_result(rep: dict) -> list[str]:
    t = rep["totals"]
    executed, match, sym = t["executed"], t["match"], t["match_symmetric_error"] or 0
    lines = ["*Resultado de hoje*",
             f"✅ {match} de {plural(executed, 'teste', 'testes')} com resposta igual ({fmt_pct(pct(match, executed))})"]
    if sym:
        lines.append(f"   • {match - sym} com os valores calculados idênticos")
        lines.append(f"   • {sym} com o mesmo erro nos dois (pedido inválido, esperado)")
    if t["divergence"]:
        lines.append(f"⚠️ {t['divergence']} com resposta diferente")
    if t["error"]:
        lines.append(f"❌ {t['error']} não {'rodou' if t['error'] == 1 else 'rodaram'} "
                     "(problema de conexão ou de dado de teste)")
    if not t["divergence"] and not t["error"]:
        lines.append("Nenhuma resposta diferente nesta rodada.")
    nd = t.get("non_deterministic") or 0
    if rep.get("three_way") and nd:
        lines.append(f"🔁 Em {nd} o próprio sistema antigo respondeu diferente ao repetir o pedido (não é falha do novo)")
    return lines


def block_compare(rep: dict, prev: dict | None, tz) -> list[str]:
    if not prev:
        return []
    t = rep["totals"]
    now = round(pct(t["match"], t["executed"]), 1)
    before = round(pct(prev["match"], prev["executed"]), 1)
    when = sp_date(prev["generated_at"], tz).strftime("%d/%m")
    if now > before:
        head = "📈 Melhorou"
    elif now < before:
        head = "📉 Piorou"
    else:
        head = "➖ Igual"
    line = f"{head}: {fmt_pct(now)} hoje, {fmt_pct(before)} antes"
    delta = t["executed"] - prev["executed"]
    if delta > 0:
        line += f" · {plural(delta, 'teste novo', 'testes novos')}"
    elif delta < 0:
        line += f" · {plural(-delta, 'teste a menos', 'testes a menos')}"
    return [f"*Comparado com a última vez ({when})*", line]


def block_open(rep: dict, notes: dict, budget: int) -> list[str]:
    open_items = [s for s in rep["scenarios"] if s["outcome"] in ("divergence", "error")]
    if not open_items:
        return []
    shown = open_items[:max(1, min(MAX_ITEMS, budget))]
    lines = ["*O que ainda está diferente*"]
    for n, s in enumerate(shown, 1):
        text = notes.get(s["id"])
        if not text:
            label = (s.get("name") or s["id"]).strip()
            text = f"{label} · {'não rodou' if s['outcome'] == 'error' else 'resposta diferente'} · em análise"
        lines.append(f"{n}. {text}")
    rest = len(open_items) - len(shown)
    if rest:
        lines.append(f"+ {plural(rest, 'outro', 'outros')} no relatório completo")
    return lines


def slow_line(rep: dict) -> list[str]:
    slow = [s for s in rep["scenarios"] if s["new_latency_ms"] >= SLOW_MIN_MS
            and s["new_latency_ms"] >= SLOW_FACTOR * max(s["legacy_latency_ms"], 1)]
    if not slow:
        return []
    return [f"🐢 O sistema novo foi bem mais lento que o antigo em {plural(len(slow), 'teste', 'testes')}"]


def default_next(t: dict) -> str:
    div, err = t["divergence"], t["error"]
    fix = "o caso diferente" if div == 1 else f"os {div} casos diferentes"
    solve = "o teste que não rodou" if err == 1 else f"os {err} testes que não rodaram"
    if div and err:
        return f"corrigir {fix}, resolver {solve} e rodar de novo."
    if div:
        return f"corrigir {fix} e rodar de novo."
    if err:
        return f"resolver {solve} e rodar de novo."
    return "nenhuma diferença; falta a confirmação da pessoa responsável."


def sp_date(iso: str, tz) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz)


def build(rep: dict, history: list[dict], args, tz, tz_label: str, scope: str, notes: dict) -> str:
    t = rep["totals"]
    when = sp_date(rep["generated_at"], tz)
    stamp = f"_{when:%d/%m/%Y, %H:%M}" + ("" if tz_label == (args.timezone or "") else f" ({tz_label})") + "_"
    head = [f"🧪 *Teste de comparação · {args.title}*", stamp, "",
            f"*O que é:* {args.intro or DEFAULT_INTRO}", ""]
    if scope == "partial":
        label = args.filter_label or "um grupo de testes"
        head += [f"_Rodada parcial: só {label} ({plural(t['executed'], 'teste', 'testes')})_", ""]
    result = block_result(rep) + slow_line(rep)
    compare = block_compare(rep, previous_full(history, rep["generated_at"]), tz) if scope == "full" else []
    tail = [f"*Próximo passo:* {args.next or default_next(t)}"]
    if args.link:
        tail.append(f"🔗 Relatório completo: {args.link}")
    used = sum(1 for line in head + result + compare + tail if line.strip())
    opened = block_open(rep, notes, MAX_LINES - used - 2)
    parts = [head, result, compare, opened, tail]
    out: list[str] = []
    for part in parts:
        if not part:
            continue
        if out and out[-1] != "":
            out.append("")
        out.extend(part)
    return "\n".join(out).strip() + "\n"


def check_plain(text: str) -> list[str]:
    return sorted({label for rx, label in FORBIDDEN if rx.search(text)})


def parse_labels(items: list[str]) -> dict:
    labels = {}
    for item in items or []:
        key, sep, value = item.partition("=")
        if not sep or not key.strip() or not value.strip():
            raise InputError(f"--label precisa do formato categoria=texto: {item!r}")
        labels[key.strip()] = value.strip()
    return labels


def load_notes(path: str | None) -> dict:
    if not path:
        return {}
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as err:
        raise InputError(f"notas inválidas em {p}: {err}") from None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise InputError(f"{p}: as notas precisam ser um objeto id -> texto")
    return data


def save_row(path: Path, history: list[dict], row: dict) -> list[dict]:
    if any(r.get("generated_at") == row["generated_at"] for r in history):
        return history
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return history + [row]


def import_history(target: Path, source: str | None) -> None:
    if not source or target.exists():
        return
    rows = load_jsonl(source)
    if rows:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8",
                          newline="\n")


def join_offset(argv: list[str]) -> list[str]:
    """`--utc-offset -03:00` looks like an option to argparse before Python 3.14: glue it as `--utc-offset=-03:00`."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--utc-offset" and i + 1 < len(argv):
            out.append(f"--utc-offset={argv[i + 1]}")
            i += 2
            continue
        out.append(argv[i])
        i += 1
    return out


def main(argv: list[str] | None = None) -> int:
    setup_utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", required=True)
    ap.add_argument("--history", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--timezone")
    ap.add_argument("--utc-offset")
    ap.add_argument("--scope", choices=("auto", "full", "partial"), default="auto")
    ap.add_argument("--filter-label")
    ap.add_argument("--label", action="append")
    ap.add_argument("--notes")
    ap.add_argument("--intro")
    ap.add_argument("--next")
    ap.add_argument("--link")
    ap.add_argument("--out")
    ap.add_argument("--import-history")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--endpoint", action="append")
    ap.add_argument("--scenarios")
    args = ap.parse_args(join_offset(sys.argv[1:] if argv is None else argv))
    try:
        tz, tz_label, warn = resolve_tz(args.timezone, args.utc_offset)
        if warn:
            print(f"aviso: {warn}", file=sys.stderr)
        labels = parse_labels(args.label)
        notes = load_notes(args.notes)
        rep = load_runner_json(args.json)
        if args.endpoint:
            if not args.scenarios or not Path(args.scenarios).is_file():
                raise InputError("--endpoint precisa de --scenarios com o arquivo de cenários do projeto")
            rep = filter_endpoints(rep, Path(args.scenarios).read_text(encoding="utf-8"), args.endpoint)
            args.scope = "partial"
            args.filter_label = args.filter_label or ", ".join(args.endpoint)
        history_path = Path(args.history)
        import_history(history_path, args.import_history)
        history = load_jsonl(history_path)
        scope = decide_scope(args.scope, rep, history)
        if scope == "partial" and not args.filter_label and labels:
            cats = [c for c in dict.fromkeys(labels.get(s.get("category") or "", "") for s in rep["scenarios"]) if c]
            args.filter_label = ", ".join(cats) or None
        row = run_row(rep, scope)
        row["date"] = sp_date(rep["generated_at"], tz).strftime("%d/%m")
        if not args.no_save:
            history = save_row(history_path, history, row)
        text = build(rep, history, args, tz, tz_label, scope, notes)
    except InputError as err:
        print(f"erro: {err}", file=sys.stderr)
        return 2
    bad = check_plain(text)
    if bad:
        print(f"erro: o report tem termos técnicos ({', '.join(bad)}); reescreva as notas em linguagem simples.",
              file=sys.stderr)
        return 3
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
