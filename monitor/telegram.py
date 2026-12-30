"""Messaggi Telegram."""
import html
import json
import urllib.error
import urllib.request

from . import config

NAMES = {**{t: t for t in config.COMPANIES}, **{t: c["name"] for t, c in config.TOPICS.items()}}


def compose(items, app_url=""):
    """Testo del messaggio e notizie incluse. Resta sotto il limite di 4096 caratteri di Telegram."""
    head = "<b>1 notizia importante</b>" if len(items) == 1 else f"<b>{len(items)} notizie importanti</b>"
    parts, used = [head], []
    for i in items[: config.MAX_ALERTS]:
        e = lambda s: html.escape(s, quote=True)
        title = i["title"] if len(i["title"]) <= 180 else i["title"][:177] + "..."
        extra = f", {len(i['domains'])} siti" if len(i["domains"]) > 1 else ""
        link = f'<a href="{e(i["url"])}">{e(title)}</a>' if len(i["url"]) < 600 else e(title)
        block = f"<b>{e(', '.join(NAMES[t] for t in i['tags']))}</b>: {e(i['kind'])}\n{link}\n{e(i['source'])}{extra}"
        if len("\n\n".join([*parts, block])) > 3700:
            break
        parts.append(block)
        used.append(i)
    left = len(items) - len(used)
    if left:
        parts.append(f"Altre {left} nell'app." if left > 1 else "Un'altra nell'app.")
    if app_url:
        parts.append(f'<a href="{html.escape(app_url, quote=True)}">Apri Radar notizie</a>')
    return "\n\n".join(parts)


def send(token, chat, text):
    """Restituisce '' se inviato, altrimenti il motivo (mai l'indirizzo, che contiene la chiave)."""
    body = json.dumps({"chat_id": chat, "text": text, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
        return ""
    except urllib.error.HTTPError as e:
        hint = {400: "chat ID sbagliato, o non hai ancora scritto al bot", 401: "token sbagliato", 403: "hai bloccato il bot", 404: "token sbagliato"}
        return f"HTTP {e.code}: {hint.get(e.code, 'riprovo al prossimo controllo')}"
    except Exception as e:
        return type(e).__name__


def find_chat(token):
    """Trova la chat di chi ha scritto al bot. Restituisce (chat id, problema)."""
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=30) as r:
            updates = json.load(r).get("result", [])
    except urllib.error.HTTPError as e:
        return "", "token sbagliato" if e.code in (401, 404) else f"HTTP {e.code}"
    except Exception as e:
        return "", type(e).__name__
    chats = {str(u["message"]["chat"]["id"]) for u in updates if u.get("message", {}).get("chat", {}).get("type") == "private"}
    if not chats:
        return "", "scrivi un messaggio al tuo bot, poi aspetta il prossimo controllo"
    if len(chats) > 1:      # non si sceglie a caso a chi mandare le notizie
        return "", "più persone hanno scritto al bot: inserisci TELEGRAM_CHAT_ID su GitHub"
    return chats.pop(), ""
