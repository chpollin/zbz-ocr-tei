"""Regression checks for the isolated Hersch editor return."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile

import pytest

from scripts.tei import tei_editor_return
from scripts.tei.tei_editor_return import ROOT, stage_return
from tests.conftest import delivery_header, tei_doc

FACSIMILE = (
    '<surface xml:id="facs_1" ulx="0" uly="0" lrx="10" lry="10">'
    '<graphic url="100_p001.png"/></surface>'
)
BODY = (
    '<div type="article"><pb facs="#facs_1" n="1"/>'
    '<p facs="#legacy">Source <persName>Example</persName></p></div>'
)


@pytest.fixture
def paths(tmp_path: Path) -> tuple[Path, Path, str]:
    expected = tmp_path / "output/entity_preview/100_final.xml"
    expected.parent.mkdir(parents=True)
    schema = tmp_path / "data/schema/zbz_hersch.rng"
    schema.parent.mkdir(parents=True)
    copyfile(ROOT / "data/schema/zbz_hersch.rng", schema)
    expected.write_text(
        tei_doc(
            BODY,
            header=delivery_header().replace(">9999<", ">100<"),
            facsimile=FACSIMILE,
            root_attrs='type="naegeli"',
        ),
        encoding="utf-8",
    )
    working = tmp_path / "exported.tei.xml"
    working.write_text(
        expected.read_text(encoding="utf-8").replace("Source ", "Edited "),
        encoding="utf-8",
    )
    return expected, working, hashlib.sha256(expected.read_bytes()).hexdigest()


def test_stage_retry_and_existing_conflict(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    source, working, digest = paths
    target, created = stage_return(tmp_path, "100", working, digest, "technical-test")
    assert created
    stored = target / "returned.tei.xml"
    assert stored.read_bytes() == working.read_bytes()
    receipt = json.loads((target / "receipt.json").read_bytes())
    assert receipt["editorial_status"] == "not-assessed"
    assert receipt["inherited_unresolved_facs"] == [
        {"page": "#facs_1", "element": "p", "target": "#legacy", "count": 1}
    ]
    assert stage_return(tmp_path, "100", working, digest, "technical-test") == (
        target,
        False,
    )
    original = stored.read_bytes()
    working.write_bytes(working.read_bytes().replace(b"Edited ", b"Different "))
    with pytest.raises(ValueError, match="Conflicting or incomplete return"):
        stage_return(tmp_path, "100", working, digest, "technical-test")
    assert stored.read_bytes() == original
    handoff, handoff_created = stage_return(
        tmp_path, "100", working, digest, "editorial-handoff"
    )
    assert handoff_created and handoff != target
    assert hashlib.sha256(source.read_bytes()).hexdigest() == digest


@pytest.mark.parametrize(
    ("before", "after", "error"),
    [
        (b"Edited ", b"Source ", "no byte changes"),
        (b">100</idno>", b">101</idno>", "docID 100"),
        (b"#legacy", b"#new-dangling", "adds unresolved @facs"),
        (
            b'<pb facs="#facs_1" n="1"/>',
            b'<pb facs="#facs_1" n="2"/>',
            "ordered page anchors",
        ),
        (b"<persName>", b'<persName resp="#unknown">', "Invalid @resp"),
        (b"<persName>", b'<persName xml:id="facs_1">', "already defined"),
        (b"unverifiziert", b"verifiziert", "changes the recorded workflow status"),
        (
            b"<persName>Example</persName>",
            b"<bogus>Example</bogus>",
            "fails zbz_hersch.rng",
        ),
    ],
)
def test_rejects_invalid_return(
    paths: tuple[Path, Path, str],
    tmp_path: Path,
    before: bytes,
    after: bytes,
    error: str,
) -> None:
    _, working, digest = paths
    working.write_bytes(working.read_bytes().replace(before, after))
    with pytest.raises(ValueError, match=error):
        stage_return(tmp_path, "100", working, digest, "technical-test")
    assert not (tmp_path / "output/tei_editor_returns").exists()


def test_rejects_source_drift(paths: tuple[Path, Path, str], tmp_path: Path) -> None:
    source, working, digest = paths
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="imported source SHA-256"):
        stage_return(tmp_path, "100", working, digest, "technical-test")


def test_simultaneous_identical_returns(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    _, working, digest = paths
    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [
            workers.submit(
                stage_return, tmp_path, "100", working, digest, "technical-test"
            )
            for _ in range(2)
        ]
    results = [future.result() for future in futures]
    assert len({target for target, _ in results}) == 1
    assert sorted(created for _, created in results) == [False, True]


ROLE = (
    '<respStmt xml:id="resp-tool"><resp>OCR correction proposal</resp>'
    "<orgName>Technical role</orgName></respStmt>"
)
EVENT = (
    '<change xml:id="proposal" who="#resp-tool" facs="#facs_1" '
    'status="proposed">Correct text</change>'
)


def _with_provenance(xml: bytes) -> bytes:
    return (
        xml.replace(b"</titleStmt>", ROLE.encode() + b"</titleStmt>")
        .replace(b"</revisionDesc>", EVENT.encode() + b"</revisionDesc>")
        .replace(b"<persName>", b'<persName change="#proposal">')
    )


def test_delivery_baseline_is_version_bound(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    preview, working, digest = paths
    baseline = tmp_path / "output/tei_final/100_final.xml"
    baseline.parent.mkdir()
    original = preview.read_bytes()
    baseline.write_bytes(original)
    working.write_bytes(_with_provenance(working.read_bytes()))

    target, created = stage_return(
        tmp_path, "100", working, digest, "technical-test", baseline="delivery"
    )
    assert created
    assert target == (
        tmp_path / "output/tei_editor_returns/technical-test/delivery/100" / digest
    )
    receipt = json.loads((target / "receipt.json").read_bytes())
    assert receipt["source"] == {
        "path": "output/tei_final/100_final.xml",
        "sha256": digest,
        "baseline": "delivery",
    }
    assert receipt["provenance"] == {
        "added_events": ["#proposal"],
        "inherited_unresolved_pointers": [],
    }
    assert receipt["editorial_status"] == "not-assessed"
    assert (target / "returned.tei.xml").read_bytes() == working.read_bytes()
    assert stage_return(
        tmp_path, "100", working, digest, "technical-test", baseline="delivery"
    ) == (target, False)
    assert baseline.read_bytes() == preview.read_bytes() == original

    # A later delivery version has its own slot. The preceding staged result stays recorded.
    baseline.write_bytes(working.read_bytes())
    working.write_bytes(working.read_bytes().replace(b"Edited ", b"Second edit "))
    later_digest = hashlib.sha256(baseline.read_bytes()).hexdigest()
    later, created = stage_return(
        tmp_path, "100", working, later_digest, "technical-test", baseline="delivery"
    )
    assert created and later != target and later.name == later_digest
    assert (target / "receipt.json").is_file()


@pytest.mark.parametrize(
    ("before", "after", "attribute"),
    [
        (b'change="#proposal"', b'change="#absent"', "change"),
        (b'change="#proposal"', b'change="#resp-tool"', "change"),
        (b'who="#resp-tool"', b'who="#facs_1"', "who"),
        (b'who="#resp-tool"', b'who="#absent"', "who"),
        (b' who="#resp-tool"', b"", "who"),
        (b'facs="#facs_1" status=', b'facs="#absent" status=', "facs"),
        (b'status="proposed"', b'corresp="#facs_1" status="proposed"', "corresp"),
        (b'status="proposed"', b'source="#absent" status="proposed"', "source"),
    ],
)
def test_rejects_unresolved_or_wrong_kind_provenance(
    paths: tuple[Path, Path, str],
    tmp_path: Path,
    before: bytes,
    after: bytes,
    attribute: str,
) -> None:
    _, working, digest = paths
    candidate = _with_provenance(working.read_bytes())
    assert before in candidate
    working.write_bytes(candidate.replace(before, after, 1))
    with pytest.raises(ValueError, match=f"@{attribute}"):
        stage_return(tmp_path, "100", working, digest, "technical-test")
    assert not (tmp_path / "output/tei_editor_returns").exists()


def test_inherited_provenance_problem_is_recorded_and_event_is_immutable(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    baseline, working, _ = paths
    xml = _with_provenance(baseline.read_bytes()).replace(
        b'change="#proposal"', b'change="#unresolved"'
    )
    baseline.write_bytes(xml)
    digest = hashlib.sha256(xml).hexdigest()
    edited = xml.replace(b"Source ", b"Edited ")
    working.write_bytes(edited.replace(b"Correct text</change>", b"New story</change>"))
    with pytest.raises(
        ValueError, match="changes an existing identified revision event"
    ):
        stage_return(tmp_path, "100", working, digest, "technical-test")

    working.write_bytes(edited)
    destination, created = stage_return(
        tmp_path, "100", working, digest, "technical-test"
    )
    assert created
    receipt = json.loads((destination / "receipt.json").read_bytes())
    assert receipt["provenance"] == {
        "added_events": [],
        "inherited_unresolved_pointers": [
            {
                "attribute": "change",
                "page": "#facs_1",
                "element": "persName",
                "target": "#unresolved",
                "count": 1,
            }
        ],
    }


def test_retry_rejects_tampered_staged_xml(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    _, working, digest = paths
    target, _ = stage_return(tmp_path, "100", working, digest, "technical-test")
    (target / "returned.tei.xml").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Conflicting or incomplete return"):
        stage_return(tmp_path, "100", working, digest, "technical-test")


def test_relative_evidence_survives_staging_without_name_collision(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    _, working, digest = paths
    candidate = _with_provenance(working.read_bytes()).replace(
        b'status="proposed"', b'source="receipt.json" status="proposed"'
    )
    working.write_bytes(candidate)
    evidence = working.with_name("receipt.json")
    proof = b'{"kind": "facsimile-comparison"}'
    evidence.write_bytes(proof)
    with pytest.raises(ValueError, match="linked revision evidence"):
        stage_return(tmp_path, "100", working, digest, "technical-test")
    target, created = stage_return(
        tmp_path, "100", working, digest, "technical-test", evidence_paths=(evidence,)
    )
    assert created
    assert (target / "receipt.json").read_bytes() == proof
    assert (target / "returned.tei.xml").read_bytes() == candidate
    staged = json.loads((target / "staging-receipt.json").read_bytes())
    assert staged["evidence"] == [
        {"path": "receipt.json", "sha256": hashlib.sha256(proof).hexdigest()}
    ]
    assert stage_return(
        tmp_path, "100", working, digest, "technical-test", evidence_paths=(evidence,)
    ) == (target, False)
    (target / "receipt.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Conflicting or incomplete return"):
        stage_return(
            tmp_path,
            "100",
            working,
            digest,
            "technical-test",
            evidence_paths=(evidence,),
        )


def test_relative_evidence_cannot_escape_its_working_copy_directory(
    paths: tuple[Path, Path, str], tmp_path: Path
) -> None:
    _, working, digest = paths
    working.write_bytes(
        _with_provenance(working.read_bytes()).replace(
            b'status="proposed"', b'source="../receipt.json" status="proposed"'
        )
    )
    with pytest.raises(ValueError, match="adjacent JSON"):
        stage_return(tmp_path, "100", working, digest, "technical-test")


def test_batch_attempts_every_case_and_fails_on_partial_result(
    paths: tuple[Path, Path, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, working, digest = paths
    candidate = {
        "doc_id": "100",
        "working_copy": working.name,
        "source_sha256": digest,
        "purpose": "technical-test",
    }
    manifest = tmp_path / "batch.json"
    manifest.write_text(
        json.dumps(
            {"returns": [candidate | {"source_sha256": "0" * 64}, candidate, candidate]}
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(tei_editor_return, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["tei_editor_return", "--manifest", str(manifest)])
    assert tei_editor_return.main() == 1
    report = json.loads(capsys.readouterr().out)
    assert [item["status"] for item in report["cases"]] == [
        "blocked",
        "staged",
        "reused",
    ]
    assert {k: report[k] for k in ("total", "staged", "reused", "blocked")} == {
        "total": 3,
        "staged": 1,
        "reused": 1,
        "blocked": 1,
    }
    assert "imported source SHA-256" in report["cases"][0]["error"]
