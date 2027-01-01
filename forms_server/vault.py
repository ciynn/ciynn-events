"""
Encryption for everything the form server stores.

- Records (form answers, member accounts and profiles, exclusives) are sealed with AES-256-GCM. Each one is bound to
  its row ("user:<id>", "form", ...), so a sealed value can't be moved to another row without failing to open.
- Emails and usernames are looked up by a keyed hash (HMAC-SHA256), so the database holds no readable address.
- Passwords are kept only as scrypt hashes (salted, memory-hard); they can't be decrypted, only checked.

The keys live in ~/.config/ciynn-forms/keys.json (mode 600), outside the data folder: a copy of data/ (or of the
backup disk) is unreadable without them. The server only reads the key file; create it once with
    python3 admin.py init-keys
and keep a copy somewhere safe and offline (a password manager): without it the data can't be recovered.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

KEYFILE = Path(os.environ.get("CIYNN_KEYFILE", str(Path.home() / ".config" / "ciynn-forms" / "keys.json")))
PREFIX = "v1."                      # room to rotate keys later


def init_keys() -> bool:
    """Create the key file if there isn't one. Returns True if it was created."""
    if KEYFILE.exists():
        return False
    KEYFILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(KEYFILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"enc": secrets.token_hex(32), "idx": secrets.token_hex(32)}, f)
    return True


_aead = _idx = None


def load_keys():
    """Reads the key file (once). Stops with a clear message if it doesn't exist."""
    global _aead, _idx
    if _aead is None:
        if not KEYFILE.exists():
            raise SystemExit(f"No encryption keys at {KEYFILE}: run  python3 admin.py init-keys  first.")
        keys = json.loads(KEYFILE.read_text())
        _aead, _idx = AESGCM(bytes.fromhex(keys["enc"])), bytes.fromhex(keys["idx"])


def seal_bytes(data: bytes, purpose: str) -> bytes:
    load_keys()
    nonce = os.urandom(12)
    return nonce + _aead.encrypt(nonce, data, purpose.encode())


def open_bytes(blob: bytes, purpose: str) -> bytes:
    load_keys()
    return _aead.decrypt(blob[:12], blob[12:], purpose.encode())


def seal(obj, purpose: str) -> str:
    """Any JSON-able value -> an encrypted text token."""
    return PREFIX + base64.b64encode(seal_bytes(json.dumps(obj, ensure_ascii=False).encode(), purpose)).decode()


def unseal(token: str, purpose: str):
    if not token.startswith(PREFIX):
        raise ValueError("unknown format")
    return json.loads(open_bytes(base64.b64decode(token[len(PREFIX):]), purpose))


def index(kind: str, value: str) -> str:
    """A keyed, one-way hash for looking things up (emails, usernames), case-insensitive."""
    load_keys()
    return hmac.new(_idx, f"{kind}:{value.strip().lower()}".encode(), hashlib.sha256).hexdigest()


def token_hash(token: str) -> str:
    """Session and reset tokens are stored only as hashes: a stolen database can't be used to sign in."""
    return hashlib.sha256(token.encode()).hexdigest()


SCRYPT = dict(n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${h.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, h = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=64 * 1024 * 1024, dklen=len(h) // 2)
        return hmac.compare_digest(got.hex(), h)
    except Exception:
        return False


DUMMY_HASH = hash_password(secrets.token_hex(8))    # checked against when no account matches, so timing gives nothing away
