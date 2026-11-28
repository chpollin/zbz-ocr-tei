"""Cover scan identity, duplicate observations and unresolved agreement."""

import hashlib
import json

import pytest

from scripts.eval.validate_terra_readings import evaluate


@pytest.fixture
def assignment(tmp_path):
    image = tmp_path / "161.jpg"
    image.write_bytes(b"test image identity")
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    manifest = tmp_path / "assignment.json"
    manifest.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case": "S01",
                        "project": "SZD",
                        "object_id": "o_szd.143",
                        "scan": 161,
                        "image_sha256": digest,
                        "source": image.name,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return (
        manifest,
        image,
        {
            "case": "S01",
            "image_sha256": digest,
            "status": "read",
            "layout": "table",
            "text": "Sprache",
            "region_order": ["table"],
            "uncertainties": [],
        },
    )


def observations(path, *items):
    path.write_text("".join(json.dumps(row) + "\n" for row in items), encoding="utf-8")
    return [path]


def test_agreement_and_uncertain_readings(assignment, tmp_path):
    manifest, _, row = assignment
    left = observations(tmp_path / "a.jsonl", dict(row, reader="a"))
    right = observations(tmp_path / "b.jsonl", dict(row, reader="b"))
    assert evaluate(manifest, left, right)["summary"] == {"agrees": 1}

    right = observations(
        tmp_path / "b.jsonl", dict(row, reader="b", uncertainties=["one glyph unclear"])
    )
    assert evaluate(manifest, left, right)["summary"] == {"review_required": 1}


def test_refuses_wrong_hash_and_duplicate_slots(assignment, tmp_path):
    manifest, image, row = assignment
    first = dict(row, reader="a")
    left = observations(tmp_path / "a.jsonl", first, first)
    right = observations(
        tmp_path / "b.jsonl", dict(row, reader="b", image_sha256="0" * 64)
    )
    report = evaluate(manifest, left, right)
    assert report["accepted_responses"] == {"a": 0, "b": 0}
    assert report["summary"] == {"incomplete": 1}
    assert {error["reason"] for error in report["errors"]} == {
        "Duplicate response for case",
        "Wrong reader or image hash",
        "No unique valid response",
    }
    image.write_bytes(b"moved")
    with pytest.raises(ValueError, match="absent or changed"):
        evaluate(manifest, left, right)
