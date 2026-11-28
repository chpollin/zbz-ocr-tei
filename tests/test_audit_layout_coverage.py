"""Regression checks for the read-only layout coverage audit."""

import json
from pathlib import Path

import pytest

from scripts.eval.audit_layout_coverage import audit, score_aligned_pages


def test_hersch_positive_page() -> None:
    root = Path(__file__).resolve().parents[1]
    tei_dir, layout_dir = root / "output" / "tei_final", root / "output" / "layout"
    if not (tei_dir / "80_final.xml").is_file():
        pytest.skip("local Hersch delivery is not present")
    report = audit(tei_dir, layout_dir)
    case = next(
        row for row in report["pages"] if (row["doc"], row["page"]) == ("80", 3)
    )
    assert case["docling"]["status"] == "regions"
    assert case["gemini"]["status"] == "regions"


def test_missing_empty_and_malformed_outputs_are_distinct(tmp_path: Path) -> None:
    """Synthetic malformed data must never be mistaken for verified empty layout."""
    tei_dir, layout_dir = tmp_path / "tei", tmp_path / "layout"
    tei_dir.mkdir()
    (layout_dir / "80").mkdir(parents=True)
    (tei_dir / "80_final.xml").write_text(
        '<TEI><text><body><pb n="365"/></body></text></TEI>', encoding="utf-8"
    )
    (tei_dir / "80_manifest.json").write_text(
        json.dumps({"page_count": 2, "pages": {"2": {"class": "blank"}}}),
        encoding="utf-8",
    )
    (layout_dir / "80" / "80_p002_layout.json").write_text(
        json.dumps({"regions": []}), encoding="utf-8"
    )
    (layout_dir / "80" / "80_p001_layout_gemini.json").write_text(
        json.dumps(
            {"regions": [{"bbox": {"x_pct": 90, "y_pct": 0, "w_pct": 11, "h_pct": 8}}]}
        ),
        encoding="utf-8",
    )
    report = audit(tei_dir, layout_dir)
    assert report["engines"] == {
        "docling": {"missing": 1, "empty": 1},
        "gemini": {"invalid_rectangles": 1, "missing": 1},
    }
    assert report["counts"]["no_valid_regions_outside_manifest_blank"] == 1
    assert report["tei_page_count_disagreements"] == [
        {"doc": "80", "tei_spans": 1, "manifest_scans": 2}
    ]
    assert report["errors"][0]["invalid_region_positions"] == [1]


def _box(x: int) -> dict:
    return {"bbox": {"x_pct": x, "y_pct": 5, "w_pct": 10, "h_pct": 10}}


def test_reference_negative_control_has_reversal_missing_and_extra() -> None:
    """Reverse two known regions, shift them by one point, replace the third."""
    page = {
        "doc": "negative-control",
        "page": 1,
        "same_image_coordinates": True,
        "reference": [_box(0), _box(20), _box(40)],
        "prediction": [_box(21), _box(1), _box(60)],
    }
    report = score_aligned_pages({"pages": [page]})
    assert report["reference_recall"] == pytest.approx(2 / 3)
    assert report["prediction_precision"] == pytest.approx(2 / 3)
    assert report["mean_matched_iou"] == pytest.approx(9 / 11)
    assert report["reading_order_agreement"] == 0
    assert report["reading_order_pair_coverage"] == pytest.approx(1 / 3)
    assert report["counts"]["extra_regions"] == report["counts"]["missing_regions"] == 1

    page["same_image_coordinates"] = False
    with pytest.raises(ValueError, match="confirmed same_image_coordinates"):
        score_aligned_pages({"pages": [page]})
