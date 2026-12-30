import json
from pathlib import Path
import tempfile
import unittest

from catalog import load, save, sync
from test_wcp import sample
from wcp import checked, ROOT


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "first"
        self.output = self.folder.with_name("next")

    def test_identity_and_rollback(self):
        before = sample()
        p = checked(before)
        ids = save(p, self.folder)
        p.roots[1].children.append(p.roots[0].children.pop())
        p.roots.reverse()
        p.roots[0].values["Status"] = "6"
        updated = sync(self.folder, before, p.serialize(), self.output)
        self.assertEqual(updated, {0: ids[2], 1: ids[1], 2: ids[0]})
        self.assertEqual(load(self.output)[0].serialize(), p.serialize())
        self.assertEqual(load(self.folder)[0].serialize(), before)

    def test_edit_and_stale(self):
        ids = save(checked(sample()), self.folder)
        path = self.folder / (ids[0] + ".json")
        obj = json.loads(path.read_text(encoding="utf-8"))
        obj["values"]["Title"] = "新标题"
        path.write_text(json.dumps(obj), encoding="utf-8")
        self.assertEqual(load(self.folder)[0].roots[0].values["Title"], "新标题")
        with self.assertRaisesRegex(ValueError, "基线"):
            sync(self.folder, sample(), sample(), self.output)
        self.assertFalse(self.output.exists())
        obj["children"][0]["id"] = ids[0]
        path.write_text(json.dumps(obj), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "UUID"):
            load(self.folder)

    def test_repository(self):
        for path in ROOT.glob("*.wcp"):
            folder = self.folder.with_name(path.stem)
            raw = path.read_bytes()
            save(checked(raw), folder)
            self.assertEqual(load(folder)[0].serialize(), raw)
