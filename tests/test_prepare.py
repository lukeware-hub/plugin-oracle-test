import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from _helpers import FIXTURES

import prepare_project as pp

SCENARIO_GO = """//go:build oracle

package main

import "strings"

type ScenarioEndpoint struct {
	Path string `yaml:"path"`
}

type Scenario struct {
	ID         string
	Method     string
	Category   string
	Legacy     ScenarioEndpoint
	NewService ScenarioEndpoint
}

""" + pp.OLD_FILTER + """
func other() {}
"""
MAIN_GO = 'package main\n\nfunc flags() {\n\tfs.StringVar(&o.ScenarioFilter, "filter", "", ' + pp.OLD_HELP + ')\n}\n'


def run(*argv) -> tuple[int, dict | None, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = pp.main(list(argv))
    text = out.getvalue().strip()
    return code, (json.loads(text) if text else None), err.getvalue()


def project(eol: str = "\n", testify: bool = True) -> Path:
    root = Path(tempfile.mkdtemp())
    runner = root / "cmd" / "oracle-capture"
    runner.mkdir(parents=True)
    (runner / "scenario.go").write_text(SCENARIO_GO, encoding="utf-8", newline=eol)
    (runner / "main.go").write_text(MAIN_GO, encoding="utf-8", newline=eol)
    (root / "go.mod").write_text("module x\n" + ("require github.com/stretchr/testify v1.9.0\n" if testify else ""),
                                 encoding="utf-8")
    text = (FIXTURES / "Makefile.nocontract").read_text(encoding="utf-8")
    (root / "Makefile").write_text("# Live diff.\n" + text, encoding="utf-8", newline=eol)
    return root


class MakefileTest(unittest.TestCase):
    def test_adds_contract_once(self):
        root = project()
        code, res, _ = run("makefile", "--root", str(root))
        self.assertEqual((code, res["status"]), (0, "changed"))
        text = (root / "Makefile").read_text(encoding="utf-8")
        self.assertEqual(text.splitlines()[:5], [
            "# Live diff.", pp.CONTRACT_COMMENT[0], pp.CONTRACT_COMMENT[1],
            "oracle-diff: export ORACLE_FILTER := $(ORACLE_FILTER)",
            "oracle-diff: export ORACLE_JSON_FILE := $(ORACLE_JSON_FILE)"])
        self.assertIn("\t\t" + pp.CONTRACT_LINE + "\n\t\t--summary-file", text)
        self.assertIn("other:\n\techo", text)
        code, res, _ = run("makefile", "--root", str(root))
        self.assertEqual((code, res["status"]), (0, "unchanged"))

    def test_keeps_crlf(self):
        root = project("\r\n")
        run("makefile", "--root", str(root))
        raw = (root / "Makefile").read_bytes()
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))

    def test_unknown_shape_refused(self):
        root = project()
        (root / "Makefile").write_text("oracle-diff:\n\tgo run ./cmd/oracle-capture\n", encoding="utf-8")
        code, res, _ = run("makefile", "--root", str(root))
        self.assertEqual((code, res["status"]), (1, "refused"))
        self.assertEqual((root / "Makefile").read_text(encoding="utf-8"), "oracle-diff:\n\tgo run ./cmd/oracle-capture\n")


class FilterTest(unittest.TestCase):
    def test_replaces_filter_help_and_adds_test(self):
        root = project()
        code, res, _ = run("filter", "--root", str(root))
        self.assertEqual((code, res["status"]), (0, "changed"))
        runner = root / "cmd" / "oracle-capture"
        code_text = (runner / "scenario.go").read_text(encoding="utf-8")
        self.assertIn("func endpointMatches(pattern, path string) bool", code_text)
        self.assertNotIn(pp.OLD_FILTER, code_text)
        self.assertIn("func other() {}", code_text)
        self.assertIn(pp.NEW_HELP, (runner / "main.go").read_text(encoding="utf-8"))
        test = (runner / "filter_test.go").read_text(encoding="utf-8")
        self.assertTrue(test.startswith("//go:build oracle\n\npackage main\n"))
        self.assertEqual(run("filter", "--root", str(root))[1]["status"], "unchanged")

    def test_keeps_crlf(self):
        root = project("\r\n")
        run("filter", "--root", str(root))
        for name in ("scenario.go", "main.go", "filter_test.go"):
            raw = (root / "cmd" / "oracle-capture" / name).read_bytes()
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), name)

    def test_without_testify_no_test_file(self):
        root = project(testify=False)
        _, res, _ = run("filter", "--root", str(root))
        self.assertEqual(res["status"], "changed")
        self.assertFalse((root / "cmd" / "oracle-capture" / "filter_test.go").exists())
        self.assertTrue(any("testify" in n for n in res["notes"]))

    def test_unknown_shape_refused(self):
        root = project()
        path = root / "cmd" / "oracle-capture" / "scenario.go"
        path.write_text(SCENARIO_GO.replace("strings.Contains(sc.ID, filter)", "sc.ID == filter"), encoding="utf-8")
        before = path.read_text(encoding="utf-8")
        code, res, _ = run("filter", "--root", str(root))
        self.assertEqual((code, res["status"]), (1, "refused"))
        self.assertEqual(path.read_text(encoding="utf-8"), before)


