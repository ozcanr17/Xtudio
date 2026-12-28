import re
from app.language import tr

SIMILARITY = 90
_FUNCTION = re.compile(r"rgba?\(\s*([^)]+)\)", re.IGNORECASE)


def parse_color(text):
    value = str(text).strip()
    match = _FUNCTION.fullmatch(value)
    try:
        if match:
            parts = [part for part in re.split(r"[\s,/]+", match.group(1).strip()) if part]
            if len(parts) not in {3, 4}:
                raise ValueError
            channels = [float(part[:-1]) * 2.55 if part.endswith("%") else float(part) for part in parts[:3]]
            alpha = parts[3] if len(parts) == 4 else "1"
            channels.append((float(alpha[:-1]) / 100 if alpha.endswith("%") else float(alpha)) * 255)
        else:
            digits = value.removeprefix("#")
            if len(digits) in {3, 4}:
                digits = "".join(digit * 2 for digit in digits)
            if len(digits) not in {6, 8} or not re.fullmatch(r"[0-9a-fA-F]+", digits):
                raise ValueError
            channels = [int(digits[index:index + 2], 16) for index in range(0, len(digits), 2)] + [255] * (len(digits) == 6)
        if not all(0 <= channel <= 255 for channel in channels):
            raise ValueError
    except ValueError:
        raise ValueError(tr("Rengi #1A1E2A veya rgb(26, 30, 42) biçiminde yaz: {}", text)) from None
    return tuple(round(channel) for channel in channels)


def hex_color(text):
    channels = parse_color(text)
    return "#" + "".join(f"{channel:02X}" for channel in channels[:3 if channels[3] == 255 else 4])


def color_distance(first, second):
    return max(abs(one - two) for one, two in zip(parse_color(first), parse_color(second)))


def color_test(expected, tolerance=None, minimum=None):
    if tolerance is None:
        minimum = float(SIMILARITY if minimum is None else minimum)
        if not 0 < minimum <= 100:
            raise ValueError(tr("En az benzerlik 0 ile 100 arasında olmalı."))
        tolerance = 255 * (100 - minimum) / 100
    tolerance = float(tolerance)
    if not 0 <= tolerance <= 255:
        raise ValueError(tr("Renk toleransı 0 ile 255 arasında olmalı."))
    return lambda actual: color_distance(expected, actual) <= tolerance


COLOR_NAMES = {"kirmizi": tr("kırmızı"), "turuncu": tr("turuncu"), "sari": tr("sarı"), "yesil": tr("yeşil"), "turkuaz": tr("turkuaz"), "mavi": tr("mavi"), "mor": tr("mor"),
               "pembe": tr("pembe"), "kahverengi": tr("kahverengi"), "siyah": tr("siyah"), "gri": tr("gri"), "beyaz": tr("beyaz")}
OTHER_NAMES = {"red": "kirmizi", "kızıl": "kirmizi", "orange": "turuncu", "yellow": "sari", "green": "yesil", "turquoise": "turkuaz", "teal": "turkuaz", "cyan": "turkuaz", "camgöbeği": "turkuaz",
               "blue": "mavi", "lacivert": "mavi", "navy": "mavi", "purple": "mor", "violet": "mor", "eflatun": "mor", "pink": "pembe", "magenta": "pembe", "brown": "kahverengi",
               "black": "siyah", "gray": "gri", "grey": "gri", "white": "beyaz"}
HUES = ((14, "kirmizi"), (42, "turuncu"), (68, "sari"), (165, "yesil"), (195, "turkuaz"), (255, "mavi"), (290, "mor"), (340, "pembe"), (361, "kirmizi"))


def spoken_color(key):
    return COLOR_NAMES.get(key, key)


def color_key(text):
    value = " ".join(str(text).replace("I", "ı").replace("İ", "i").lower().split())
    if value.startswith(("#", "rgb")):
        return hex_color(value)[:7]
    named = {label: key for key, label in COLOR_NAMES.items()}
    turkish = dict(zip(("kırmızı", "turuncu", "sarı", "yeşil", "turkuaz", "mavi", "mor", "pembe", "kahverengi", "siyah", "gri", "beyaz"), COLOR_NAMES))
    if value in COLOR_NAMES:
        return value
    if found := named.get(value) or turkish.get(value) or OTHER_NAMES.get(value.replace("ı", "i")) or OTHER_NAMES.get(value):
        return found
    raise ValueError(tr("“{}” rengi bilinmiyor. Şunlardan birini veya #E02020 gibi bir renk kodunu yaz: {}", text, ", ".join(COLOR_NAMES.values())))


def hue_of(value):
    red, green, blue = value[:3]
    high, low = max(red, green, blue), min(red, green, blue)
    if high == low:
        return 0
    step = high - low
    return 60 * ((green - blue) / step % 6 if high == red else (blue - red) / step + 2 if high == green else (red - green) / step + 4)


def hue_gap(one, two):
    gap = abs(hue_of(one) - hue_of(two))
    return min(gap, 360 - gap)


def chromatic(value):
    high, low = max(value[:3]), min(value[:3])
    return high >= 40 and high - low >= 28 and (high - low) / high >= .2


def color_name(value):
    if not chromatic(value):
        bright = sum(value[:3]) / 3
        return "siyah" if bright < 60 else "beyaz" if bright > 225 else "gri"
    name = next(key for limit, key in HUES if hue_of(value) < limit)
    return "kahverengi" if name in {"turuncu", "kirmizi"} and hue_of(value) > 8 and hue_of(value) < 50 and max(value[:3]) < 165 else name
