"""Inventory Hersch source scans and join the existing technical delivery checks.

Run a fresh scripts.eval.audit_delivery first, then pass its JSON with --delivery-audit.
The source catalogue and actual PDFs establish the document inventory. PDF pages
establish the scan denominator. A deterministic control sample supports later image
review. This audit records observable signals and leaves scholarly judgments open.
"""

import argparse
import hashlib
import json
import logging
import re
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from pypdfium2 import PdfDocument

from scripts.config import (
    DOC_METADATA_PATH,
    LAYOUT_DIR,
    MISTRAL_RESULTS_DIR,
    OUTPUT_DIR,
    SCANS_DIR,
    TEI_FINAL_DIR,
    TEI_SCHEMA_PATH,
)
from scripts.edition.generate_edition_data import facs_anchors, physical_scan_numbers
from scripts.eval.audit_delivery import fingerprint
from scripts.eval.audit_layout_coverage import _layout
from scripts.eval.blank_text_audit import (
    _scan_texts,
    audit_document as audit_blank_text,
    page_texts,
)
from scripts.eval.reading_order_audit import audit_document as audit_reading_order
from scripts.utils import page_md_name

_LOG = logging.getLogger(__name__)


def _verified_snapshot(path: Path, row: dict) -> None:
    current = fingerprint(path) if path.is_file() else None
    if row.get("sha256") != current:
        raise ValueError(f"Run a fresh delivery audit. Snapshot differs for {path}")


def _document(doc_id: str, pdf: Path, delivery: dict, profile: dict) -> dict:
    with PdfDocument(pdf) as source:
        scan_count = len(source)
    if scan_count < 1:
        raise ValueError(f"Source PDF has no scans: {pdf}")
    return _scans(doc_id, scan_count, delivery, profile)


def _scans(doc_id: str, scan_count: int, delivery: dict, profile: dict) -> dict:
    path = TEI_FINAL_DIR / f"{doc_id}_final.xml"
    tei = delivery["delivery"]
    preview = delivery["preview"]
    _verified_snapshot(path, tei)
    _verified_snapshot(OUTPUT_DIR / "entity_preview" / path.name, preview)
    document_flags = []
    signals = {}
    texts = {}
    anchored = set()
    unresolved = []
    if tei["state"] == "parsed":
        source_text = path.read_text(encoding="utf-8")
        texts, basis, unresolved = _scan_texts(
            source_text, doc_id, page_texts(source_text)
        )
        bindings = physical_scan_numbers(source_text, doc_id)
        if basis == "facsimile":
            anchored = set(bindings.values())
        if unresolved:
            document_flags.append("unresolved_tei_positions")
        blank = audit_blank_text(doc_id, TEI_FINAL_DIR, LAYOUT_DIR)
        order, order_error = audit_reading_order(path)
        if blank["error"] or order_error:
            raise ValueError(f"{doc_id}: {blank['error'] or order_error}")
        for item in blank["findings"]:
            signals.setdefault(item["page"], []).append(item["signal"] + "_text_signal")
            if item.get("similar_neighbor"):
                signals[item["page"]].append("similar_neighbor_text")
        scan_by_surface = {
            str(surface): bindings[position]
            for position, surface in enumerate(facs_anchors(source_text), start=1)
            if surface is not None and bindings and position in bindings
        }
        for surface, grade in order:
            if (scan := scan_by_surface.get(surface)) is not None:
                signals.setdefault(scan, []).append(f"reading_order_{grade}")
            else:
                document_flags.append("unmapped_reading_order_signal")
    else:
        document_flags.append("delivery_" + tei["state"])
    for name in (
        "schema_errors",
        "project_errors",
        "unresolved_resp",
        "outside_register",
    ):
        if tei.get(name):
            document_flags.append("delivery_" + name)
    if preview["state"] != "parsed" or not preview.get("schema_valid"):
        document_flags.append("preview_not_schema_valid")
    if delivery["preview_preserves_text"] is False:
        document_flags.append("preview_text_differs")
    if preview.get("unresolved_resp") or preview.get("outside_register"):
        document_flags.append("preview_annotation_links")
    if any(tei.get("relations", {}).values()):
        document_flags.append("delivery_relation_findings")

    physical_scans = set(range(1, scan_count + 1))
    if anchored - physical_scans:
        document_flags.append("tei_scan_outside_pdf")
    declared = profile.get("page_count")
    if declared is not None and declared != scan_count:
        document_flags.append("catalogue_page_count_differs")
    layout_dir = LAYOUT_DIR / doc_id
    rows = []
    for scan in sorted(physical_scans):
        ocr = MISTRAL_RESULTS_DIR / page_md_name(doc_id, scan)
        ocr_bytes = ocr.read_bytes() if ocr.is_file() else None
        layout_path = layout_dir / f"{doc_id}_p{scan:03d}_layout.json"
        layout = _layout(layout_path, doc_id, scan)
        flags = list(signals.get(scan, []))
        if ocr_bytes is None:
            flags.append("base_ocr_missing")
        elif re.search(r"[^\W\d_]", ocr_bytes.decode("utf-8")):
            if layout["status"] == "empty":
                flags.append("ocr_with_zero_docling_regions")
            if scan in anchored and not texts.get(scan):
                flags.append("ocr_words_without_delivery_text")
        if layout["status"] not in {"regions", "empty"}:
            flags.append("docling_" + layout["status"])
        if scan not in anchored:
            flags.append("no_physical_delivery_anchor")
        rows.append(
            {
                "scan": scan,
                "base_ocr_sha256": hashlib.sha256(ocr_bytes).hexdigest()
                if ocr_bytes is not None
                else None,
                "docling_sha256": fingerprint(layout_path)
                if layout_path.is_file()
                else None,
                "docling": layout["status"],
                "delivery_anchor": scan in anchored,
                "delivery_has_text": bool(texts.get(scan))
                if scan in anchored
                else None,
                "flags": sorted(set(flags)),
            }
        )
    return {
        "pdf_sha256": delivery["pdf_sha256"],
        "expected_scans": scan_count,
        "tei_sha256": tei.get("sha256"),
        "preview_sha256": preview.get("sha256"),
        "delivery_schema_valid": tei.get("schema_valid"),
        "preview_preserves_text": delivery["preview_preserves_text"],
        "layout_type": profile.get("layout_type"),
        "language": profile.get("language"),
        "unresolved_tei_positions": unresolved,
        "flags": sorted(set(document_flags)),
        "scans": rows,
    }


