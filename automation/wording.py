import re
from difflib import SequenceMatcher

NUMBER = r"\d+(?:[.,:]\d+)*"
GAP = ".{1,80}"
LETTERS = re.compile(r"[^\W\d_]{2,}")
IDENTIFIER = re.compile(r"\d{5,}")
ORDINAL = re.compile(r"[^\W\d_]+\s+\d+|\d+\s*\.\s*[^\W\d_]+")


CLOSES = re.compile(r"\b(?:close|hide|collapse|minimi[sz]e|fold|kapat(?:mak|ın)?|gizle(?:mek|yin)?|daralt(?:mak|ın)?|küçült(?:mek|ün)?|topla)\b")
OPENS = re.compile(r"\b(?:open|show|expand|unfold|reveal|maximi[sz]e|aç(?:mak|ın)?|göster(?:mek|in)?|genişlet(?:mek|in)?|büyüt(?:mek|ün)?)\b")


def opened(name):
    said = str(name or "").replace("I", "i").replace("İ", "i").lower()
    closes, opens = bool(CLOSES.search(said)), bool(OPENS.search(said))
    return None if closes == opens else closes


def escaped(text):
    return r"\s+".join(re.sub(r"([.*+?^${}()|\[\]\\/])", r"\\\1", word) for word in text.split())


def counted(name):
    name = " ".join(str(name or "").split())
    if not re.search(NUMBER, name) or not LETTERS.search(re.sub(NUMBER, " ", name)) or IDENTIFIER.search(name) or ORDINAL.fullmatch(name):
        return None
    return re.compile("^" + NUMBER.join(escaped(part).join(edges(part)) for part in re.split(NUMBER, name)) + "$")


def same_words(old, new):
    return re.sub(rf"{NUMBER}|[^\w\s]", "", str(old)).split() == re.sub(rf"{NUMBER}|[^\w\s]", "", str(new)).split()


def edges(part):
    return (r"\s*" if part[:1].isspace() else "", r"\s*" if part[-1:].isspace() else "") if part.strip() else ("", r"\s*" if part else "")


def worded(parts):
    return re.compile("^" + r"\s+".join(escaped(part) if part else GAP for part in parts) + "$")


def shared(old, new):
    left, right = str(old or "").split(), str(new or "").split()
    parts = []
    for tag, start, end, *_ in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        parts.append(" ".join(left[start:end]) if tag == "equal" else None)
    return parts if None in parts and any(part and LETTERS.search(part) for part in parts) else None


def both(names):
    words = [name.split() for name in names]
    same = 0
    while all(len(item) > same + 1 for item in words) and len({item[same] for item in words}) == 1:
        same += 1
    return " / ".join([names[0], *(" ".join(item[same:]) for item in words[1:])])[:80]
