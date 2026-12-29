import os
import sys

sys.path.insert(0, os.getcwd())

from slugify import slugify

assert slugify("  Hello, World!  It's me ") == "hello-world-it-s-me"
assert slugify("Café Crème") == "cafe-creme"
assert slugify("alpha beta gamma", max_length=12) == "alpha-beta"
assert slugify("a" * 80, max_length=10) == "a" * 10
assert slugify("!!!") == "untitled"
