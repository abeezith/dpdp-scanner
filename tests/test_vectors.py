"""Shared test vectors (E13, S13.4): the extension's JS tests run the same file."""
import json
import os

from dpdp_scanner.detectors import detect

VEC = json.load(open(os.path.join(os.path.dirname(__file__), "vectors", "pii_vectors.json"), encoding="utf-8"))


def test_shared_vectors():
    bad = [(v["input"], v["expect"], sorted({m.pii_type for m in detect(v["input"])}))
           for v in VEC["vectors"] if sorted({m.pii_type for m in detect(v["input"])}) != v["expect"]]
    assert not bad, bad
