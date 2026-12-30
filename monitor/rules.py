"""Regole: a chi riguarda una notizia, quanto conta, se è un doppione."""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from . import config

LEVELS = {"low": 0, "medium": 1, "high": 2}
I = re.IGNORECASE

# Articoli di commento: raramente contengono un fatto nuovo.
OPINION = re.compile(
    r"\b(\d+|two|three|five|best|top) (reasons?|stocks?|things)\b|\bstocks? to (buy|watch|own)\b|\bshould you (buy|sell|invest)\b|"
    r"\bis it (time|too late)\b|\b(buy|sell) (now|or sell|or hold)\b|\bbetter buy\b|\bmotley fool\b|\bzacks\b|\bprice prediction\b|"
    r"\bhere'?s (why|what|how)\b|\bwhat (you need|to know|to expect)\b|\bif you('d| had)? invested\b|\bwhere will\b|\bvs\.? ", I)

COMPANY_RULES = [  # (etichetta, livello, espressione, solo per)
    ("Autorizzazione nucleare", "high", r"\b(NRC|nuclear regulatory|licen[cs](e|ing)|permit|approv\w+|application)\b", {"OKLO"}),
    ("Sicurezza dei voli", "high", r"\b(crash\w*|grounded|grounding|emergency landing|FAA|NTSB|airworthiness|door plug|recalls?)\b", {"BA"}),
    ("Sicurezza dei dati", "high", r"\b(data breach|hack(ed|ers?)|breach|outage|ransomware)\b", {"CRM"}),
    ("Conti", "high", r"\b(earnings|quarterly results|q[1-4] (results|revenue|profit|loss)|(raises|cuts|lowers|lifts|reaffirms) .{0,30}(guidance|forecast|outlook)|"
                      r"profit warning|(posts|reports) .{0,30}(loss|profit|revenue))\b", None),
    ("Acquisizione", "high", r"\b(acquir\w+|acquisition|merger|takeover|buyout|to buy|divest\w*|spin-?off)\b", None),
    ("Vertici", "high", r"\b(CEO|CFO|chief executive|chief financial officer|chairman)\b.{0,60}\b(resign\w*|steps? down|depart\w*|named|appoint\w*|replac\w*|"
                        r"oust\w*|fired|retir\w*)\b|\b(names|appoints)\b.{0,40}\b(CEO|CFO|chief executive)\b", None),
    ("Indagine o causa", "high", r"\b(investigat\w+|probe|lawsuit|sues?|sued|indict\w*|subpoena|fraud|settle(s|ment)?|fined|antitrust|DOJ)\b", None),
    ("Sciopero o tagli", "high", r"\b(layoffs?|job cuts|cut(s|ting)? .{0,20}jobs|workers? strike|strike (vote|deadline)|walkout|union (vote|rejects|contract))\b", None),
    ("Contratto", "high", r"(\$ ?\d[\d.,]* ?(billion|bn|b)\b.{0,80}\b(contract|deal|order|award|agreement)|\b(contract|deal|order|award|agreement)\b.{0,80}\$ ?\d[\d.,]* ?(billion|bn|b)\b)", None),
    ("Emissione di azioni", "high", r"\b(share|stock|equity|convertible|secondary) (offering|sale)\b|\bat-the-market\b", None),
    ("Contratto", "medium", r"\b(contracts?|awarded|awards|wins?|orders?|partnership|partners with|deal|agreement)\b", None),
    ("Analisti", "medium", r"\b(upgrad\w+|downgrad\w+|price target|initiates? coverage|analyst)\b", None),
    ("Prodotto", "medium", r"\b(launch\w*|unveil\w*|deliver\w*|first flight|test flight|F-35|PAC-3|737|787|777X?|starliner|agentforce|aurora|powerhouse)\b", None),
    ("Movimento in borsa", "medium", r"\b(shares?|stock) .{0,30}\b(jump\w*|surg\w*|soar\w*|plung\w*|tumbl\w*|sink\w*|slump\w*|fall\w*|drop\w*|rall\w*)\b", None),
]

