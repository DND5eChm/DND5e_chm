from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_wcp import sample
from workspace import Document, difference, preview, save_new, FieldConflict, resolve_files


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "源.wcp"
        self.path.write_bytes(sample())
        self.doc = Document.open(self.path)

    def test_search(self):
        self.assertEqual(self.doc.find("#2"), [2])
        self.assertEqual(self.doc.find("目录=1"), [1])
        self.assertEqual(self.doc.find("重复.htm"), [0, 1, 2])

    def test_preview(self):
        raw, info = preview(self.doc, self.doc, 2, 0)
        self.assertIn("调整 1", info)
        with self.assertRaises(FileExistsError):
            save_new(self.path, raw, [self.doc])
        self.assertEqual(self.path.read_bytes(), sample())
        self.path.write_bytes(sample((0,)))
        with self.assertRaisesRegex(ValueError, "外部修改"):
            save_new(self.path.with_name("新.wcp"), raw, [self.doc])

    def test_diff(self):
        other = Document(self.path, sample(expanded="1"))
        self.assertFalse(difference(self.doc, other))
        self.assertEqual(len(difference(self.doc, other, True)), 6)

    def test_conflict_decisions(self):
        docs = [self.doc]
        for v in ("1", "2"):
            p = self.path.with_name(v + ".wcp")
            data = Document.open(self.path).project
            data.roots[0].values["Icon"] = v
            if v == "1":
                data.roots[1].values["Status"] = "8"
            p.write_bytes(data.serialize())
            docs.append(Document.open(p))
        with self.assertRaises(FieldConflict) as error:
            resolve_files(docs, {})
        where, before, ours, theirs = error.exception.args
        self.assertEqual((before, ours, theirs), ("0", "1", "2"))
        for choice, value in [("ours", "1"), ("theirs", "2")]:
            raw = resolve_files(docs, {where: choice})
            result = Document(self.path, raw).project
            self.assertEqual(result.roots[0].values["Icon"], value)
            self.assertEqual(result.roots[1].values["Status"], "8")
