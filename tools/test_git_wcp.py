from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_wcp import sample
from wcp import ROOT, checked


class DriverTests(unittest.TestCase):
    def test_git_tree(self):
        with tempfile.TemporaryDirectory(prefix="wcp test ") as tmp:
            def run(*cmd, data=None, code=0):
                proc = subprocess.run(cmd, cwd=tmp, input=data, capture_output=True)
                self.assertEqual(proc.returncode, code, proc.stderr.decode(errors="replace"))
                return proc.stdout.strip()

            def git(*args, **kwargs):
                return run("git", *args, **kwargs).decode()

            def commit(project, *parent):
                (Path(tmp) / "test.wcp").write_bytes(project.serialize())
                git("add", ".gitattributes", "test.wcp")
                return git("commit-tree", git("write-tree"), *parent, "-m", "fixture")

            git("init", "-q")
            git("config", "user.name", "fixture")
            git("config", "user.email", "test@example.invalid")
            (Path(tmp) / ".gitattributes").write_bytes((ROOT / ".gitattributes").read_bytes())
            installer = [sys.executable, "-X", "utf8", str(ROOT / "tools/git_wcp.py")]
            run(*installer, "install")
            self.assertIn("wcp-driver.pyz", git("config", "--get", "merge.wcp.driver"))
            run(*installer, "install", code=1)
            base = commit(checked(sample()))
            ours, theirs = checked(sample()), checked(sample())
            ours.roots[0].values["Icon"] = "7"
            theirs.roots[0].values["Status"] = "8"
            a = commit(ours, "-p", base)
            b = commit(theirs, "-p", base)
            tree = git("merge-tree", "--write-tree", a, b)
            raw = run("git", "cat-file", "blob", tree + ":test.wcp")
            values = checked(raw).roots[0].values
            self.assertEqual((values["Icon"], values["Status"]), ("7", "8"))
            theirs.roots[0].values["Icon"] = "9"
            c = commit(theirs, "-p", base)
            git("merge-tree", "--write-tree", a, c, code=1)
            run(*installer, "uninstall")
            git("config", "--get", "merge.wcp.driver", code=1)
            git("merge-tree", "--write-tree", a, b, code=1)
            self.assertFalse(list((Path(tmp) / ".git").glob("wcp-driver.*")))
