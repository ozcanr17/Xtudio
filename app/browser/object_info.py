from urllib.parse import urlsplit

from automation.listing import counted_text, counts, listed, told
from automation.operations import element_type
from app.language import tr

BOOLEAN = {True: tr("Evet"), False: tr("Hayır"), None: ""}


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
    enabled = (tr("Etkin"), BOOLEAN.get(data.get("enabled"), ""))
    colors = [(tr("Yazı rengi"), data.get("color", "")), (tr("Arka plan"), data.get("background", ""))]
    if data.get("secret"):
        value = tr("Gizli")
    else:
        value = data.get("value")
        value = tr("Boş") if value == "" else "" if value is None else str(value)
    options = data.get("options") or []
    if kind == "benzerler":
        items = data.get("list")
        result = [(tr("Şu an sayfada"), tr("{} tane", (entry.get("kin") or {}).get("count", 0) if items is None else len(items))),
                  (tr("Renklere göre"), counted_text(counts(items)) if items else ""), (tr("Yazıları"), listed(map(told, items)) if items else "")]
    elif media:
        state = tr("Bitti") if media["ended"] else tr("Duraklatıldı") if media["paused"] else tr("Oynatılıyor")
        result = [(tr("Oynatma"), state), (tr("Konum"), tr("{} / {} saniye", seconds(media['time']), seconds(media['duration']))),
                  (tr("Ses düzeyi"), f"%{round(media['volume'] * 100)}" + (tr(" · sessize alındı") if media["muted"] else "")),
                  (tr("Altyazı"), tr("Var") if media["tracks"] else tr("Yok"))]
    elif kind == "liste":
        chosen = [option["label"] for option in options if option.get("selected")]
        labels = [option["label"] for option in options]
        result = [(tr("Seçili değer"), ", ".join(chosen) or value),
                  (tr("Seçenekler"), ", ".join(labels[:12]) + (tr(" ve {} seçenek daha", len(labels) - 12) if len(labels) > 12 else "")),
                  (tr("Çoklu seçim"), BOOLEAN.get(data.get("multiple"), "")), enabled]
    elif kind in {"metin_alani", "kaydirici", "dosya"}:
        limits = " – ".join(str(data[key]) for key in ("minimum", "maximum") if data.get(key))
        result = [(tr("Değer"), value), (tr("İpucu metni"), data.get("placeholder", "")), (tr("Aralık"), limits), enabled,
                  (tr("Salt okunur"), BOOLEAN.get(data.get("readonly"), "")), colors[0]]
    elif kind == "baglanti":
        result = [(tr("Metin"), data.get("text", "")), (tr("Adres"), data.get("href", "")),
                  (tr("Yeni sekmede açılır"), BOOLEAN.get(data.get("new_tab"), "")), colors[0]]
    elif kind == "gorsel":
        natural = data.get("natural")
        result = [(tr("Açıklama"), data.get("alt") or tr("Yok")), (tr("Yüklendi"), BOOLEAN.get(data.get("loaded"), "")),
                  (tr("Biçim"), image_format(data.get("source", ""))), (tr("Özgün boyut"), tr("{} × {} px", natural[0], natural[1]) if natural else "")]
    elif kind in {"onay", "secenek"}:
        mark = tr("Kısmen") if data.get("indeterminate") else BOOLEAN.get(data.get("checked"), "")
        result = [(tr("İşaretli"), mark), enabled]
    elif kind == "tablo":
        result = [(tr("Satır sayısı"), "" if data.get("rows") is None else str(data["rows"])), (tr("Metin"), data.get("text", ""))]
    else:
        result = [(tr("Metin"), data.get("text", "")), enabled, *colors]
    return [(label, str(text)) for label, text in result if text not in {"", None}]
