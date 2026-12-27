import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

FACTS_JS = Path(__file__).with_name("site_facts.js")
HEADERS = "server", "x-powered-by", "x-aspnet-version", "x-aspnetmvc-version", "x-generator"
FRAMES, SUSPECTS, CANVAS = 12, 8, 25
COOKIES = (
    ("Java", r"^JSESSIONID"), ("PHP", r"^PHPSESSID$"), ("ASP.NET", r"^(?:ASP\.NET_SessionId|\.ASPXAUTH|\.AspNet\.)"), ("ASP.NET Core", r"^\.AspNetCore\."),
    ("ASP", r"^ASPSESSIONID"), ("Laravel (PHP)", r"^laravel_session$"), ("Django (Python)", r"^(?:csrftoken|django_language)$"), ("Node.js", r"^connect\.sid$"),
    ("ColdFusion", r"^CF(?:ID|TOKEN)$"), ("SAP", r"^(?:SAP_SESSIONID|MYSAPSSO2|sap-usercontext)"), ("Oracle", r"^(?:ORA_WWV|ADF_|OAMAuthn)"),
    ("Salesforce", r"^(?:sfdc-stream|BrowserId_sec)$"), ("ServiceNow", r"^glide_"), ("F5 BIG-IP", r"^(?:BIGipServer|TS01)"), ("Citrix NetScaler", r"^(?:NSC_|citrix_ns_id)"),
    ("Cloudflare", r"^(?:__cf_bm|cf_clearance)$"), ("Akamai", r"^(?:ak_bmsc|bm_sz|_abck)$"), ("Imperva", r"^(?:incap_ses|visid_incap|reese84)"),
    ("DataDome", r"^datadome$"), ("HUMAN", r"^_px\w*$"))
ENDINGS = ("ASP.NET", r"\.(?:aspx|ashx|axd|cshtml)$"), ("ASP", r"\.asp$"), ("PHP", r"\.php\d?$"), ("Java", r"\.(?:jsp|jspx|jsf|faces|do|action|xhtml)$"), ("ColdFusion", r"\.cfm$")
GUARDS = {"Cloudflare", "Akamai", "Imperva", "DataDome", "HUMAN"}


def brief(value, limit=120):
    return re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", str(value))).strip()[:limit]


def heard(response):
    headers = response.headers
    policy = headers.get("content-security-policy", "")
    return {"status": response.status, "headers": {name: brief(headers[name], 80) for name in HEADERS if headers.get(name)},
            "policy": sorted({part.split()[0] for part in policy.split(";") if part.split()}), "guard": ["Cloudflare"] if "cf-ray" in headers else []}


def servers(answer, cookies, url):
    path = urlsplit(url).path
    named = [name for name, pattern in COOKIES if any(re.search(pattern, cookie) for cookie in cookies)]
    ended = [name for name, pattern in ENDINGS if re.search(pattern, path, re.I)]
    return list({name.casefold(): name for name in (*answer.get("headers", {}).values(), *named, *ended, *answer.get("guard", ()))}.values())


def sealed(session):
    found = []
    for index in range(SUSPECTS):
        handle = session.send("Runtime.evaluate", {"expression": f"globalThis.__studioInspector?.suspects?.[{index}]"})["result"]
        if not handle.get("objectId"):
            break
        node = session.send("DOM.describeNode", {"objectId": handle["objectId"]})["node"]
        if any(root.get("shadowRootType") == "closed" for root in node.get("shadowRoots", ())):
            found.append(index)
    return found


def obstacles(facts, frames, scan):
    whole = [facts, *(frame["facts"] for frame in frames if frame.get("facts") and frame.get("shown"))]
    states = Counter(frame["state"] for frame in frames)
    guards = GUARDS.intersection(facts["server"])
    found, few = scan["found"], scan["found"] < 5
    canvas = max((item["canvas_share"] for item in whole), default=0)
    plugins = sorted({kind for item in whole for kind in item["plugins"]})
    missed = sum(item["missed"] for item in whole)
    elements, paper = sum(item["elements"] for item in whole), facts["type"] == "application/pdf" or any("pdf" in kind for kind in plugins)
    if paper and few:
        return [["pdf"]]
    listed = (
        (bool(scan.get("error")), "error", scan.get("error")),
        (facts["status"] >= 400, "status", facts["status"]),
        (bool(facts["captcha"]), "captcha", facts["captcha"]),
        (bool(guards) and (facts["status"] in {403, 429, 503} or few and elements < 60), "guard", ", ".join(sorted(guards))),
        (paper, "pdf"),
        (facts["state"] != "complete" or facts["busy"], "loading"),
        (few and elements < 25, "empty", elements),
        (facts["password"], "login"),
        (canvas >= CANVAS, "canvas", canvas),
        (bool(facts["closed"]), "closed", len(facts["closed"])),
        (any("pdf" not in kind for kind in plugins), "plugin", ", ".join(kind for kind in plugins if "pdf" not in kind)),
        (bool(facts["cover"]), "cover"),
        (scan["total"] > scan["limit"], "limit", scan["limit"], scan["total"]),
        (states["off"] > 0, "frames_off", states["off"]),
        (states["failed"] > 0, "frames_failed", states["failed"]),
        (states["blocked"] > 0, "frames_blocked", states["blocked"]),
        (scan["view"], "view"),
        (any(item["virtual"] for item in whole), "virtual"),
        (missed > 0, "missed", missed),
        (few and scan["hidden"] > found and not scan["include_hidden"], "hidden", scan["hidden"]))
    return [[code, *values] for wanted, code, *values in listed if wanted] or [["plain"]] * (not found and not scan["details"])


