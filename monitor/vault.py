"""Archivio cifrato: AES-256-GCM, chiave ricavata dalla password con PBKDF2. Il telefono lo apre con WebCrypto."""
import base64
import gzip
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ROUNDS = 600_000


class WrongPassword(Exception):
    pass


def _key(password, salt, rounds):
    return PBKDF2HMAC(hashes.SHA256(), 32, salt, rounds).derive(password.encode())


def link_key(password):
    """Chiave ricavata dalla password: apre l'app dal link di Telegram senza che il link contenga la password."""
    return base64.urlsafe_b64encode(_key(password, b"radar-notizie-link", ROUNDS)).decode().rstrip("=")


def seal(data, password):
    salt, iv = os.urandom(16), os.urandom(12)
    body = AESGCM(_key(password, salt, ROUNDS)).encrypt(iv, gzip.compress(json.dumps(data, ensure_ascii=False).encode()), None)
    b = lambda x: base64.b64encode(x).decode()
    return json.dumps({"v": 1, "rounds": ROUNDS, "salt": b(salt), "iv": b(iv), "data": b(body)})


def unseal(text, password):
    box = json.loads(text)
    d = base64.b64decode
    try:
        raw = AESGCM(_key(password, d(box["salt"]), box["rounds"])).decrypt(d(box["iv"]), d(box["data"]), None)
    except InvalidTag:
        raise WrongPassword from None
    return json.loads(gzip.decompress(raw))
