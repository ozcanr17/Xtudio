import json
import os
import re
from functools import lru_cache
from pathlib import Path

VARIABLE = "RPA_STUDIO_LANGUAGE"
DEFAULT = "tr"
SINGULAR = re.compile(r"(?<![\d.,/])(1 (?:more |code |visible |saved |variable )?"
                      r"(?:object|test|step|page|event|file|name|option|line|second|window|match))(?:es|s)\b()")


ALPHABET = {letter: place for place, letter in enumerate("abcçdefgğhıijklmnoöpqrsştuüvwxyz", 1000)}


def folded(text):
    from automation.screen_text import plain

    return plain(text)


def alphabetic(text):
    return [ALPHABET.get(letter, ord(letter) if ord(letter) < 1000 else ord(letter) + 1000) for letter in str(text).replace("I", "ı").replace("İ", "i").lower()]


def language():
    return "en" if os.environ.get(VARIABLE, DEFAULT).lower().startswith("en") else DEFAULT


@lru_cache(maxsize=1)
def translations():
    if language() == DEFAULT:
        return {}
    return json.loads(Path(__file__).with_name("english.json").read_text(encoding="utf-8"))


def tr(text, *values, context=""):
    known = translations()
    text = known.get(f"{context}/{text}") or known.get(text, text)
    if not values:
        return text
    text = text.format(*values)
    return text if language() == DEFAULT else SINGULAR.sub(r"\1\2", text)