def _controls(documents: dict, per_layout: int) -> list[dict]:
    groups = {}
    for key, doc in documents.items():
        if doc["flags"]:
            continue
        eligible = [row["scan"] for row in doc["scans"] if not row["flags"]]
        if not eligible:
            continue
        scan = min(eligible, key=lambda n: _control_rank(key, n))
        groups.setdefault(doc["layout_type"] or "unknown", []).append((key, scan))
    return [
        {
            "layout_type": layout,
            "document": doc,
            "scan": scan,
            "state": "reference_pending",
        }
        for layout, items in sorted(groups.items())
        for doc, scan in sorted(items, key=lambda pair: _control_rank(*pair))[
            :per_layout
        ]
    ]


def _control_rank(doc_id: str, scan: int) -> str:
    return hashlib.sha256(
        f"hersch-corpus-controls-v1:{doc_id}:{scan}".encode()
    ).hexdigest()


def build_report(delivery_audit: Path, per_layout: int) -> dict:
    snapshot = json.loads(delivery_audit.read_text(encoding="utf-8"))
    if snapshot["schema_sha256"] != fingerprint(TEI_SCHEMA_PATH):
        raise ValueError("Stored delivery audit uses a different schema")
    profiles = json.loads(DOC_METADATA_PATH.read_text(encoding="utf-8"))["documents"]
    pdfs = {path.stem: path for path in SCANS_DIR.glob("*.pdf")}
    if not pdfs or not profiles:
        raise ValueError("Missing source PDFs or source catalogue")
    if set(snapshot["documents"]) != set(pdfs):
        raise ValueError("Stored delivery audit covers a different PDF inventory")
    documents, errors = {}, []
    for doc_id, path in sorted(pdfs.items()):
        try:
            delivery = snapshot["documents"][doc_id]
            if fingerprint(path) != delivery["pdf_sha256"]:
                raise ValueError("Source PDF differs from the delivery audit")
            documents[doc_id] = _document(
                doc_id, path, delivery, profiles.get(doc_id, {})
            )
        except (OSError, RuntimeError, ValueError) as error:
            _LOG.error("%s: %s", doc_id, error)
            errors.append({"document": doc_id, "detail": str(error)})
    extra_delivery = {
        path.stem.removesuffix("_final") for path in TEI_FINAL_DIR.glob("*_final.xml")
    } - pdfs.keys()
    document_flags = Counter(
        flag for doc in documents.values() for flag in doc["flags"]
    )
    scan_flags = Counter(
        flag
        for doc in documents.values()
        for row in doc["scans"]
        for flag in row["flags"]
    )
    return {
        "inputs": {
            "delivery_audit_sha256": fingerprint(delivery_audit),
            "delivery_schema_sha256": snapshot["schema_sha256"],
            "source_catalogue_sha256": fingerprint(DOC_METADATA_PATH),
            "audit_code_sha256": fingerprint(Path(__file__)),
        },
        "inventory": {
            "catalogue_documents": len(profiles),
            "local_pdfs": len(pdfs),
            "sources_audited": len(documents),
            "scans_audited": sum(doc["expected_scans"] for doc in documents.values()),
            "catalogue_without_pdf": sorted(profiles.keys() - pdfs.keys()),
            "pdf_without_catalogue": sorted(pdfs.keys() - profiles.keys()),
            "delivery_without_pdf": sorted(extra_delivery),
        },
        "documents": documents,
        "document_flags": dict(document_flags),
        "scan_flags": dict(scan_flags),
        "control_sample": _controls(documents, per_layout),
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery-audit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--controls-per-layout", type=int, default=2)
    args = parser.parse_args()
    if args.controls_per_layout < 1:
        parser.error("--controls-per-layout must be positive")
    if args.out.exists():
        parser.error("--out must identify a new report")
    report = build_report(args.delivery_audit, args.controls_per_layout)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=args.out.parent, delete=False
    ) as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    Path(stream.name).replace(args.out)
    print(
        json.dumps({**report["inventory"], "processing_errors": len(report["errors"])})
    )
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
