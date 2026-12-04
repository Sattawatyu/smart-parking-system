"""API keys typed into Settings, kept outside the database.

Keys are not stored in parking.db, because the database is copied into every backup. They go to
``data/secrets.json`` instead. On Windows each key is encrypted with DPAPI (CryptProtectData), so the
file only decrypts for the same Windows user on the same PC. On other systems the file is made readable
by the owner only.
"""
import base64
import ctypes
import json
import os
import sys
from pathlib import Path

from . import db


def _path():
    return Path(db.DB_PATH).parent / "secrets.json"


if sys.platform == "win32":
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _dpapi(data, encrypt):
        src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
        out = _Blob()
        crypt32 = ctypes.windll.crypt32
        fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
        ok = fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out))   # 0x1 = UI forbidden
        if not ok:
            raise OSError("DPAPI failed")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def _seal(text):
        return "dpapi:" + base64.b64encode(_dpapi(text.encode(), True)).decode()

    def _open(value):
        if value.startswith("dpapi:"):
            return _dpapi(base64.b64decode(value[6:]), False).decode()
        return value
else:
    def _seal(text):
        return "plain:" + text

    def _open(value):
        return value[6:] if value.startswith("plain:") else value


def _read():
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(data):
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(p, 0o600)


def save_key(provider, key):
    data = _read()
    data[provider] = _seal(key.strip())
    _write(data)


def load_key(provider):
    """The saved key for a provider, or None (also when it cannot be decrypted, e.g. another Windows user)."""
    value = _read().get(provider)
    if not value:
        return None
    try:
        return _open(value) or None
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def delete_key(provider):
    data = _read()
    if data.pop(provider, None) is not None:
        _write(data)


def mask(key):
    return f"{key[:4]}…{key[-4:]}" if key and len(key) > 12 else "••••"
