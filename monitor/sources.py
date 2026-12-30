"""Le fonti. Ogni funzione restituisce una lista di notizie o solleva SourceError."""
import html
import json
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urljoin

from . import config
from .rules import domain, make_item, trusted

AGENT = "RadarNotizie/1.0 (uso personale; +https://github.com/KaosIsntDead/radar-notizie)"
MAX_BYTES = 25_000_000


class SourceError(Exception):
    """Messaggio breve e senza indirizzi: finisce nei registri pubblici."""


def get(url, headers=None, tries=2, wait=5, timeout=30):
    err = "errore"
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read(MAX_BYTES)
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (400, 401, 403, 404):
                break
        except Exception as e:      # rete, DNS, tempo scaduto
            err = type(e).__name__
        if n + 1 < tries:
            time.sleep(wait * (n + 1))
    raise SourceError(err)


def get_json(url, headers=None, **kw):
    raw = get(url, headers, **kw)
    try:
        return json.loads(raw.decode("utf-8", "replace"), strict=False)
    except ValueError:
        raise SourceError("risposta non leggibile") from None


def clean(text):
    return html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(text or ""))).strip()


def parse_date(text, default):
    text = (text or "").strip()
    try:
        d = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return default
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def rss(raw):
    if b"<!ENTITY" in raw[:5000]:
        raise SourceError("feed non valido")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise SourceError("feed non valido") from None
    return [{c.tag.split("}")[-1]: c for c in item} for item in root.iter("item")]


def text(node):
    return (node.text or "") if node is not None else ""


# ---------- Finnhub ----------

def finnhub(key, since, now):
    if not key:
        raise SourceError("manca la chiave")
    head, items = {"X-Finnhub-Token": key}, []

    def add(rows, ticker=None):
        if not isinstance(rows, list):
            raise SourceError("risposta non leggibile")
        for r in rows:
            when = datetime.fromtimestamp(r.get("datetime") or 0, timezone.utc)
            if when < since or not r.get("headline"):
                continue
            # L'indirizzo spesso è un rinvio di Finnhub: il nome della testata è in "source".
            src = r.get("source") or domain(r.get("url"))
            items.append(make_item(clean(r["headline"]), r.get("url"), when, src, dom=outlet(src, r.get("url")), summary=clean(r.get("summary"))))

    for t in config.COMPANIES:
        q = urlencode({"symbol": t, "from": f"{since:%Y-%m-%d}", "to": f"{now:%Y-%m-%d}"})
        add(get_json(f"https://finnhub.io/api/v1/company-news?{q}", head))
        time.sleep(1.1)
    add(get_json("https://finnhub.io/api/v1/news?category=general", head))
    return items


_NAMES = {"reuters": "reuters.com", "cnbc": "cnbc.com", "bloomberg": "bloomberg.com", "marketwatch": "marketwatch.com",
          "businesswire": "businesswire.com", "business wire": "businesswire.com", "pr newswire": "prnewswire.com",
          "globenewswire": "globenewswire.com", "wsj": "wsj.com", "yahoo": "finance.yahoo.com"}


def outlet(source, url):
    d = domain(url)
    return _NAMES.get((source or "").lower().strip()) or (d if d and "finnhub.io" not in d else (source or "sconosciuta").lower())


# ---------- GDELT, con Google News di riserva ----------

def queries():
    for t, c in config.COMPANIES.items():
        yield t, f'"{c["name"]}"' if " " in c["name"] else c["name"], f'"{c["name"]}"', 75
    for t, c in config.TOPICS.items():
        yield t, c["gdelt"], c["google"], 250


def gdelt_one(query, hours, limit, since, now):
    q = urlencode({"query": f"{query} sourcelang:english", "mode": "artlist", "format": "json",
                   "maxrecords": limit, "timespan": f"{hours}h", "sort": "hybridrel"})
    data = get_json(f"https://api.gdeltproject.org/api/v2/doc/doc?{q}", tries=2, wait=12)
    items = []
    for a in data.get("articles", []) if isinstance(data, dict) else []:
        try:
            when = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            when = now
        if when < since:
            continue
        title = re.sub(r"\s+([,.:;?!%’'])", r"\1", clean(a.get("title")))
        d = (a.get("domain") or domain(a.get("url"))).lower()
        items.append(make_item(title, a.get("url"), when, d, dom=d))
    return items


