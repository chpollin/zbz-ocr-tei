"""Regression checks for the isolated Hersch editor return."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile

import pytest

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
