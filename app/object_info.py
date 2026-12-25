from urllib.parse import urlsplit

from automation.operations import element_type

BOOLEAN = {True: "Evet", False: "Hayır", None: ""}


def seconds(value):
    return f"{value:.1f}".rstrip("0").rstrip(".") if value is not None else "?"


def image_format(source):
    if source.startswith("data:image/"):
        return source[11:].split(";")[0].split(",")[0].split("+")[0].upper()
    extension = urlsplit(source).path.rpartition(".")[2]
    return extension.upper() if 2 <= len(extension) <= 5 else ""


def stored(entry):
    attributes = entry.get("attributes") or {}
    return {"value": entry.get("value"), "secret": entry.get("sensitive", False), "placeholder": attributes.get("placeholder", ""),
            "enabled": entry.get("enabled"), "text": entry.get("name", ""), "href": attributes.get("href", ""),
            "checked": entry.get("checked"), "alt": attributes.get("alt", ""), "selected": entry.get("selected")}


def rows(entry, info=None):
    data = info if info is not None else stored(entry)
    kind, media = element_type(entry), data.get("media")
    enabled = ("Etkin", BOOLEAN.get(data.get("enabled"), ""))
    colors = [("Yazı rengi", data.get("color", "")), ("Arka plan", data.get("background", ""))]
    if data.get("secret"):
        value = "Gizli"
    else:
        value = data.get("value")
        value = "Boş" if value == "" else "" if value is None else str(value)
    options = data.get("options") or []
    if media:
        state = "Bitti" if media["ended"] else "Duraklatıldı" if media["paused"] else "Oynatılıyor"
        result = [("Oynatma", state), ("Konum", f"{seconds(media['time'])} / {seconds(media['duration'])} saniye"),
                  ("Ses düzeyi", f"%{round(media['volume'] * 100)}" + (" · sessize alındı" if media["muted"] else "")),
                  ("Altyazı", "Var" if media["tracks"] else "Yok")]
    elif kind == "liste":
        chosen = [option["label"] for option in options if option.get("selected")]
        labels = [option["label"] for option in options]
        result = [("Seçili değer", ", ".join(chosen) or value),
                  ("Seçenekler", ", ".join(labels[:12]) + (f" ve {len(labels) - 12} seçenek daha" if len(labels) > 12 else "")),
                  ("Çoklu seçim", BOOLEAN.get(data.get("multiple"), "")), enabled]
    elif kind in {"metin_alani", "kaydirici", "dosya"}:
        limits = " – ".join(str(data[key]) for key in ("minimum", "maximum") if data.get(key))
        result = [("Değer", value), ("İpucu metni", data.get("placeholder", "")), ("Aralık", limits), enabled,
                  ("Salt okunur", BOOLEAN.get(data.get("readonly"), "")), colors[0]]
    elif kind == "baglanti":
        result = [("Metin", data.get("text", "")), ("Adres", data.get("href", "")),
                  ("Yeni sekmede açılır", BOOLEAN.get(data.get("new_tab"), "")), colors[0]]
    elif kind == "gorsel":
        natural = data.get("natural")
        result = [("Açıklama", data.get("alt") or "Yok"), ("Yüklendi", BOOLEAN.get(data.get("loaded"), "")),
                  ("Biçim", image_format(data.get("source", ""))), ("Özgün boyut", f"{natural[0]} × {natural[1]} px" if natural else "")]
    elif kind in {"onay", "secenek"}:
        mark = "Kısmen" if data.get("indeterminate") else BOOLEAN.get(data.get("checked"), "")
        result = [("İşaretli", mark), enabled]
    elif kind == "tablo":
        result = [("Satır sayısı", "" if data.get("rows") is None else str(data["rows"])), ("Metin", data.get("text", ""))]
    else:
        result = [("Metin", data.get("text", "")), enabled, *colors]
    return [(label, str(text)) for label, text in result if text not in {"", None}]
