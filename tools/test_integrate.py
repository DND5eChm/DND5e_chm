import unittest

from integrate import integrate
from test_wcp import sample
from wcp import checked


class IntegrationTests(unittest.TestCase):
    def test_subtree(self):
        target = checked(sample((0,)))
        source = checked(sample((0, 1, 1, 1)))
        source.roots[0].children[1].values["ContextNumber"] = ""
        source.roots[0].children[2].values["ContextNumber"] = "1001"
        result, changes, count = integrate(target, source, 0, 0)
        self.assertEqual(changes, [(0, "1000", "1002"), (1, "1000", "1003")])
        self.assertEqual(count, 4)
        self.assertEqual([n.values["ContextNumber"] for _, n in checked(result).walk()],
                         ["1000", "1002", "1003", "", "1001"])
        self.assertEqual(target.serialize(), sample((0,)))
        self.assertEqual(source.roots[0].values["ContextNumber"], "1000")

    def test_bounds_duplicate(self):
        a = checked(sample())
        for args in [(0,), (-1,), (8,), (1, -1), (1, 0, 5)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                integrate(a, a, *args)
