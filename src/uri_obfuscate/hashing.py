"""The hash scheme. This is the one standard every implementation must match.

For an IRI and a list of namespace prefixes:

1. Take the longest listed prefix the IRI starts with. No match: unchanged.
2. The rest of the IRI is the suffix. An empty suffix (a bare namespace) or a
   suffix that already looks like a hash is left unchanged.
3. Split the suffix at its first "/" or "#": the part before is the class,
   the part after is the id. Without a separator the class is empty.
4. Hash the UTF-8 bytes of class + "\\0" + id with SHA-256.
5. Keep the first 80 bits (10 bytes) and write them as lowercase base32:
   exactly 16 characters, no padding.
6. The new IRI is prefix + those 16 characters.
"""

from __future__ import annotations

import base64
import hashlib
import re
from typing import Sequence

HASH_RE = re.compile(r"^[a-z2-7]{16}\Z")  # 80 bits in base32


def is_hash_shaped(local: str) -> bool:
    """True when a local name already looks like an obfuscated one."""
    return bool(HASH_RE.match(local))


def hash_local(hash_input: str) -> str:
    """Hash a string into the 16-character local name."""
    digest = hashlib.sha256(hash_input.encode("utf-8")).digest()
    return base64.b32encode(digest[:10]).decode("ascii").lower()


def match_prefix(iri: str, prefixes: Sequence[str]) -> str | None:
    """The longest prefix the IRI starts with, or None."""
    best = None
    for prefix in prefixes:
        if iri.startswith(prefix) and (best is None or len(prefix) > len(best)):
            best = prefix
    return best


def split_suffix(suffix: str) -> tuple[str, str]:
    """Split a suffix into (class, id) at its first "/" or "#"."""
    positions = [i for i in (suffix.find("/"), suffix.find("#")) if i >= 0]
    if not positions:
        return "", suffix
    cut = min(positions)
    return suffix[:cut], suffix[cut + 1 :]


def obfuscate(iri: str, prefixes: Sequence[str]) -> str | None:
    """Return the obfuscated IRI, or None when the IRI is not rewritten."""
    prefix = match_prefix(iri, prefixes)
    if prefix is None:
        return None
    suffix = iri[len(prefix) :]
    if not suffix or is_hash_shaped(suffix):
        return None
    klass, ident = split_suffix(suffix)
    return prefix + hash_local(klass + "\0" + ident)
