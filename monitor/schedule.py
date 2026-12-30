"""Decide se un avvio automatico deve controllare davvero. GitHub salta o ritarda molti avvii:
se ne chiedono quattro all'ora e lavora solo il primo che arriva. Uso: python -m monitor.schedule [ultimo salvataggio]"""
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from . import config


def in_hours(now):
    """Dalle 8 alle 3 di notte, ora italiana (il controllo delle 3 vale fino alle 3:59)."""
    h = now.astimezone(ZoneInfo(config.TIMEZONE)).hour
    return h >= config.FIRST_HOUR or h <= config.LAST_HOUR


def due(now, last):
    """last: data ISO dell'ultimo archivio salvato, o stringa vuota."""
    if not in_hours(now):
        return False
    try:
        done = datetime.fromisoformat(last.strip().replace("Z", "+00:00"))
    except ValueError:
        return True
    hour = lambda d: d.astimezone(timezone.utc).strftime("%F %H")
    return hour(done) != hour(now)


if __name__ == "__main__":
    print("vai=" + ("si" if due(datetime.now(timezone.utc), sys.argv[1] if len(sys.argv) > 1 else "") else "no"))
