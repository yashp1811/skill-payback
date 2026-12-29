"""Turn titles into URL slugs."""


def slugify(title, max_length=60):
    """Return a lowercase slug for a title.

    - Accented letters become plain letters: "Café" -> "cafe"
    - Every run of other characters becomes one hyphen
    - No hyphen at the start or end
    - At most max_length characters, cut at a hyphen where possible
    - "untitled" if nothing is left
    """
    raise NotImplementedError
