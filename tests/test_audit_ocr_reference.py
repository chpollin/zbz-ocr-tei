"""Regression tests for page binding and the scope denominator."""

from pathlib import Path

from scripts.eval.audit_ocr_reference import _document

PAGE = """<PcGts><Page imageFilename="000{scan}_p00{scan}.jpg">
<ReadingOrder><OrderedGroup><RegionRefIndexed index="0" regionRef="b"/>
<RegionRefIndexed index="1" regionRef="a"/></OrderedGroup></ReadingOrder>
<TextRegion id="a"><TextLine><TextEquiv><Unicode>{second}</Unicode></TextEquiv></TextLine></TextRegion>
<TextRegion id="b"><TextLine><TextEquiv><Unicode>{first}</Unicode></TextEquiv></TextLine></TextRegion>
</Page></PcGts>"""


def test_document_compares_only_matching_scans_without_trimming(tmp_path: Path) -> None:
    source = tmp_path / "source"
    page_dir = source / "transkribus_page_xml" / "30" / "page"
    page_dir.mkdir(parents=True)
    ocr = tmp_path / "ocr"
    ocr.mkdir()
    for number in (2, 3, 4):
        (page_dir / f"000{number}_p00{number}.xml").write_text(
            PAGE.format(scan=number, first="one", second="two"), encoding="utf-8"
        )
    (ocr / "30_p2.md").write_text("one two extra", encoding="utf-8")
    (ocr / "30_p10.md").write_text("unrelated", encoding="utf-8")
    (ocr / "30_p4.md").write_text("", encoding="utf-8")

    result = _document("30", source, ocr, tmp_path)

    assert result["ocr_pages"] == [2, 4, 10]
    assert result["ocr_pages_without_export"] == [10]
    assert [row["status"] for row in result["pages"]] == [
        "compared",
        "missing_ocr_page",
        "compared",
    ]
    assert result["compared_reference_chars"] == 14
    assert result["edits"] == 13


def test_document_does_not_choose_between_duplicate_reference_pages(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    page_dir = source / "transkribus_page_xml" / "30" / "page"
    page_dir.mkdir(parents=True)
    ocr = tmp_path / "ocr"
    ocr.mkdir()
    for name in ("0002_p002", "0003_p002"):
        (page_dir / f"{name}.xml").write_text(
            PAGE.format(scan=2, first="one", second="two").replace("0002_p002", name),
            encoding="utf-8",
        )
    dated = "0001_30_00001-20250227_151326"
    (page_dir / f"{dated}.xml").write_text(
        PAGE.format(scan=1, first="one", second="two").replace("0001_p001", dated),
        encoding="utf-8",
    )
    for page in (1, 2):
        (ocr / f"30_p{page}.md").write_text("one two", encoding="utf-8")

    result = _document("30", source, ocr, tmp_path)

    assert [row["status"] for row in result["pages"]] == [
        "compared",
        "ambiguous_reference_scan",
    ]
    assert result["compared_pages"] == 1
    assert result["pagewise_scope_inclusive_cer"] == 0
