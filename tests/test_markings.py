"""The order of the markings and the reading of a word that is not one of them (design 3.3). Written before the check."""
import itertools
import unittest

from publishlib import markings

ORDER = ["TLP:CLEAR", "TLP:GREEN", "TLP:AMBER", "TLP:AMBER+STRICT", "TLP:RED"]


class Order(unittest.TestCase):
    def test_the_order_is_the_designs(self):
        for low, high in itertools.combinations(ORDER, 2):
            self.assertTrue(markings.weaker(low, high), (low, high))
            self.assertFalse(markings.weaker(high, low), (high, low))
            self.assertFalse(markings.weaker(low, low))

    def test_an_unknown_word_is_read_as_red(self):
        for word in ("", "SECRET", "tlp:green", "TLP:GREEN ", "TLP:AMBER+", None, 3, ["TLP:CLEAR"], "TLP:WHITE"):
            with self.subTest(word=word):
                self.assertEqual(markings.read(word), "TLP:RED")
                self.assertFalse(markings.known(word))
                self.assertFalse(markings.weaker("TLP:RED", markings.read(word)))
                self.assertTrue(markings.weaker("TLP:AMBER+STRICT", markings.read(word)))

    def test_the_strictest_of_several(self):
        self.assertEqual(markings.strictest(["TLP:CLEAR", "TLP:AMBER", "TLP:GREEN"]), "TLP:AMBER")
        self.assertEqual(markings.strictest(["TLP:GREEN", "nonsense"]), "TLP:RED")
        self.assertIsNone(markings.strictest([]))


if __name__ == "__main__":
    unittest.main()
