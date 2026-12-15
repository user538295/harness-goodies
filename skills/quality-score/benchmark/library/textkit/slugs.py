"""URL slugs from free text."""
import re

NOT_SLUG_CHARACTERS = re.compile(r"[^a-z0-9]+")


def slugify(text):
    """Lower-case `text` with every run of other characters replaced by one hyphen, none at either end."""
    return NOT_SLUG_CHARACTERS.sub("-", text.lower()).strip("-")
