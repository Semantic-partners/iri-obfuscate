import base64
import hashlib
import random
import string

import pytest

from conftest import load_vectors
from uri_obfuscate.hashing import HASH_RE, obfuscate

VECTORS = load_vectors()
SHOP = "https://example.org/ontology/shop#"
DATA = "https://example.org/data/shop/"


@pytest.mark.parametrize("case", VECTORS, ids=[c["name"] for c in VECTORS])
def test_vectors(case):
    assert obfuscate(case["input"], case["prefixes"]) == case["output"]


def test_output_shape():
    rng = random.Random(42)
    for _ in range(1000):
        ident = "".join(rng.choices(string.ascii_letters + string.digits + "-_", k=rng.randint(1, 30)))
        result = obfuscate(DATA + "thing/" + ident, [DATA])
        assert result is not None
        assert HASH_RE.match(result[len(DATA):])


def test_class_salts():
    assert obfuscate(DATA + "order/1", [DATA]) != obfuscate(DATA + "item/1", [DATA])


def test_known_digest():
    expected = SHOP + base64.b32encode(hashlib.sha256(b"\x00Order").digest()[:10]).decode().lower()
    assert obfuscate(SHOP + "Order", [SHOP]) == expected


def test_idempotent():
    for case in VECTORS:
        if case["output"] is not None:
            assert obfuscate(case["output"], case["prefixes"]) is None
