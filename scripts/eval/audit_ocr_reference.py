"""Audit the saved OCR stream against the historical Transkribus PAGE exports.

Run from the repository root: python -m scripts.eval.audit_ocr_reference
PAGE image IDs fix the scan order before any text comparison. Measure all
available reference text on matched scans without trimming OCR to the reference.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch
from xml.etree import ElementTree as ET

from rapidfuzz.distance import Levenshtein

with patch.dict(os.environ, {"PYTHON_DOTENV_DISABLED": "1"}):
    from scripts.eval.evaluate_ocr import normalize_for_comparison

ROOT = Path(__file__).resolve().parents[2]
PAGE_SUFFIX = re.compile(r"_p(\d+)$")
DATED_EXPORT = re.compile(r"(\d+)_\d+_(\d+)-\d+_\d+$")
SCOPE = "Full export transcription versus full saved OCR on matching scans. Selective reference transcription can produce insertions unrelated to recognition."


def _page_number(path: Path) -> int:
    match = PAGE_SUFFIX.search(path.stem)
    if match is not None:
        return int(match.group(1))
    dated = DATED_EXPORT.fullmatch(path.stem)
    if dated is not None and int(dated.group(1)) == int(dated.group(2)):
        return int(dated.group(2))
    raise ValueError(f"No unambiguous scan number in {path.name}")


def _unicode(element: ET.Element) -> str:
    alternatives = element.findall("{*}TextEquiv")
    if not alternatives:
        return ""
    primary = min(alternatives, key=lambda variant: int(variant.get("index", "0")))
    return primary.findtext("{*}Unicode", default="")


def _transcription(path: Path) -> tuple[str, str]:
    page = ET.parse(path).find("{*}Page")
    if page is None:
        raise ValueError("Missing PAGE Page element")
    image = Path(page.get("imageFilename", ""))
    if image.stem != path.stem or _page_number(image) != _page_number(path):
        raise ValueError("PAGE image scan number differs from export filename")
    regions = page.findall("{*}TextRegion")
    reading_order = page.findall("{*}ReadingOrder//{*}RegionRefIndexed")
    ordered = [
        ref.get("regionRef")
        for ref in sorted(reading_order, key=lambda ref: int(ref.get("index", "-1")))
    ]
    region_ids = [region.get("id") for region in regions]
    if len(ordered) != len(set(ordered)):
        raise ValueError("Duplicate PAGE region IDs in reading order")
    positions = {region_id: index for index, region_id in enumerate(ordered)}
    regions.sort(key=lambda region: positions.get(region.get("id"), len(positions)))
    order_complete = all(region_id in positions for region_id in region_ids)
    order_source = (
        "explicit_regions" if order_complete else "partial_or_xml_region_order"
    )
    parts = []
    for region in regions:
        lines = [_unicode(line) for line in region.findall("{*}TextLine")]
        parts.append(" ".join(lines) if any(lines) else _unicode(region))
    if sum(bool(part.strip()) for part in parts) <= 1:
        order_source = "at_most_one_transcribed_region"
    return normalize_for_comparison(" ".join(parts)), order_source


def _index_pages(paths: list[Path]) -> dict[int, Path]:
    pages = {}
    for path in paths:
        page = _page_number(path)
        if page in pages:
            raise ValueError(
                f"Duplicate scan index {page}: {pages[page].name}, {path.name}"
            )
        pages[page] = path
    return pages


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _document(doc: str, source: Path, ocr: Path, root: Path) -> dict:
    references = {}
    for path in sorted((source / "transkribus_page_xml" / doc / "page").glob("*.xml")):
        references.setdefault(_page_number(path), []).append(path)
    hypotheses = _index_pages(list(ocr.glob(f"{doc}_p*.md")))
    rows = []
    for number, ref_files in sorted(references.items()):
        row = {"scan_page": number}
        rows.append(row)
        if len(ref_files) != 1:
            row.update(
                status="ambiguous_reference_scan",
                references=[str(path.relative_to(root)) for path in ref_files],
            )
            continue
        ref_file = ref_files[0]
        row.update(
            reference=str(ref_file.relative_to(root)),
            reference_sha256=_digest(ref_file),
        )
        try:
            reference, row["reference_order"] = _transcription(ref_file)
        except (ET.ParseError, ValueError) as exc:
            row.update(status="invalid_page_xml", error=str(exc))
            continue
        if not reference:
            row["status"] = "empty_reference"
            continue
        row["reference_chars"] = len(reference)
        if row["reference_order"] == "partial_or_xml_region_order":
            row["status"] = "uncertain_reference_reading_order"
            continue
        hypothesis_file = hypotheses.get(number)
        if hypothesis_file is None:
            row["status"] = "missing_ocr_page"
            continue
        hypothesis = normalize_for_comparison(
            hypothesis_file.read_text(encoding="utf-8")
        )
        row.update(
            status="compared",
            ocr=str(hypothesis_file.relative_to(root)),
            ocr_sha256=_digest(hypothesis_file),
            ocr_chars=len(hypothesis),
            edits=Levenshtein.distance(reference, hypothesis),
        )

    compared = [row for row in rows if row["status"] == "compared"]
    reference_chars = sum(row["reference_chars"] for row in compared)
    edits = sum(row["edits"] for row in compared)
    return {
        "document": doc,
        "ocr_pages": sorted(hypotheses),
        "reference_export_pages": sorted(references),
        "ocr_pages_without_export": sorted(hypotheses.keys() - references.keys()),
        "compared_pages": len(compared),
        "compared_reference_chars": reference_chars,
        "compared_ocr_chars": sum(row["ocr_chars"] for row in compared),
        "edits": edits,
        "pagewise_scope_inclusive_cer": edits / reference_chars
        if reference_chars
        else None,
        "status": "compared" if compared else "no_comparable_pages",
        "pages": rows,
    }


def audit(root: Path, ocr: Path) -> dict:
    """Report the corpus denominator, historical reference variants and scan-wise comparisons."""
    source = root / "data" / "source"
    page_root = source / "transkribus_page_xml"
    tei_root = source / "reference_tei"
    for path in (page_root, tei_root, ocr):
        if not path.is_dir():
            raise FileNotFoundError(f"Required input directory missing: {path}")
    catalog = json.loads(
        (root / "docs" / "data" / "catalog.json").read_text(encoding="utf-8")
    )
    corpus_ids = {str(row["id"]) for row in catalog["documents"]}
    export_ids = {
        path.name
        for path in page_root.iterdir()
        if path.is_dir() and path.name.isdecimal()
    }
    tei_ids = {path.stem for path in tei_root.glob("*.xml") if path.stem.isdecimal()}
    documents = []
    errors = []
    for doc in sorted(export_ids | tei_ids, key=int):
        try:
            result = _document(doc, source, ocr, root)
            if doc not in export_ids:
                tei = tei_root / f"{doc}.xml"
                result["historical_tei_without_page_export"] = str(
                    tei.relative_to(root)
                )
                try:
                    ET.parse(tei)
                except ET.ParseError as exc:
                    result["historical_tei_parse_error"] = str(exc)
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append({"document": doc, "error": str(exc)})
            continue
        documents.append(result)

    chars = sum(doc["compared_reference_chars"] for doc in documents)
    edits = sum(doc["edits"] for doc in documents)
    return {
        "scope": SCOPE,
        "reference_status": "Historical ZBZ Transkribus exports. The project used this reference family during development. No independent holdout is established.",
        "ocr_stream": str(ocr.relative_to(root)),
        "page_binding": "Document ID and numeric scan suffix. Competing exports for the same scan and uncertain reference region order are excluded. Scan identity has not been independently reviewed against facsimile.",
        "corpus_catalog_documents": len(corpus_ids),
        "corpus_catalog_scan_pages": sum(
            row["page_count"] for row in catalog["documents"]
        ),
        "historical_tei_documents": len(tei_ids),
        "historical_tei_pilot_files": len(list((tei_root / "Pilot").glob("*.xml"))),
        "page_export_documents": len(export_ids),
        "catalog_documents_without_page_export": sorted(
            corpus_ids - export_ids, key=int
        ),
        "compared_documents": sum(doc["compared_pages"] > 0 for doc in documents),
        "page_status_counts": dict(
            sorted(
                Counter(
                    row["status"] for doc in documents for row in doc["pages"]
                ).items()
            )
        ),
        "compared_pages": sum(doc["compared_pages"] for doc in documents),
        "compared_reference_chars": chars,
        "compared_ocr_chars": sum(doc["compared_ocr_chars"] for doc in documents),
        "edits": edits,
        "pagewise_scope_inclusive_cer": edits / chars if chars else None,
        "documents": documents,
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ocr-dir", type=Path, default=Path("output/mistral_results"))
    parser.add_argument(
        "--out", type=Path, default=Path("output/ocr-reference-audit/report.json")
    )
    args = parser.parse_args()
    destination = ROOT / args.out
    report = audit(ROOT, ROOT / args.ocr_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=destination.parent, delete=False
    ) as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    Path(stream.name).replace(destination)
    print(
        f"OK: {report['compared_documents']} documents, {report['compared_pages']} pages. {destination}"
    )
    for error in report["errors"]:
        print(f"FEHLER: {error}", file=sys.stderr)
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
