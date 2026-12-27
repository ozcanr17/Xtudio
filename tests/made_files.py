import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
LINK = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def pdf(path, *lines):
    drawn = b"BT /F1 12 Tf 50 750 Td 16 TL " + b" ".join(b"(" + line.encode("cp1252") + b") Tj T*" for line in lines) + b" ET"
    parts = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
             b"<< /Length %d >>\nstream\n%s\nendstream" % (len(drawn), drawn), b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    body, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(body))
        body += b"%d 0 obj\n%s\nendobj\n" % (number, part)
    table = b"xref\n0 %d\n0000000000 65535 f \n" % (len(parts) + 1) + b"".join(b"%010d 00000 n \n" % place for place in places)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body + table + b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(parts) + 1, len(body)))
    return path


def workbook(path, rows, shared=(), forms=(), hidden=False, start=""):
    sheets = [("Sayfa1", "visible", rows)]
    if hidden:
        sheets.insert(0, ("Gizli", "hidden", '<row r="1"><c r="A1" t="inlineStr"><is><t>Gizli</t></is></c></row>'))
    own = "".join(f'<numFmt numFmtId="{170 + place}" formatCode="{escape(form, {chr(34): "&quot;"})}"/>' for place, form in enumerate(forms))
    styles = "".join(f'<xf numFmtId="{number}"/>' for number in (0, 14, *(170 + place for place in range(len(forms)))))
    listed = "".join(f'<sheet name="{name}" sheetId="{place}" state="{state}" r:id="r{place}"/>' for place, (name, state, _) in enumerate(sheets, 1))
    linked = "".join(f'<Relationship Id="r{place}" Type="{LINK}/worksheet" Target="worksheets/sheet{place}.xml"/>' for place in range(1, len(sheets) + 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("xl/workbook.xml", f'{HEAD}<workbook {MAIN} xmlns:r="{LINK}">{start}<sheets>{listed}</sheets></workbook>')
        book.writestr("xl/_rels/workbook.xml.rels", f'{HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{linked}</Relationships>')
        book.writestr("xl/styles.xml", f'{HEAD}<styleSheet {MAIN}><numFmts>{own}</numFmts><cellXfs>{styles}</cellXfs></styleSheet>')
        if shared:
            book.writestr("xl/sharedStrings.xml", f'{HEAD}<sst {MAIN}>{"".join(shared)}</sst>')
        for place, (_, _, body) in enumerate(sheets, 1):
            book.writestr(f"xl/worksheets/sheet{place}.xml", f'{HEAD}<worksheet {MAIN}><sheetData>{body}</sheetData></worksheet>')
    return path


def people(path):
    words = [f"<si><t>{word}</t></si>" for word in ("Tam Ad", "Yaş", "Ayşe", "Can")]
    return workbook(path, '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                          '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>30</v></c></row><row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>40</v></c></row>', words)


class Service(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, data, kind="application/json; charset=utf-8"):
        body = data.encode("utf-8") if isinstance(data, str) else json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/siparis"):
            return self.reply(200, {"id": 42, "durum": "Hazırlanıyor", "tutar": 1249.5, "odendi": False, "urunler": [{"ad": "Kupa"}, {"ad": "Çanta"}], "access_token": "gizli-anahtar-1"})
        if self.path == "/gizli":
            told = self.headers.get("Authorization")
            return self.reply(200, {"kim": "Ayşe"}) if told == "Bearer anahtar-99" else self.reply(401, {"hata": "Giriş gerekli"})
        if self.path == "/basliklar":
            return self.reply(200, dict(self.headers))
        if self.path == "/kodlama":
            return self.reply(200, "Çay", "text/plain; charset=bilinmeyen-42")
        if self.path.startswith("/tasindi?"):
            self.send_response(302)
            self.send_header("Location", self.path.partition("?")[2])
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if self.path == "/duz":
            return self.reply(200, "Merhaba dünya", "text/plain; charset=utf-8")
        self.reply(404, {"hata": "Kayıt yok"})

    def answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
        self.reply(201 if self.command == "POST" else 200, {"yontem": self.command, "tur": self.headers.get("Content-Type"), "gelen": json.loads(body) if body.startswith("{") else body})

    do_POST = do_PUT = do_PATCH = do_DELETE = answer


def service():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
