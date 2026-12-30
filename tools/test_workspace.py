from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_wcp import sample
from workspace import Document, difference, preview, save_new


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
