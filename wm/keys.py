"""Key generation, storage and the word-colour function from the spec.

The key is generated ONCE with `python -m wm keygen` and never regenerated:
choosing a key after looking at its scores would bias the results (4.2).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

DEFAULT_KEY_PATH = Path("secrets/watermark_key.hex")
KEY_BYTES = 32

GREEN = 1
RED = 0


def word_color(word: str, key: bytes) -> int:
    """Spec-provided colour function. `word` must already be normalized.

    Returns 1 (green) or 0 (red): the low bit of the last HMAC-SHA256 byte.
    """
    return hmac.digest(key, word.encode("utf-8"), "sha256")[-1] & 1


def generate_key(path: Path = DEFAULT_KEY_PATH) -> bytes:
    path = Path(path)
    if path.exists():
        raise FileExistsError(
            f"{path} already exists. The experiment must use ONE key; "
            "refusing to overwrite it."
        )
    key = secrets.token_bytes(KEY_BYTES)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key.hex() + "\n", encoding="ascii")
    try:
        path.chmod(0o600)
    except OSError:  # e.g. Windows
        pass
    return key


def load_key(path: Path = DEFAULT_KEY_PATH) -> bytes:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"No key at {path}. Run `python -m wm keygen` once first."
        )
    key = bytes.fromhex(path.read_text(encoding="ascii").strip())
    if len(key) != KEY_BYTES:
        raise ValueError(f"Key at {path} is {len(key)} bytes, expected {KEY_BYTES}")
    return key


def key_fingerprint(key: bytes) -> str:
    """Short public identifier for a key (safe to print and record)."""
    return hashlib.sha256(b"key-fingerprint:" + key).hexdigest()[:16]
