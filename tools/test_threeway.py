import unittest
from copy import deepcopy

from test_wcp import sample
from wcp import checked, Node
from threeway import merge_bytes


def added(title, context=""):
    return Node(dict(checked(sample()).roots[0].values, Title=title,
                     Url=title + ".htm", ContextNumber=context))


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.base = checked(sample((0, 1, 0, 1, 0)))
        self.a, self.b = deepcopy(self.base), deepcopy(self.base)

    def result(self):
        return checked(merge_bytes(*(p.serialize() for p in (self.base, self.a, self.b))))

    def test_fields(self):
        self.a.roots[0].values["Icon"] = "3"
        self.b.roots[0].values["Status"] = "5"
        v = self.result().roots[0].values
        self.assertEqual((v["Icon"], v["Status"]), ("3", "5"))
        self.b.roots[0].values["Icon"] = "4"
        with self.assertRaisesRegex(ValueError, "Icon"):
            self.result()

    def test_insertions(self):
        self.a.roots.insert(0, added("A"))
        self.b.roots.append(added("B"))
        roots = self.result().roots
        self.assertEqual([r.values["Title"] for r in roots[::4]], ["A", "B"])
        self.b.roots.insert(0, self.b.roots.pop())
        with self.assertRaisesRegex(ValueError, "插入"):
            self.result()

    def test_collision(self):
        self.a.roots[0].children.append(added("A", "42"))
        self.b.roots[1].children.append(added("B", "42"))
        with self.assertRaisesRegex(ValueError, "ContextNumber"):
            self.result()

    def test_delete_edit(self):
        self.a.roots.pop(0)
        self.b.roots[0].children[0].values["Icon"] = "7"
        with self.assertRaisesRegex(ValueError, "删除"):
            self.result()

    def test_move_edit(self):
        self.a.roots[1].children.append(self.a.roots[0].children.pop())
        self.b.roots[0].children[0].values["Icon"] = "7"
        self.assertEqual(self.result().roots[1].children[-1].values["Icon"], "7")
        self.b.roots[2].children.append(self.b.roots[0].children.pop())
        with self.assertRaisesRegex(ValueError, "父节点"):
            self.result()

    def test_cycle(self):
        self.a.roots[0].children.append(self.a.roots.pop(1))
        self.b.roots[1].children.append(self.b.roots.pop(0))
        with self.assertRaisesRegex(ValueError, "循环"):
            self.result()

    def test_expanded(self):
        self.a.roots[0].values["Expanded"] = "1"
        self.b.roots.pop()
        self.assertEqual(self.result().serialize(), self.b.serialize())
