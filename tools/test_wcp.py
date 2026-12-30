import unittest
from difflib import unified_diff

from wcp import BOM, EOL, ROOT, checked


def sample(levels=(0, 1, 0), expanded="0"):
    lines = ["[GENERAL]", "Title=测试", "Unknown=a=b", "", "[TOPICS]",
             f"TitleList={len(levels)}"]
    for i, depth in enumerate(levels):
        fields = dict(Title=f"目录={i}🐉", Level=depth, Url="重复.htm", Icon="0",
                      Status="0", Keywords="", ContextNumber="1000",
                      ApplyTemp="0", Expanded=expanded, Kind="0")
        lines.extend(f"TitleList.{k}.{i}={v}" for k, v in fields.items())
    return BOM + (EOL.join(lines) + EOL * 2).encode("utf-16-le")


class WcpTests(unittest.TestCase):
    def test_round_trip(self):
        for levels in ((), (0,), (0, 1, 2, 1, 0)):
            for trim in (0, 4, 8):
                with self.subTest(levels=levels, trim=trim):
                    raw = sample(levels)
                    project = checked(raw[:len(raw)-trim])
                    self.assertEqual([d for d, _ in project.walk()], list(levels))

    def test_values_and_duplicates(self):
        project = checked(sample())
        self.assertEqual(len(project.roots), 2)
        child = project.roots[0].children[0]
        self.assertEqual(child.values["Title"], "目录=1🐉")
        self.assertEqual(child.values["Keywords"], "")
        self.assertEqual(child.values["ContextNumber"], "1000")

    def test_reindex(self):
        project = checked(sample())
        before = list(project.view())
        del project.roots[0].children[0]
        after = checked(project.serialize())
        self.assertEqual(after.roots[1].values["Title"], "目录=2🐉")
        delta = list(unified_diff(before, list(after.view())))
        self.assertEqual(len([l for l in delta if l.startswith("- ")]), 1)
        self.assertFalse(any(l.startswith("+{") for l in delta))

    def test_move(self):
        project = checked(sample())
        project.roots[0].children.append(project.roots.pop())
        rebuilt = checked(project.serialize())
        self.assertEqual([d for d, _ in rebuilt.walk()], [0, 1, 1])

    def test_expanded(self):
        a, b = checked(sample()), checked(sample(expanded="1"))
        self.assertEqual(list(a.view()), list(b.view()))
        self.assertNotEqual(list(a.view(True)), list(b.view(True)))

    def test_invalid_input(self):
        raw = sample()
        for bad in (raw[2:], raw[:-1], sample((1,)), sample((0, 2))):
            with self.assertRaises(ValueError):
                checked(bad)
        for old, new in (("TitleList=3", "TitleList=4"), ("Level.1", "Level.2"),
                         ("Url.0", "Title.0"), ("Kind.2", "Other.2"),
                         ("[TOPICS]", "[OTHER]"), ("\r\n", "\n")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                checked(raw.replace(old.encode("utf-16-le"), new.encode("utf-16-le")))

    def test_repository(self):
        paths = sorted(ROOT.glob("*.wcp"))
        self.assertIn(ROOT / "不全书.wcp", paths)
        for path in paths:
            with self.subTest(path=path):
                checked(path.read_bytes())


if __name__ == "__main__":
    unittest.main()