class SiteFacts:
    __slots__ = ("script", "answers", "seen")

    def __init__(self):
        self.script, self.answers, self.seen = FACTS_JS.read_text(encoding="utf-8"), {}, {}

    def clear(self):
        self.answers.clear()
        self.seen.clear()

    def watch(self, page):
        page.on("response", lambda response: self.hear(page, response))
        page.on("close", lambda _: (self.answers.pop(page, None), self.seen.pop(page, None)))

    def hear(self, page, response):
        try:
            if response.request.is_navigation_request() and response.frame == page.main_frame and not 300 <= response.status < 400:
                self.answers[page] = heard(response)
        except Exception:
            self.answers.pop(page, None)

    def due(self, page, url):
        former, now = self.seen.get(page), time.monotonic()
        if former and former[0] == url and (former[1] > 1 or now - former[2] < 4):
            return False
        self.seen[page] = (url, former[1] + 1 if former and former[0] == url else 0, now)
        return True

    def read(self, frame):
        try:
            return frame.evaluate(self.script)
        except Exception as exc:
            return {"problem": brief(str(exc).splitlines()[0])}

    def collect(self, page, tally, scan, web):
        started = time.monotonic()
        facts = self.read(page.main_frame)
        if "problem" in facts:
            return {"version": 1, "time": time.strftime("%Y-%m-%d %H:%M"), "obstacles": [["error", scan.get("error") or facts["problem"]]], "scan": scan}
        frames = []
        for frame in page.frames:
            if frame == page.main_frame:
                continue
            known = tally.get(frame) or {"state": "failed"}
            address = urlsplit(frame.url)
            row = {"host": address.netloc or address.scheme, "main": frame.parent_frame == page.main_frame, **known}
            if address.scheme == "chrome-error":
                row["state"] = "blocked"
            elif row["state"] == "ok" and len(frames) < FRAMES:
                inner = self.read(frame)
                row.update({"problem": inner["problem"]} if "problem" in inner else {"facts": inner, "shown": self.shown(frame)})
            frames.append(row)
        answer = self.answers.get(page, {})
        try:
            cookies = [cookie["name"] for cookie in web.context.cookies(page.url)] if page.url.startswith("http") else []
        except Exception:
            cookies = []
        facts["status"] = answer.get("status") or facts["status"]
        facts["server"] = servers(answer, cookies, page.url)
        facts["policy"] = answer.get("policy", [])
        facts["closed"] = self.closed(page, web, facts["closed"])
        technologies = {name: version for item in (*(row["facts"] for row in frames if row.get("facts")), facts) for name, version in item["technologies"]}
        facts["obstacles"] = obstacles(facts, frames, scan)
        facts["technologies"] = [[name, version] for name, version in technologies.items()]
        facts["frames"] = [{**row, **({"facts": {key: row["facts"][key] for key in ("elements", "canvas_share", "missed", "samples", "state")}} if row.get("facts") else {})}
                           for row in frames[:FRAMES * 2]]
        browser = getattr(web, "browser", None) or getattr(web.context, "browser", None)
        return {"version": 1, "time": time.strftime("%Y-%m-%d %H:%M"), **facts, "scan": scan, "browser": getattr(browser, "version", "") or "",
                "duration": round(scan["seconds"] + time.monotonic() - started, 2)}

    @staticmethod
    def shown(frame):
        try:
            box = frame.frame_element().bounding_box()
            return bool(box) and box["width"] > 40 and box["height"] > 40
        except Exception:
            return False

    @staticmethod
    def closed(page, web, suspects):
        if not suspects:
            return []
        try:
            session = web.context.new_cdp_session(page)
            try:
                return [suspects[index] for index in sealed(session)]
            finally:
                session.detach()
        except Exception:
            return []
