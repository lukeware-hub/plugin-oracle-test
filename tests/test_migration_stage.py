import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import _helpers  # noqa: F401
import migration_stage as ms


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = ms.main(list(argv))
    return code, out.getvalue()


class MigrationStageTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        d = os.path.join(self.root, "stages", "get-x")
        os.makedirs(d)
        self.f = os.path.join(d, "oracle.md")
        self.glob = os.path.join(self.root, "stages", "*", "oracle.md")
        with open(self.f, "w", encoding="utf-8") as h:
            h.write("---\nunit: get-x\nstatus: awaiting\n---\n\n# Oracle Test: get-x\n")

    def read(self):
        return open(self.f, encoding="utf-8").read()

    def test_list_shows_awaiting(self):
        self.assertEqual(run("list", "--files", self.glob), (0, "get-x\tawaiting\n"))

    def test_running_then_ok_with_evidence(self):
        self.assertEqual(run("set", "get-x", "running", "--files", self.glob)[0], 0)
        self.assertIn("status: running", self.read())
        code, _ = run("set", "get-x", "ok", "--files", self.glob, "--summary", "12/12 cenários",
                      "--parity", "100%", "--run-url", "https://github.com/o/r/actions/runs/1")
        self.assertEqual(code, 0)
        t = self.read()
        self.assertIn("status: ok", t)
        self.assertIn("## Evidência", t)
        self.assertIn("12/12 cenários · paridade 100% · https://github.com/o/r/actions/runs/1", t)
        self.assertEqual(run("list", "--files", self.glob)[1], "none\n")

    def test_ok_without_parity_or_adr_is_refused(self):
        code, out = run("set", "get-x", "ok", "--files", self.glob, "--summary", "s", "--parity", "98%")
        self.assertEqual(code, 2)
        self.assertIn("status: awaiting", self.read())

    def test_fail_needs_summary(self):
        self.assertEqual(run("set", "get-x", "fail", "--files", self.glob)[0], 2)

    def test_no_files_lists_none(self):
        self.assertEqual(run("list", "--files", os.path.join(self.root, "nada", "*.md")), (0, "none\n"))

    def test_missing_unit_points_to_migrate(self):
        code, out = run("set", "get-y", "running", "--files", self.glob)
        self.assertEqual(code, 2)
        self.assertIn("no stage file for get-y", out)


if __name__ == "__main__":
    unittest.main()
