"""Un controllo: raccoglie, filtra, avvisa, salva. Uso: python -m monitor.main <archivio cifrato>"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, rules, sources, telegram, vault

FMT = "%Y-%m-%dT%H:%M:%SZ"


def in_hours(now):
    """Dalle 8 alle 3 di notte, ora italiana (il controllo delle 3 vale fino alle 3:59)."""
    h = now.astimezone(ZoneInfo(config.TIMEZONE)).hour
    return h >= config.FIRST_HOUR or h <= config.LAST_HOUR


def collect(env, since, now):
    jobs = [
        ("Finnhub", lambda: (sources.finnhub(env.get("FINNHUB_KEY"), since, now), "")),
        ("Notizie dal mondo", lambda: sources.world(since, now)),
        ("SEC", lambda: (sources.sec(env.get("SEC_EMAIL"), since, now), "")),
        ("NRC", lambda: sources.nrc(since, now)),
        ("Pentagono", lambda: sources.pentagon(since, now)),
    ]
    items, status = [], []
    for name, job in jobs:
        try:
            got, note = job()
            items += got
            status.append({"name": name, "ok": True, "note": note, "count": len(got)})
        except sources.SourceError as e:
            status.append({"name": name, "ok": False, "note": str(e), "count": 0})
        except Exception as e:      # una fonte rotta non deve fermare le altre
            status.append({"name": name, "ok": False, "note": f"errore {type(e).__name__}", "count": 0})
        s = status[-1]
        print(f"{name}: {'ok' if s['ok'] else 'ERRORE'}, {s['count']} trovate {s['note']}".rstrip())
    return items, status


def run(env, state, now, send=telegram.send, find_chat=telegram.find_chat):
    """Restituisce il nuovo archivio."""
    first = not state.get("checked")
    old_status = {s["name"]: s for s in state.get("sources", [])}
    # Si riparte dall'ultimo controllo con due ore di margine: le fonti pubblicano in ritardo.
    since = now - timedelta(hours=24) if first else max(rules.parse_time(state["checked"]) - timedelta(hours=2), now - timedelta(days=3))
    # Se una fonte era caduta, si recupera da quando funzionava.
    for s in old_status.values():
        if not s["ok"] and s.get("last_ok"):
            since = min(since, max(rules.parse_time(s["last_ok"]) - timedelta(hours=2), now - timedelta(days=2)))
    fetched, status = collect(env, since, now)
    stamp = now.strftime(FMT)
    for s in status:
        s["last_ok"] = stamp if s["ok"] else old_status.get(s["name"], {}).get("last_ok", "")
    items = rules.merge(state.get("items", []), fetched, now)

    todo = rules.alerts(items, now)
    token, app = env.get("TELEGRAM_TOKEN"), env.get("APP_LINK", "")
    chat, problem = env.get("TELEGRAM_CHAT_ID") or state.get("chat", ""), ""
    welcomed = state.get("welcomed", False)
    if token and not chat:
        chat, problem = find_chat(token)
    if not welcomed:
        # Finché il benvenuto non arriva, un solo messaggio, non una raffica di notizie vecchie.
        text = f"<b>Radar notizie è attivo.</b>\n\nHo raccolto {len(items)} notizie delle ultime 24 ore, {len(todo)} importanti. " \
               "Da ora ti scrivo solo per quelle importanti."
        text += f'\n\n<a href="{app}">Apri Radar notizie</a>' if app else ""
    else:
        text = telegram.compose(todo, app) if todo else ""
    if text:
        if token and chat:
            problem = send(token, chat, text)
        elif not token:
            problem = "manca TELEGRAM_TOKEN su GitHub"
        print("Telegram:", problem or "messaggio inviato")
        welcomed = welcomed or not problem
        if not problem:
            for i in todo:
                i["notified"] = True
    print(f"Archivio: {len(items)} notizie, {len(todo)} da notificare")
    return {"checked": stamp, "sources": status, "telegram": problem, "chat": chat, "welcomed": welcomed, "items": items}


def main(argv):
    env, now = dict(os.environ), datetime.now(timezone.utc)
    password = env.get("APP_PASSWORD", "")
    if len(password) < 12:
        print("Manca APP_PASSWORD, oppure ha meno di 12 caratteri. Correggila in Settings > Secrets and variables > Actions.")
        return 1
    if env.get("SCHEDULED") == "true" and not in_hours(now):
        print("Fuori orario (8-3): GitHub è partito in ritardo, salto questo controllo.")
        return 0
    key = vault.link_key(password)
    if env.get("APP_URL"):
        env["APP_LINK"] = f"{env['APP_URL']}#k={key}"
    path = Path(argv[1])
    state = {}
    if path.exists():
        for secret in (key, password):      # gli archivi più vecchi usavano la password
            try:
                state = vault.unseal(path.read_text(), secret)
                break
            except vault.WrongPassword:
                continue
        else:
            print("La password è cambiata: riparto con un archivio nuovo.")
    new = run(env, state, now)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(vault.seal(new, key))
    if not any(s["ok"] for s in new["sources"]):
        print("Nessuna fonte ha risposto.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