class ConfigTest(unittest.TestCase):
    def detect_file(self, root: Path) -> Path:
        det = {"root": str(root), "runner": "./cmd/oracle-capture", "scenarios": "tests/oracle/scenarios.yml",
               "make_target": "oracle-diff",
               "ci_workflows": [{"file": "parity.yml", "name": "Oracle Parity", "ref": "main",
                                 "inputs": ["scenario_filter", "three_way_diff", "fail_on_diff", "new_auth_url",
                                            "product_id"],
                                 "secret_inputs_never_use": ["legacy_client_secret"],
                                 "artifact_prefix": "oracle-diff-report-", "json_name": "oracle-diff-result.json"}]}
        path = root / "detect.json"
        path.write_text(json.dumps(det), encoding="utf-8")
        return path

    def test_writes_config_from_detection(self):
        root = project()
        (root / "Makefile").write_text("oracle-test:\n\tgo test ./...\n", encoding="utf-8")
        code, res, err = run("config", "--detect", str(self.detect_file(root)), "--project", "meu-servico",
                             "--github-repo", "dono/meu-servico", "--legacy-version", "v1.2.3",
                             "--legacy-commit", "abc1234", "--env", "LEGACY_TOKEN", "--env", "NEW_TOKEN",
                             "--local-reason", "regra do projeto", "--ci-workflow", "parity.yml",
                             "--doc", "docs/oracle/decisoes.md", "--label", "precision=cálculo de valores",
                             "--utc-offset", "-03:00")
        self.assertEqual((code, res["status"]), (0, "changed"), err)
        text = (root / "oracle-test.yml").read_text(encoding="utf-8")
        for line in ("project: meu-servico", 'utc_offset: "-03:00"', "  offline: make oracle-test",
                     "  version: v1.2.3", '  snapshot: ""',
                     "  make_target: oracle-diff        # aceita ORACLE_FILTER, ORACLE_JSON_FILE e ORACLE_ARGS (Makefile)",
                     "  env_required: [LEGACY_TOKEN, NEW_TOKEN]",
                     "  local_allowed: false            # regra do projeto",
                     '  ci:                             # workflow "Oracle Parity"; credenciais vêm dos secrets do repositório',
                     "      filter: scenario_filter", "      three_way: three_way_diff", "      fail_on_diff: fail_on_diff",
                     "      product_id: product_id", "  - docs/oracle/decisoes.md", "    precision: cálculo de valores"):
            self.assertIn(line + "\n", text, line)
        self.assertNotIn("new_auth_url", text)
        self.assertNotIn("secret", text.split("credenciais")[1].split("\n", 1)[1])
        code, res, _ = run("config", "--detect", str(self.detect_file(root)), "--project", "outro",
                           "--legacy-version", "v1", "--legacy-commit", "a")
        self.assertEqual((code, res["status"]), (0, "skipped"))

    def test_requires_legacy_version(self):
        root = project()
        code, _, err = run("config", "--detect", str(self.detect_file(root)), "--project", "x")
        self.assertEqual(code, 2)
        self.assertIn("--legacy-version", err)

    def test_unknown_workflow(self):
        root = project()
        code, _, err = run("config", "--detect", str(self.detect_file(root)), "--project", "x",
                           "--legacy-version", "v1", "--legacy-commit", "a", "--ci-workflow", "nope.yml")
        self.assertEqual(code, 2)
        self.assertIn("nope.yml", err)


class HistoryTest(unittest.TestCase):
    def test_empty_then_unchanged(self):
        root = project()
        code, res, _ = run("history", "--root", str(root))
        self.assertEqual((code, res["status"]), (0, "changed"))
        self.assertEqual((root / "docs" / "oracle" / "historico.jsonl").read_text(encoding="utf-8"), "")

    def test_import_old_history(self):
        root = project()
        old = root / "old.jsonl"
        shutil.copy(FIXTURES / "history_v1.jsonl", old)
        _, res, _ = run("history", "--root", str(root), "--import", str(old))
        rows = (root / "docs" / "oracle" / "historico.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(rows), len(old.read_text(encoding="utf-8").splitlines()))
        self.assertIn(f"{len(rows)} rodadas importadas", res["notes"])
        self.assertEqual(run("history", "--root", str(root))[1]["status"], "unchanged")


if __name__ == "__main__":
    unittest.main()