TOPIC_RULES = {
    "WAR": [
        ("Escalation", "high", r"\b(declares? war|state of war|invad\w+|invasion|nuclear (strike|weapon|test|threat)|article 5|mobili[sz]ation|"
                               r"(missiles?|air ?strikes?|drones?).{0,50}\b(kill\w*|hits?|struck|strikes?))\b"),
        ("Tregua", "high", r"\b(cease-?fire|truce|peace (deal|agreement|talks|plan))\b"),
        ("Difesa", "medium", r"\b(sanctions?|arms (sale|deal)|defen[cs]e (budget|spending)|troops|pentagon|NATO|missiles?|air ?strikes?)\b"),
    ],
    "AI": [
        ("Regole sull'AI", "high", r"\b(bans?|export (controls?|curbs?|ban)|executive order|antitrust|AI act|regulat\w+ (approv|ban|crack)\w*)\b"),
        ("Affari AI", "high", r"\$ ?\d[\d.,]* ?(billion|bn|trillion|tn)\b|\b(acquires?|acquisition|merger|IPO)\b"),
        ("Nuovo modello", "medium", r"\b(launch\w*|releas\w+|unveil\w*|introduc\w+|new model|debuts?)\b"),
        ("AI", "medium", r"\b(chips?|data cent(er|re)s?|lawsuit|sues?|partnership|deal)\b"),
    ],
    "NUC": [
        ("Autorizzazione nucleare", "high", r"\b(NRC|nuclear regulatory|regulators?)\b.{0,80}\b(approv\w+|licen[cs]\w+|permit\w*|reject\w*|den(y|ies|ied)|rule\w*)\b|"
                                            r"\b(approv\w+|grants?|issues?)\b.{0,60}\b(licen[cs]e|construction permit)\b"),
        ("Incidente nucleare", "high", r"\b(meltdown|radiation leak|nuclear (accident|incident|emergency))\b"),
        ("Politica nucleare", "high", r"\bexecutive order\b|\$ ?\d[\d.,]* ?(billion|bn)\b"),
        ("Nucleare", "medium", r"\b(restart|construction|deal|agreement|uranium|HALEU|fuel|SMRs?|small modular)\b"),
    ],
}


def _compile():
    comp = [(k, lv, re.compile(rx, I), only) for k, lv, rx, only in COMPANY_RULES]
    top = {t: [(k, lv, re.compile(rx, I)) for k, lv, rx in rs] for t, rs in TOPIC_RULES.items()}
    return comp, top


_COMPANY, _TOPIC = _compile()
_CMATCH = {t: re.compile(c["match"], I) for t, c in config.COMPANIES.items()}
_TMATCH = {t: (re.compile(c["match"], I), re.compile(c["exclude"], I)) for t, c in config.TOPICS.items()}


