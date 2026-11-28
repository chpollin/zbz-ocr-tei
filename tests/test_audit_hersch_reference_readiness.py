"""Exercise reference gating with the real selection and controlled input drift."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

from scripts.eval.audit_hersch_reference_readiness import audit, main

MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "knowledge/evidence/terra-wave-2026-11-28/hersch-bc-candidate-manifest.json"
)


def _write(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def inputs(tmp_path: Path) -> tuple[Path, Path, dict]:
    payload = json.loads(MANIFEST.read_bytes())
    artifact = tmp_path / "frozen-input"
    frozen = b"Stand"
    artifact.write_bytes(frozen)
    for page in payload["pages"]:
        source = page["source"]
        for file in (source["image"], source["pdf"], *page["baseline"].values()):
            file.update(
                path=artifact.name,
                sha256=hashlib.sha256(frozen).hexdigest(),
                bytes=len(frozen),
            )
    return _write(tmp_path / "manifest.json", payload), artifact, payload


def _label(page: dict, *, reviewed: bool = False) -> dict:
    return {
        "case_id": page["case_id"],
        "image_sha256": page["source"]["image"]["sha256"],
        "producer": "blind-reader",
        "source_only": True,
        "review": {"role": "editor", "identifier": "reviewer"} if reviewed else None,
        "regions": [
            {
                "id": "r1",
                "scope": "included",
                "bbox": [4, 4, 10, 9],
                "transcription": "",
            }
        ],
    }


def _references(manifest: Path, rows: list[dict]) -> Path:
    return _write(
        manifest.parent / "references.json",
        {
            "candidate_manifest_sha256": hashlib.sha256(
                manifest.read_bytes()
            ).hexdigest(),
            "pages": rows,
        },
    )


def test_reports_missing_references_and_exposure_from_frozen_selection(
    inputs: tuple[Path, Path, dict],
) -> None:
    manifest, artifact, _ = inputs
    report = audit(manifest, artifact.parent)
    assert not report["errors"]
    assert report["strata"]["B"]["eligible_scans"] == 4
    assert report["strata"]["B"]["missing_eligible_references"] == 4
    assert report["strata"]["C"]["candidate_documents"] == 1
    assert report["strata"]["C"]["eligible_scans"] == 0
    assert report["strata"]["C"]["exposure_excluded_scans"] == 2


def test_review_and_scope_are_distinct_from_document_eligibility(
    inputs: tuple[Path, Path, dict],
) -> None:
    manifest, artifact, payload = inputs
    pages = payload["pages"]
    refs = _references(
        manifest,
        [
            _label(pages[0]),
            _label(pages[1], reviewed=True),
            _label(pages[-1], reviewed=True),
        ],
    )
    report = audit(manifest, artifact.parent, refs)

    assert report["strata"]["B"]["provisional_eligible_references"] == 1
    assert report["strata"]["B"]["reviewed_eligible_scans_with_verified_inputs"] == 1
    assert report["strata"]["C"]["reviewed_eligible_scans_with_verified_inputs"] == 0
    assert report["pages"][1]["region_counts"]["empty_text_regions"] == 1
    assert report["pages"][-1]["exposure"] == "excluded"
    assert "transcription" not in json.dumps(report)


def test_rejects_invalid_region_and_reports_baseline_drift(
    inputs: tuple[Path, Path, dict],
) -> None:
    manifest, artifact, payload = inputs
    label = _label(payload["pages"][0], reviewed=True)
    label["regions"][0]["bbox"][3] = 100_000
    refs = _references(manifest, [label])
    artifact.write_bytes(b"Drift")

    report = audit(manifest, artifact.parent, refs)
    assert report["pages"][0]["inputs"]["delivered_tei"] == "changed"
    assert report["pages"][0]["reference_status"] == "invalid"
    assert {
        "case_id": label["case_id"],
        "input": "reference",
        "reason": "Region bounds do not fit the frozen image",
    } in report["errors"]
    assert report["strata"]["B"]["reviewed_eligible_scans_with_verified_inputs"] == 0


def test_rejects_label_file_bound_to_another_freeze(
    inputs: tuple[Path, Path, dict],
) -> None:
    manifest, artifact, _ = inputs
    refs = _references(manifest, [])
    manifest.write_bytes(manifest.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="different candidate freeze"):
        audit(manifest, artifact.parent, refs)


def test_cli_writes_report_and_signals_incomplete_reference(
    inputs: tuple[Path, Path, dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest, artifact, _ = inputs
    out = artifact.with_name("readiness.json")
    monkeypatch.setattr(
        "sys.argv",
        [
            "readiness",
            "--manifest",
            str(manifest),
            "--root",
            str(artifact.parent),
            "--out",
            str(out),
        ],
    )
    assert main() == 1
    assert json.loads(out.read_bytes())["strata"]["C"]["eligible_scans"] == 0

    concurrent = out.with_name("concurrent.json")
    monkeypatch.setattr("sys.argv", [*sys.argv[:-1], str(concurrent)])
    link = Path.hardlink_to

    def competing_write(path: Path, target: Path) -> None:
        path.write_bytes(b"existing result")
        link(path, target)

    monkeypatch.setattr(Path, "hardlink_to", competing_write)
    with pytest.raises(SystemExit) as collision:
        main()
    assert collision.value.code == 2
    assert concurrent.read_bytes() == b"existing result"


def test_complete_strata_need_resolved_scopes_even_after_review(
    inputs: tuple[Path, Path, dict],
) -> None:
    manifest, artifact, payload = inputs
    # Simulate a re-frozen cohort with independent C material.
    payload["exposure_screen"]["c_document_prior_evidence"]["document"] = (
        "outside-cohort"
    )
    for page in payload["pages"]:
        page["reference_status"] = "paired_candidate"
    _write(manifest, payload)
    labels = [_label(page, reviewed=True) for page in payload["pages"]]
    labels[0]["regions"].append(
        {"id": "r2", "scope": "unresolved", "bbox": None, "transcription": None}
    )
    report = audit(manifest, artifact.parent, _references(manifest, labels))

    assert not report["ready_for_pairing"]
    assert report["strata"]["B"]["reviewed_eligible_scans_with_resolved_scope"] == 3
    labels[0]["regions"].pop()
    assert audit(manifest, artifact.parent, _references(manifest, labels))[
        "ready_for_pairing"
    ]
