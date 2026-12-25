import re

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
        raise ValueError(f"Rengi #1A1E2A veya rgb(26, 30, 42) biçiminde yazın: {text}") from None
    return tuple(round(channel) for channel in channels)


def hex_color(text):
    channels = parse_color(text)
    return "#" + "".join(f"{channel:02X}" for channel in channels[:3 if channels[3] == 255 else 4])


def color_distance(first, second):
    return max(abs(one - two) for one, two in zip(parse_color(first), parse_color(second)))
