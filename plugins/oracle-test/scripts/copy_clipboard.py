#!/usr/bin/env python3
"""Copies a UTF-8 text file to the clipboard on Windows, macOS or Linux, and says whether it worked.

Usage: copy_clipboard.py <file>
Prints one line in pt-BR ("copiado..." or "não copiado: <motivo>"). Exit 0 when copied, 1 when not.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder from sys.path
from _common import setup_utf8  # noqa: E402


def command_for(system: str, which=shutil.which) -> tuple[list[str] | None, bool]:
    """Returns (argv, reads_stdin). Windows reads the file itself, so non-ASCII text survives the console."""
    if system == "Windows":
        shell = which("powershell") or which("pwsh")
        if shell:
            script = "Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:ORACLE_CLIP_FILE)"
            return [shell, "-NoProfile", "-NonInteractive", "-Command", script], False
        return None, False
    if system == "Darwin":
        return (["pbcopy"], True) if which("pbcopy") else (None, True)
    if which("wl-copy"):
        return ["wl-copy"], True
    if which("xclip"):
        return ["xclip", "-selection", "clipboard"], True
    if which("xsel"):
        return ["xsel", "--clipboard", "--input"], True
    return None, True


def copy(path: Path, system: str | None = None) -> tuple[bool, str]:
    if not path.is_file():
        return False, f"não copiado: arquivo não encontrado ({path})"
    argv, reads_stdin = command_for(system or platform.system(), shutil.which)
    if not argv:
        return False, "não copiado: nenhuma ferramenta de área de transferência neste sistema"
    env = dict(os.environ, ORACLE_CLIP_FILE=str(path.resolve()))
    data = path.read_bytes() if reads_stdin else None
    try:
        proc = subprocess.run(argv, input=data, env=env, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as err:
        return False, f"não copiado: {err}"
    if proc.returncode != 0:
        detail = (proc.stderr or b"").decode("utf-8", errors="replace").strip().splitlines()
        return False, f"não copiado: {argv[0]} saiu com {proc.returncode} ({detail[0] if detail else 'sem detalhe'})"
    return True, "copiado para a área de transferência"


def main(argv: list[str] | None = None) -> int:
    setup_utf8()
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        print("uso: copy_clipboard.py <arquivo>", file=sys.stderr)
        return 2
    ok, text = copy(Path(args[0]))
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
