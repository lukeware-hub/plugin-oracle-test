import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _helpers import SCRIPTS

import hook_after_oracle as hook


def project(config: str | None = "version: 1\n") -> Path:
    root = Path(tempfile.mkdtemp())
    (root / ".git").mkdir()
    (root / "sub" / "deep").mkdir(parents=True)
    if config is not None:
        (root / "oracle-test.yml").write_text(config, encoding="utf-8")
    return root


def event(command: str, cwd: Path, background: bool = False, name: str = "PostToolUse") -> dict:
    tool_input = {"command": command}
    if background:
        tool_input["run_in_background"] = True
    return {"hook_event_name": name, "cwd": str(cwd), "tool_name": "Bash", "tool_input": tool_input}


class IsLiveTest(unittest.TestCase):
    def test_live_commands(self):
        for cmd in ("make oracle-diff", "ORACLE_FILTER=x make oracle-diff", "make -C . oracle-diff ORACLE_FILTER=p",
                    "make oracle-test && make oracle-diff", "go run -tags oracle ./cmd/oracle-capture --filter x",
                    "cd repo; go run ./cmd/oracle-capture"):
            self.assertTrue(hook.is_live(cmd, "oracle-diff"), cmd)

    def test_not_live(self):
        for cmd in ("make oracle-test", "go test -tags oracle ./tests/oracle/...", "make -n oracle-diff",
                    "go run ./cmd/oracle-capture -h", "go run ./cmd/oracle-capture --help", "grep oracle-diff Makefile",
                    "make oracle-diff-report", "echo make && cat oracle-diff"):
            self.assertFalse(hook.is_live(cmd, "oracle-diff"), cmd)

    def test_quoted_text_is_data(self):
        for cmd in ('claude -p "prepara o projeto; nunca rode make oracle-diff" --disallowedTools "Bash(make oracle-diff:*)"',
                    "echo 'go run ./cmd/oracle-capture'", 'git commit -m "make oracle-diff agora aceita ORACLE_ARGS"'):
            self.assertFalse(hook.is_live(cmd, "oracle-diff"), cmd)
        self.assertTrue(hook.is_live('ORACLE_FILTER="POST /a/{id}/b; GET /c" make oracle-diff', "oracle-diff"))
        self.assertTrue(hook.is_live("make oracle-diff ORACLE_ARGS='--three-way'", "oracle-diff"))

    def test_custom_target(self):
        self.assertTrue(hook.is_live("make parity-live", "parity-live"))


class MessageTest(unittest.TestCase):
    def test_reminds_from_subfolder(self):
        root = project()
        self.assertEqual(hook.message(event("make oracle-diff", root / "sub" / "deep")), hook.NOW)

    def test_background_run(self):
        root = project()
        self.assertEqual(hook.message(event("make oracle-diff", root, background=True)), hook.LATER)

    def test_silent_without_config(self):
        root = project(config=None)
        self.assertIsNone(hook.message(event("make oracle-diff", root)))

    def test_does_not_cross_git_root(self):
        outer = project()
        inner = outer / "inner"
        (inner / ".git").mkdir(parents=True)
        self.assertIsNone(hook.message(event("make oracle-diff", inner)))

    def test_reminder_off(self):
        root = project("version: 1\nreport_reminder: false  # time sem report\n")
        self.assertIsNone(hook.message(event("make oracle-diff", root)))

    def test_nested_reminder_key_ignored(self):
        root = project("version: 1\nreport:\n  report_reminder: false\n")
        self.assertEqual(hook.message(event("make oracle-diff", root)), hook.NOW)

    def test_make_target_from_config(self):
        root = project("version: 1\nlive:\n  make_target: parity-live\n")
        self.assertEqual(hook.message(event("make parity-live", root)), hook.NOW)


class CiDispatchTest(unittest.TestCase):
    def test_dispatch_of_configured_workflow(self):
        root = project("version: 1\nlive:\n  ci:\n    workflow: parity.yml  # GitHub\n")
        cmd = "gh workflow run parity.yml --ref main -f scenario_filter=precision"
        self.assertEqual(hook.message(event(cmd, root)), hook.CI)

    def test_dispatch_with_oracle_in_name(self):
        root = project()
        self.assertEqual(hook.message(event('gh workflow run "Oracle Parity" --ref main', root)), hook.CI)

    def test_other_dispatch_and_listing_are_silent(self):
        root = project("version: 1\nlive:\n  ci:\n    workflow: parity.yml\n")
        for cmd in ("gh workflow run build.yml", "gh workflow run oracle-latency.yml", "gh run list --workflow parity.yml", "gh workflow run parity.yml -h",
                    'claude -p "teste parity.yml" --disallowedTools "Bash(gh workflow run:*)"'):
            self.assertIsNone(hook.message(event(cmd, root)), cmd)


class ProcessTest(unittest.TestCase):
    def call(self, stdin: bytes) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-I", str(SCRIPTS / "hook_after_oracle.py")], input=stdin,
                              capture_output=True, timeout=30)

    def test_output_shape_for_failure_event(self):
        root = project()
        proc = self.call(json.dumps(event("make oracle-diff", root, name="PostToolUseFailure")).encode())
        self.assertEqual(proc.returncode, 0)
        out = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUseFailure")
        self.assertIn("report-whatsapp", out["hookSpecificOutput"]["additionalContext"])

    def test_garbage_input_is_silent(self):
        for data in (b"", b"not json", b"[]", json.dumps({"tool_input": None}).encode()):
            proc = self.call(data)
            self.assertEqual((proc.returncode, proc.stdout), (0, b""), data)


if __name__ == "__main__":
    unittest.main()
