"""HF-APP-BATCH-02 handoff helpers (no Dropbox)."""

import json

from app.mfg import batch02


def test_batch02_handoff_digest_allowed():
    path = batch02._handoff_path()
    digest = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
    assert digest in batch02.HANDOFF_SHA256_ALLOWED


def test_batch02_has_twelve_products():
    handoff = json.loads(batch02._handoff_path().read_text(encoding="utf-8"))
    assert len(handoff["products"]) == len(batch02.BATCH02_PRODUCT_KEYS)


def test_rag_w_qrt_st_numeric_sizes():
    assert batch02.parse_sizes_field("6-16") == [str(i) for i in range(6, 17)]