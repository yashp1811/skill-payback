import unittest

from slugify import slugify


class SlugifyTest(unittest.TestCase):
    def test_words_and_punctuation(self):
        self.assertEqual(slugify("  Hello, World!  It's me "), "hello-world-it-s-me")

    def test_accents(self):
        self.assertEqual(slugify("Café Crème"), "cafe-creme")

    def test_cut_at_hyphen(self):
        self.assertEqual(slugify("alpha beta gamma", max_length=12), "alpha-beta")

    def test_long_single_word(self):
        self.assertEqual(slugify("a" * 80, max_length=10), "a" * 10)

    def test_nothing_left(self):
        self.assertEqual(slugify("!!!"), "untitled")


if __name__ == "__main__":
    unittest.main()
