"""Stage files of another workflow, configured in oracle-test.yml as `stage.files` (a glob).

Each file has a frontmatter `status: awaiting|running|ok|fail`. The unit is the name of the file's folder.
Another workflow registers a file with `status: awaiting`; this plugin owns it from there.
  list --files GLOB                            units awaiting or running
  set <unit> running --files GLOB              round started
  set <unit> ok|fail --files GLOB --summary S [--run-url U] [--parity P] [--known-diff-adr A]
ok needs --parity 100% or --known-diff-adr. Only the status line and the evidence section change.
"""
import argparse
import datetime
import glob
import os
import re
import sys

STATES = ("awaiting", "running", "ok", "fail")


def stage_files(pattern):
    """unit (name of the file's folder) -> file."""
    return {os.path.basename(os.path.dirname(f)): f for f in sorted(glob.glob(pattern))}


def status_of(text):
    m = re.search(r"^---\n.*?^status:\s*(\S+).*?^---$", text, re.S | re.M)
    return m.group(1) if m else ""


def cmd_list(pattern):
    found = 0
    for unit, f in stage_files(pattern).items():
        st = status_of(open(f, encoding="utf-8").read())
        if st in ("awaiting", "running"):
            print(f"{unit}\t{st}")
            found += 1
    if not found:
        print("none")
    return 0


def cmd_set(pattern, unit, new, summary, run_url, parity, adr):
    f = stage_files(pattern).get(unit)
    if not f:
        print(f"error: no stage file for {unit} in {pattern}; the workflow that owns the stage registers it first")
        return 2
    text = open(f, encoding="utf-8").read()
    old = status_of(text)
    if old not in STATES:
        print(f"error: status={old or 'absent'} in {f}")
        return 2
    if new in ("ok", "fail") and not summary:
        print("error: --summary is required for ok and fail")
        return 2
    if new == "ok" and parity != "100%" and not adr:
        print("error: ok needs --parity 100% or --known-diff-adr")
        return 2
    text = re.sub(r"^status:\s*\S+", f"status: {new}", text, count=1, flags=re.M)
    if new in ("ok", "fail"):
        when = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z")
        if "## Evidência" not in text:
            text = text.rstrip("\n") + "\n\n## Evidência\n"
        text = text.rstrip("\n") + f"\n\n- {when} · {new} · {summary}"
        text += f" · paridade {parity}" if parity else ""
        text += f" · known_diff ADR {adr}" if adr else ""
        text += f" · {run_url}" if run_url else ""
        text += "\n"
    with open(f, "w", encoding="utf-8", newline="") as h:
        h.write(text)
    print(f"{unit} oracle {old} -> {new}")
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("list", "set"))
    ap.add_argument("unit", nargs="?")
    ap.add_argument("status", nargs="?", choices=("running", "ok", "fail"))
    ap.add_argument("--files", required=True, help="stage.files glob from oracle-test.yml")
    ap.add_argument("--summary", default="")
    ap.add_argument("--run-url", default="")
    ap.add_argument("--parity", default="")
    ap.add_argument("--known-diff-adr", default="")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        return cmd_list(a.files)
    if not a.unit or not a.status:
        ap.error("set needs <unit> <status>")
    return cmd_set(a.files, a.unit, a.status, a.summary, a.run_url, a.parity, a.known_diff_adr)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
