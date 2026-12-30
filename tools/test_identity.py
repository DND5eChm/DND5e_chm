import unittest
from copy import deepcopy

from identity import Index, match
from wcp import checked
from test_wcp import sample


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.base = checked(sample((0, 1, 0, 1)))
        self.side = deepcopy(self.base)

    def compare(self):
        return match(Index(self.base), Index(self.side))

    def test_move_and_reorder(self):
        a, b = self.side.roots
        b.children.append(a.children.pop())
        self.side.roots.reverse()
        self.assertEqual(self.compare().pairs, {0: 3, 1: 2, 2: 0, 3: 1})

    def test_rename_with_empty_context(self):
        for p in (self.base, self.side):
            p.roots[0].values.update(Url="unique", ContextNumber="")
        self.side.roots[0].values["Title"] = "new"
        self.assertEqual(self.compare().pairs[0], 0)

    def test_duplicate_ambiguity(self):
        for p in (self.base, self.side):
            p.roots[0].children *= 2
        self.side.roots[0].children.pop()
        result = self.compare()
        self.assertEqual(result.ambiguous, {1: [1], 2: [1]})
        with self.assertRaisesRegex(ValueError, "#1"):
            result.require_clear(Index(self.base), Index(self.side))

    def test_empty_folder_rename_needs_review(self):
        for p in (self.base, self.side):
            p.roots[0].values.update(Url="", ContextNumber="")
        self.side.roots[0].values["Title"] = "?"
        self.assertIn(0, self.compare().ambiguous)

    def test_renamed_folder(self):
        self.side.roots[0].values.update(Title="new", Url="moved.htm")
        self.assertEqual(self.compare().pairs[0], 0)

    def test_neighbors(self):
        self.base = checked(sample((0,) * 5))
        self.base.roots[3] = deepcopy(self.base.roots[1])
        self.side = deepcopy(self.base)
        self.side.roots[3].values["Icon"] = "4"
        self.assertEqual(self.compare().pairs[3], 3)

    def test_real_identity(self):
        from wcp import ROOT
        for path in ROOT.glob("*.wcp"):
            a = Index(checked(path.read_bytes()))
            result = match(a, a)
            self.assertEqual(result.pairs, {i: i for i in a.nodes}, path.name)
