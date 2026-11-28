"""Regression checks for source coverage and deterministic control selection."""

import pytest

from scripts.eval.audit_corpus_readiness import _controls, _verified_snapshot
from scripts.eval.audit_delivery import fingerprint


def test_snapshot_rejects_removed_added_or_modified_outputs(tmp_path):
    output = tmp_path / "100_final.xml"
    snapshot = {"state": "missing"}
    _verified_snapshot(output, snapshot)
    output.write_bytes(b"original")
    with pytest.raises(ValueError, match="Snapshot differs"):
        _verified_snapshot(output, snapshot)
    snapshot = {"sha256": fingerprint(output)}
    _verified_snapshot(output, snapshot)
    output.write_bytes(b"edited")
    with pytest.raises(ValueError, match="Snapshot differs"):
        _verified_snapshot(output, snapshot)
    output.unlink()
    with pytest.raises(ValueError, match="Snapshot differs"):
        _verified_snapshot(output, snapshot)


def test_controls_are_stable_and_skip_flagged_documents_and_pages():
    inventory = {
        "100": {
            "flags": [],
            "layout_type": "A",
            "scans": [
                {"scan": 1, "flags": ["no_physical_delivery_anchor"]},
                {"scan": 2, "flags": []},
            ],
        },
        "810": {
            "flags": ["delivery_relation_findings"],
            "layout_type": "A",
            "scans": [
                {"scan": 6, "flags": []},
            ],
        },
        "930": {
            "flags": [],
            "layout_type": "B",
            "scans": [
                {"scan": 2, "flags": []},
                {"scan": 3, "flags": []},
            ],
        },
    }
    sample = _controls(inventory, per_layout=1)
    assert sample == _controls(dict(reversed(tuple(inventory.items()))), per_layout=1)
    assert [(row["layout_type"], row["document"]) for row in sample] == [
        ("A", "100"),
        ("B", "930"),
    ]
    assert sample[0]["scan"] == 2
    assert all(row["state"] == "reference_pending" for row in sample)