def google_one(query, hours, since, now):
    q = urlencode({"q": f"{query} when:{max(1, hours)}h", "hl": "en-US", "gl": "US", "ceid": "US:en"})
    items = []
    for i in rss(get(f"https://news.google.com/rss/search?{q}")):
        when, src = parse_date(text(i.get("pubDate")), now), i.get("source")
        if when < since:
            continue
        name = text(src)
        title = clean(text(i.get("title")))
        if name and title.endswith(f" - {name}"):
            title = title[: -len(name) - 3]
        items.append(make_item(title, text(i.get("link")).strip(), when, name, dom=domain(src.get("url")) if src is not None else name))
    return items


def world(since, now, pause=6):
    """Restituisce (notizie, avviso). Dopo due errori di fila GDELT si salta e si usa Google News."""
    hours = max(2, int((now - since).total_seconds() // 3600) + 1)
    items, failed, spare, last = [], 0, 0, ""
    for _, gq, nq, limit in queries():
        if failed < 2:
            try:
                items += gdelt_one(gq, hours, limit, since, now)
                failed = 0
                time.sleep(pause)
                continue
            except SourceError as e:
                failed, last = failed + 1, str(e)
        try:
            items += google_one(nq, hours, since, now)
            spare += 1
        except SourceError as e:
            raise SourceError(f"GDELT {last}, Google News {e}") from None
    return items, (f"GDELT non risponde ({last}): uso Google News" if spare else "")


# ---------- SEC EDGAR ----------

ITEMS_8K = {
    "1.01": "accordo importante", "1.02": "fine di un accordo", "1.03": "procedura fallimentare", "1.05": "incidente informatico",
    "2.01": "acquisizione o cessione", "2.02": "risultati finanziari", "2.03": "nuovo debito", "2.05": "ristrutturazione",
    "2.06": "svalutazione", "3.01": "avviso dalla borsa", "3.02": "emissione di azioni", "4.01": "cambio del revisore",
    "4.02": "bilanci da correggere", "5.01": "cambio di controllo", "5.02": "cambi ai vertici", "5.03": "modifica dello statuto",
    "5.07": "voto degli azionisti", "7.01": "comunicazione al mercato", "8.01": "altro evento rilevante",
}
MINOR_8K = {"5.03", "5.07", "9.01"}
FORMS = {
    "10-K": ("Bilancio annuale", "high"), "10-Q": ("Trimestrale", "high"), "4": ("Azioni dei dirigenti", "low"),
    "144": ("Azioni dei dirigenti", "low"), "S-3": ("Emissione di azioni", "medium"), "S-3ASR": ("Emissione di azioni", "medium"),
    "S-1": ("Emissione di azioni", "medium"), "424B5": ("Emissione di azioni", "high"), "SCHEDULE 13D": ("Grande azionista", "high"),
    "SC 13D": ("Grande azionista", "high"), "SCHEDULE 13G": ("Grande azionista", "medium"), "SC 13G": ("Grande azionista", "medium"),
    "DEF 14A": ("Assemblea", "low"), "S-4": ("Acquisizione", "high"), "425": ("Acquisizione", "high"), "NT 10-Q": ("Bilancio in ritardo", "high"),
    "NT 10-K": ("Bilancio in ritardo", "high"),
}


def sec_rows(ticker, data, since):
    c, r, items = config.COMPANIES[ticker], data["filings"]["recent"], []
    for n, form in enumerate(r["form"]):
        when = parse_date(r["acceptanceDateTime"][n], None)
        if when is None:
            continue
        if when < since:
            break
        base = form.removesuffix("/A")
        if base == "8-K":
            codes = [x.strip() for x in (r["items"][n] or "").split(",") if x.strip()]
            what = [ITEMS_8K[x] for x in codes if x in ITEMS_8K]
            kind, level = "Comunicazione SEC", "medium" if codes and set(codes) <= MINOR_8K else "high"
            title = f"{c['name']}, documento 8-K: {', '.join(what) or 'evento rilevante'}"
        elif base in FORMS:
            kind, level = FORMS[base]
            title = f"{c['name']}, documento {form}: {kind.lower()}"
        else:
            continue
        acc = r["accessionNumber"][n]
        doc = (r.get("primaryDocument") or [""] * (n + 1))[n]
        folder = f"https://www.sec.gov/Archives/edgar/data/{c['cik']}/{acc.replace('-', '')}/"
        items.append(make_item(title, folder + (doc or f"{acc}-index.htm"), when, "SEC", dom="sec.gov", official=True, tags=[ticker], kind=kind, level=level))
    return items


def sec(email, since, now):
    if not email:
        raise SourceError("manca l'email di contatto")
    items = []
    for t, c in config.COMPANIES.items():
        data = get_json(f"https://data.sec.gov/submissions/CIK{c['cik']:010d}.json", {"User-Agent": f"RadarNotizie uso personale {email}"})
        try:
            items += sec_rows(t, data, since)
        except (KeyError, IndexError, TypeError, AttributeError):
            raise SourceError("formato cambiato") from None
        time.sleep(0.3)
    return items


# ---------- NRC ----------

def nrc_rows(raw, since, now):
    items = []
    for i in rss(raw):
        title, body = clean(text(i.get("title"))), clean(text(i.get("description")))
        when = parse_date(text(i.get("pubDate")), now)
        if not title or when < since:
            continue
        oklo = re.search(config.COMPANIES["OKLO"]["match"], f"{title} {body}", re.I)
        items.append(make_item(title, urljoin("https://www.nrc.gov/", text(i.get("link")).strip()), when, "NRC", dom="nrc.gov", summary=body,
                               official=True, tags=["OKLO", "NUC"] if oklo else ["NUC"],
                               kind="Autorità nucleare USA", level="high" if oklo else "medium"))
    return items


def nrc(since, now):
    try:
        return nrc_rows(get("https://www.nrc.gov/public-involve/rss?feed=news"), since, now), ""
    except SourceError as e:
        # Come per il Pentagono: se il sito rifiuta, si usano gli articoli che ne parlano.
        hours = max(2, int((now - since).total_seconds() // 3600) + 1)
        try:
            items = google_one('"Nuclear Regulatory Commission"', hours, since, now)
        except SourceError as g:
            raise SourceError(f"NRC {e}, Google News {g}") from None
        return items, f"il sito della NRC non risponde ({e}): uso Google News"


# ---------- Contratti del Pentagono ----------

def money(amount):
    if amount >= 1e9:
        n = f"{amount / 1e9:.1f}".replace(".", ",").removesuffix(",0")
        return f"{n} {'miliardo' if n == '1' else 'miliardi'} di dollari"
    n = f"{amount / 1e6:.0f}"
    return f"{n} {'milione' if n == '1' else 'milioni'} di dollari"


def contract_rows(page, url, when):
    """Un paragrafo per contratto: tiene solo quelli vinti da Lockheed Martin o Boeing."""
    items, seen = [], {}
    for p in re.findall(r"<p[^>]*>(.*?)</p>", page, re.S | re.I) or page.split("\n"):
        p = re.sub(r"\s+", " ", clean(p))
        for t in ("LMT", "BA"):
            # Il vincitore è sempre all'inizio; più avanti il nome può comparire come fornitore.
            if not re.search(config.COMPANIES[t]["match"], p[:200], re.I):
                continue
            m = re.search(r"\$(\d[\d,]{5,})", p)
            if not m:
                continue
            amount = int(m.group(1).replace(",", ""))
            level = "high" if amount >= config.CONTRACT_HIGH else "medium" if amount >= config.CONTRACT_MEDIUM else "low"
            seen[t] = seen.get(t, 0) + 1
            items.append(make_item(f"{config.COMPANIES[t]['name']}: contratto del Pentagono da {money(amount)}", f"{url}#{t}{seen[t]}", when,
                                   "Pentagono", dom="war.gov", summary=p, official=True, tags=[t], kind="Contratto", level=level))
    return items


def pentagon(since, now):
    try:
        rows = rss(get("https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=400&Site=945&max=10"))
        items = []
        for i in rows:
            when, url = parse_date(text(i.get("pubDate")), now), text(i.get("link")).strip()
            if when < since or not re.match(r"https://(www\.)?(war|defense)\.gov/", url):
                continue
            body = html.unescape(text(i.get("description")))
            found = contract_rows(body, url, when)
            items += found or contract_rows(get(url).decode("utf-8", "replace"), url, when)
        return items, ""
    except SourceError as e:
        # Il sito a volte rifiuta i programmi automatici: si ripiega sugli articoli che ne parlano.
        hours = max(2, int((now - since).total_seconds() // 3600) + 1)
        try:
            items = google_one('("Lockheed Martin" OR Boeing) contract awarded (Army OR Navy OR "Air Force" OR Pentagon)', hours, since, now)
        except SourceError as g:
            raise SourceError(f"Pentagono {e}, Google News {g}") from None
        return items, f"il sito del Pentagono non risponde ({e}): uso Google News"
