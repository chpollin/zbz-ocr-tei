"""Negative controls for the delivery audit on a real historical TEI."""

from pathlib import Path

import pytest
from lxml import etree

from scripts.config import TEI_NS, TEI_SCHEMA_PATH
from scripts.eval.audit_delivery import compare_text, inspect

SAMPLE = Path(__file__).resolve().parents[1] / "docs/data/pages/1620/1620_final.xml"


@pytest.mark.requires_mirror
def test_schema_and_source_fidelity_answer_different_questions(tmp_path: Path) -> None:
    schema = etree.RelaxNG(etree.parse(str(TEI_SCHEMA_PATH)))
    baseline = inspect(SAMPLE, schema, set())
    assert baseline["schema_valid"]
    tree = etree.parse(str(SAMPLE))
    paragraph = tree.find(f".//{{{TEI_NS}}}body//{{{TEI_NS}}}p")
    assert paragraph is not None
    paragraph.text = "Invented reading."
    copy = tmp_path / "changed.xml"
    tree.write(str(copy), encoding="utf-8")
    changed = inspect(copy, schema, set())
    assert changed["schema_valid"] and compare_text(baseline, changed) is False
    paragraph.tag = f"{{{TEI_NS}}}unknownElement"
    tree.write(str(copy), encoding="utf-8")
    assert inspect(copy, schema, set())["schema_valid"] is False
    copy.write_text("<broken>", encoding="utf-8")
    assert inspect(copy, schema, set())["state"] == "malformed"
    assert compare_text(baseline, inspect(tmp_path / "absent", schema, set())) is None


@pytest.mark.parametrize("missing", ["schema", "engine"])
def test_validator_requires_schema_and_engine(
    missing: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from scripts.tei import tei_validator

    if missing == "schema":
        monkeypatch.setattr(tei_validator, "TEI_SCHEMA_PATH", tmp_path / "missing.rng")
    else:
        monkeypatch.setattr(tei_validator, "HAS_LXML", False)
    result = tei_validator.validate_tei_file(SAMPLE)
    assert result["valid"] is False
    assert result["schema_errors"] == 1


def test_preview_marks_keep_source_text_but_must_resolve(tmp_path: Path) -> None:
    schema = etree.RelaxNG(etree.parse(str(TEI_SCHEMA_PATH)))
    directory = SAMPLE.parent
    preview = directory / "1620_entity_p5.xml"
    tree = etree.parse(str(preview))
    marks = tree.xpath("//*[@ref='GND:1389909646']")
    assert len(marks) == 1
    marks[0].set("resp", "#nonexistent-reviewer")
    candidate = tmp_path / "preview.xml"
    tree.write(str(candidate), encoding="utf-8")
    result = inspect(candidate, schema, set())
    assert any(item["ref"] == "GND:1389909646" for item in result["outside_register"])
    assert any(
        item["resp"] == "#nonexistent-reviewer" for item in result["unresolved_resp"]
    )
