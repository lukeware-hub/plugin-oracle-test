"""Shared helpers for the oracle-test plugin scripts (stdlib only, Python 3.10+)."""
from __future__ import annotations

import json
import re
import sys
from datetime import timedelta, timezone, tzinfo
from pathlib import Path

# Fields the report reads from the runner JSON (--json-file). A missing one is named in the error.
REQUIRED_TOP = ("generated_at", "totals", "scenarios")
REQUIRED_TOTALS = ("executed", "match", "divergence", "error", "match_symmetric_error")
REQUIRED_SCENARIO = ("id", "outcome", "legacy_status", "new_status", "legacy_latency_ms", "new_latency_ms")

_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")


class InputError(Exception):
    """Bad input file or argument: printed as a single line, exit code 2."""


def setup_utf8() -> None:
    """Force UTF-8 on stdout/stderr: a pipe on Windows defaults to the ANSI code page (cp1252)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def resolve_tz(name: str | None, utc_offset: str | None) -> tuple[tzinfo, str, str | None]:
    """Returns (tzinfo, label, warning).

    Tries the IANA name first. Without time zone data (Windows without the `tzdata` package),
    uses the explicit utc_offset from the project config; with neither, UTC. The label says
    which one was used, so the report never shows a guessed local time.
    """
    if name:
        try:
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
            try:
                return ZoneInfo(name), name, None
            except (ZoneInfoNotFoundError, ValueError):
                pass
        except ImportError:
            pass
    if utc_offset:
        m = _OFFSET.match(utc_offset.strip())
        if not m:
            raise InputError(f"utc_offset inválido: {utc_offset!r} (use o formato -03:00)")
        sign = -1 if m.group(1) == "-" else 1
        delta = timedelta(hours=int(m.group(2)), minutes=int(m.group(3))) * sign
        label = f"UTC{m.group(1)}{m.group(2)}:{m.group(3)}"
        warn = f"fuso {name!r} indisponível nesta máquina; usando {label} da config" if name else None
        return timezone(delta), label, warn
    warn = f"fuso {name!r} indisponível e sem utc_offset na config; usando UTC" if name else None
    return timezone.utc, "UTC", warn


def load_runner_json(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise InputError(f"resultado da rodada não encontrado: {p}. A rodada precisa gravar o JSON (--json-file).")
    try:
        rep = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise InputError(f"resultado da rodada inválido em {p}: {err}") from None
    if not isinstance(rep, dict):
        raise InputError(f"{p}: o JSON não é um objeto")
    missing = [k for k in REQUIRED_TOP if k not in rep]
    missing += [f"totals.{k}" for k in REQUIRED_TOTALS if k not in rep.get("totals", {})]
    for i, s in enumerate(rep.get("scenarios") or []):
        missing += [f"scenarios[{i}].{k}" for k in REQUIRED_SCENARIO if k not in s]
        if len(missing) > 10:
            break
    if missing:
        raise InputError(f"{p}: faltam campos do formato do runner: {', '.join(missing[:10])}")
    return rep


def load_jsonl(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        return []
    rows = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as err:
                raise InputError(f"linha {n} inválida em {p}: {err}") from None
    return rows


def find_config(start: str | Path, name: str = "oracle-test.yml") -> Path | None:
    """Walks up from start to the first folder holding the config, stopping at the git root."""
    cur = Path(start).resolve()
    for folder in (cur, *cur.parents):
        candidate = folder / name
        if candidate.is_file():
            return candidate
        if (folder / ".git").exists():
            return None
    return None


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
