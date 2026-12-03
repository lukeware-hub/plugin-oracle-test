import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _helpers import SCRIPTS  # noqa: F401

import copy_clipboard as cc


def which_only(*names):
    return lambda n: f"/bin/{n}" if n in names else None


class CommandTest(unittest.TestCase):
    def test_windows_reads_file_not_stdin(self):
        argv, stdin = cc.command_for("Windows", which_only("powershell"))
        self.assertIn("Set-Clipboard", argv[-1])
        self.assertIn("UTF8", argv[-1])
        self.assertFalse(stdin)

    def test_mac(self):
        self.assertEqual(cc.command_for("Darwin", which_only("pbcopy")), (["pbcopy"], True))

    def test_linux_order(self):
        self.assertEqual(cc.command_for("Linux", which_only("xclip", "wl-copy"))[0], ["wl-copy"])
        self.assertEqual(cc.command_for("Linux", which_only("xsel"))[0][0], "xsel")

    def test_nothing_available(self):
        self.assertEqual(cc.command_for("Linux", which_only())[0], None)


class CopyTest(unittest.TestCase):
    def test_missing_file(self):
        ok, text = cc.copy(Path("nao-existe.txt"), "Linux")
        self.assertFalse(ok)
        self.assertIn("não encontrado", text)

    def test_no_tool(self):
        f = Path(tempfile.mkdtemp()) / "r.txt"
        f.write_text("🧪 ok", encoding="utf-8")
        with mock.patch.object(cc.shutil, "which", return_value=None):
            ok, text = cc.copy(f, "Linux")
        self.assertFalse(ok)
        self.assertIn("nenhuma ferramenta", text)

    def test_sends_utf8_bytes(self):
        f = Path(tempfile.mkdtemp()) / "r.txt"
        f.write_text("🧪 ação", encoding="utf-8")
        with mock.patch.object(cc.shutil, "which", side_effect=which_only("pbcopy")), \
                mock.patch.object(cc.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stderr=b"")
            ok, _ = cc.copy(f, "Darwin")
        self.assertTrue(ok)
        self.assertEqual(run.call_args.kwargs["input"], "🧪 ação".encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