def domain(url):
    host = (urlsplit(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def trusted(dom):
    return any(dom == d or dom.endswith("." + d) for d in config.TRUSTED)


def make_item(title, url, published, source, dom=None, summary="", official=False, tags=(), kind="", level="low"):
    title = re.sub(r"\s+", " ", title or "").strip()
    return {
        "id": hashlib.sha256(f"{url}|{title}".encode()).hexdigest()[:16],
        "title": title[:300],
        "summary": re.sub(r"\s+", " ", summary or "").strip()[:320],
        "url": url if re.match(r"https?://", url or "") else "",
        "published": published.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": (source or "")[:60],
        "domains": [dom or domain(url)],
        "tags": list(tags), "kind": kind, "level": level, "official": official,
    }


def tag(item):
    """Assegna aziende e temi leggendo il titolo; il riassunto vale solo per le aziende."""
    title, tags = item["title"], set(item["tags"])
    tags |= {t for t, rx in _CMATCH.items() if rx.search(title)}
    for t, (rx, no) in _TMATCH.items():
        if rx.search(title) and not no.search(title):
            tags.add(t)
    if not tags & set(config.COMPANIES):
        in_summary = {t for t, rx in _CMATCH.items() if rx.search(item["summary"])}
        if in_summary:
            tags |= in_summary
            item["mention_only"] = True
    order = [*config.COMPANIES, *config.TOPICS]
    item["tags"] = sorted(tags, key=order.index)
    return item


def score(item):
    """Importanza e motivo. I documenti ufficiali arrivano già valutati dalla fonte."""
    if item["official"] and item["kind"]:
        return item
    title, companies = item["title"], [t for t in item["tags"] if t in config.COMPANIES]
    best = (-1, "", "low")

    def consider(kind, level):
        nonlocal best
        if LEVELS[level] > best[0]:
            best = (LEVELS[level], kind, level)

    if companies and not item.get("mention_only"):
        for kind, level, rx, only in _COMPANY:
            if rx.search(title) and (only is None or only & set(companies)):
                consider(kind, level)
    many = len(set(item["domains"]))
    for t in item["tags"]:
        for kind, level, rx in _TOPIC.get(t, []):
            if rx.search(title):
                # Sui temi generali "alta" richiede conferma da più siti.
                consider(kind, "medium" if level == "high" and many < 3 and not item["official"] else level)
    if OPINION.search(title):
        best = (0, "Commento", "low")
    elif item.get("mention_only") and best[0] > 1:
        best = (1, best[1], "medium")
    item["kind"], item["level"] = best[1] or "Notizia", best[2]
    return item


def keep(item):
    if not item["tags"] or not item["url"]:
        return False
    if item["official"] or set(item["tags"]) & set(config.COMPANIES):
        return True
    return any(trusted(d) for d in item["domains"]) or len(set(item["domains"])) >= 3


_STOP = set("a an the of to in on for and or as at by with from after over its his her their is are was be has have will says said say new "
            "us u s it that this amid into up out more than".split())


def words(title):
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in _STOP}


def same_story(a, b):
    if a["official"] or b["official"]:
        return a["id"] == b["id"]
    if a["url"] == b["url"]:
        return True
    wa, wb = a.setdefault("_w", words(a["title"])), b.setdefault("_w", words(b["title"]))
    if len(wa) < 3 or len(wb) < 3:
        return wa == wb
    # Numeri diversi, storie diverse ("Q2 results" e "Q3 results").
    na, nb = {w for w in wa if any(c.isdigit() for c in w)}, {w for w in wb if any(c.isdigit() for c in w)}
    if na and nb and not na & nb:
        return False
    return len(wa & wb) / len(wa | wb) >= 0.55


def parse_time(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def merge(old_items, fetched, now):
    """Unisce le notizie nuove all'archivio. Restituisce l'archivio aggiornato, dalla più recente."""
    limit = now - timedelta(days=config.KEEP_DAYS)
    store = [i for i in old_items if parse_time(i["published"]) >= limit]
    fresh = []
    for item in fetched:
        when = parse_time(item["published"])
        if when < limit:
            continue
        if when > now:      # orologi sbagliati nelle fonti
            item["published"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        tag(item)
        twin = next((s for s in [*store, *fresh]
                     if same_story(s, item) and abs(parse_time(s["published"]) - parse_time(item["published"])) <= timedelta(hours=48)), None)
        if twin is None:
            item.update(found=now.strftime("%Y-%m-%dT%H:%M:%SZ"), notified=False)
            fresh.append(item)
            continue
        twin["domains"] = sorted(set(twin["domains"]) | set(item["domains"]))[:40]
        twin["tags"] = sorted(set(twin["tags"]) | set(item["tags"]), key=[*config.COMPANIES, *config.TOPICS].index)
        if not item.get("mention_only"):
            twin.pop("mention_only", None)
        twin["summary"] = twin["summary"] or item["summary"]
        # Se c'è, si mostra la versione della testata più affidabile.
        if not twin["official"] and trusted(domain(item["url"])) and not trusted(domain(twin["url"])):
            twin.update(title=item["title"], url=item["url"], source=item["source"])
            twin.pop("_w", None)
    out = [score(i) for i in [*store, *fresh]]
    out = [i for i in out if keep(i)]
    for i in out:
        i.pop("_w", None)
    out.sort(key=lambda i: i["published"], reverse=True)
    if len(out) > config.MAX_ITEMS:     # si sacrificano prima le meno importanti
        chosen = sorted(out, key=lambda i: (LEVELS[i["level"]], i["published"]), reverse=True)[:config.MAX_ITEMS]
        out = sorted(chosen, key=lambda i: i["published"], reverse=True)
    return out


def alerts(items, now):
    """Notizie importanti non ancora notificate, le più rilevanti prima."""
    recent = now - timedelta(hours=36)
    todo = [i for i in items if i["level"] == "high" and not i.get("notified") and parse_time(i["published"]) >= recent]
    return sorted(todo, key=lambda i: (i["official"], bool(set(i["tags"]) & set(config.COMPANIES)), len(i["domains"]), i["published"]), reverse=True)
