"""Audit local layout coverage for the delivered Hersch TEI corpus.

Run from the repository root with python -m scripts.eval.audit_layout_coverage.
The script pipeline reads delivered scan manifests, final TEI page spans and the two distinct
layout streams described in knowledge/pipeline.md. Only the JSON report under
output/audits is written. File coverage and rectangle plausibility are diagnostics.

An optional --reference JSON supplies {"pages": [...]} with one record per scan.
Each record has a string "doc", a positive integer "page", the explicit assertion
"same_image_coordinates": true, and "reference" and "prediction" arrays in reading
order. Each array item has a "bbox" object with x_pct, y_pct, w_pct and h_pct
on the same image. The caller confirms the alignment and the reference's status.
The scorer does not register or validate images independently.
"""

import argparse
import json
import sys
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path
from tempfile import NamedTemporaryFile

from scripts.core.pb_split import BODY_INNER_RE, iter_page_spans

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "output" / "audits" / "layout_coverage.json"
COORDINATES = ("x_pct", "y_pct", "w_pct", "h_pct")
ROUNDING_TOLERANCE_PCT = 0.002
ENGINES = {"docling": "_layout.json", "gemini": "_layout_gemini.json"}


def _read_record(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON object")
    return payload


def _page_count(path: Path) -> int:
    body = BODY_INNER_RE.search(path.read_text(encoding="utf-8"))
    if body is None:
        raise ValueError("missing TEI body")
    return len(iter_page_spans(body[1])) or 1


def _valid_rectangle(region: object) -> bool:
    if not isinstance(region, dict):
        return False
    box = region.get("bbox")
    if not isinstance(box, dict):
        return False
    values = [box.get(key) for key in COORDINATES]
    if any(
        type(value) not in (int, float) or not -1000 <= value <= 1000
        for value in values
    ):
        return False
    x, y, width, height = values
    return (
        x >= 0
        and y >= 0
        and width > 0
        and height > 0
        and x + width <= 100 + ROUNDING_TOLERANCE_PCT
        and y + height <= 100 + ROUNDING_TOLERANCE_PCT
    )


def _layout(path: Path, doc: str, page: int) -> dict:
    try:
        record = _read_record(path)
        regions = record.get("regions")
        if not isinstance(regions, list):
            raise ValueError("missing regions list")
        if str(record.get("doc_id", doc)) != doc or record.get("page", page) != page:
            raise ValueError("document or page differs from filename")
        if record.get("num_regions", len(regions)) != len(regions):
            raise ValueError("num_regions differs from the regions list")
    except FileNotFoundError:
        return {"status": "missing"}
    except (OSError, ValueError) as exc:
        return {"status": "invalid", "error": str(exc)}

    invalid = [i for i, region in enumerate(regions, 1) if not _valid_rectangle(region)]
    return {
        "status": "invalid_rectangles"
        if invalid
        else ("regions" if regions else "empty"),
        "regions": len(regions),
        "invalid_region_positions": invalid,
        "valid_regions": len(regions) - len(invalid),
    }


def audit(tei_dir: Path, layout_dir: Path, image_dir: Path | None = None) -> dict:
    """Count each engine over the manifest scan positions of delivered documents."""
    for directory in (tei_dir, layout_dir):
        if not directory.is_dir():
            raise FileNotFoundError(f"input directory missing: {directory}")
    tei_files = sorted(tei_dir.glob("*_final.xml"))
    if not tei_files:
        raise ValueError(f"no delivered *_final.xml files in {tei_dir}")

    if image_dir is not None and not image_dir.is_dir():
        raise FileNotFoundError(f"facsimile directory missing: {image_dir}")

    counts = Counter()
    by_engine = {engine: Counter() for engine in ENGINES}
    pages = []
    errors = []
    page_count_disagreements = []
    for tei in tei_files:
        doc = tei.stem.removesuffix("_final")
        try:
            tei_page_count = _page_count(tei)
        except (OSError, ValueError) as exc:
            errors.append({"doc": doc, "input": "tei", "error": str(exc)})
            tei_page_count = None
        manifest_path = tei_dir / f"{doc}_manifest.json"
        try:
            manifest = _read_record(manifest_path)
            manifest_pages = manifest.get("pages")
            if not isinstance(manifest_pages, dict):
                raise ValueError("missing manifest pages object")
            page_count = manifest.get("page_count")
            if type(page_count) is not int or page_count < 1:
                raise ValueError("expected positive integer manifest page_count")
        except (OSError, ValueError) as exc:
            errors.append({"doc": doc, "input": "manifest", "error": str(exc)})
            continue

        expected = set(range(1, page_count + 1))
        if image_dir is not None:
            images = {file.stem for file in (image_dir / doc).glob(f"{doc}_p*.png")}
            if images != {f"{doc}_p{page:03d}" for page in expected}:
                errors.append(
                    {
                        "doc": doc,
                        "input": "facsimile",
                        "error": "image filenames differ from manifest scan positions",
                    }
                )
        if tei_page_count != page_count:
            counts["tei_page_count_disagreements"] += 1
            page_count_disagreements.append(
                {"doc": doc, "tei_spans": tei_page_count, "manifest_scans": page_count}
            )

        counts["documents"] += 1
        for page in range(1, page_count + 1):
            manifest_entry = manifest_pages.get(str(page), {})
            manifest_class = (
                manifest_entry.get("class")
                if isinstance(manifest_entry, dict)
                else None
            )
            counts["pages"] += 1
            if manifest_class == "blank":
                counts["manifest_blank_pages"] += 1

            page_layouts = {}
            for engine, suffix in ENGINES.items():
                path = layout_dir / doc / f"{doc}_p{page:03d}{suffix}"
                result = _layout(path, doc, page)
                status = result["status"]
                by_engine[engine][status] += 1
                page_layouts[engine] = result
                if status in {"invalid", "invalid_rectangles"}:
                    errors.append({"doc": doc, "page": page, "input": engine, **result})

            has_valid_regions = any(
                item.get("valid_regions", 0) for item in page_layouts.values()
            )
            if not has_valid_regions and manifest_class != "blank":
                counts["no_valid_regions_outside_manifest_blank"] += 1
            pages.append(
                {
                    "doc": doc,
                    "page": page,
                    "manifest_class": manifest_class,
                    **page_layouts,
                }
            )

    return {
        "scope": "Manifest scan positions of delivered TEI documents; other layout files are out of scope.",
        "facsimile_inventory_checked": image_dir is not None,
        "tei_page_count_disagreements": page_count_disagreements,
        "interpretation": (
            "A plausible bounding rectangle, including one in a partly invalid file, confirms neither region accuracy nor reading order. The PAGE exporter can clip rectangles at the image edge. "
            "An empty output or a missing output alone does not establish a blank scan."
        ),
        "counts": dict(counts),
        "engines": {engine: dict(tally) for engine, tally in by_engine.items()},
        "pages": pages,
        "errors": errors,
    }


def _iou(left: dict, right: dict) -> float:
    x1, y1, width1, height1 = (left["bbox"][key] for key in COORDINATES)
    x2, y2, width2, height2 = (right["bbox"][key] for key in COORDINATES)
    width = max(0, min(x1 + width1, x2 + width2) - max(x1, x2))
    height = max(0, min(y1 + height1, y2 + height2) - max(y1, y2))
    overlap = width * height
    return overlap / (width1 * height1 + width2 * height2 - overlap)


def _assign(
    ref: int, candidates: list[list[int]], matches: dict[int, int], visited: set[int]
) -> bool:
    for prediction in candidates[ref]:
        if prediction in visited:
            continue
        visited.add(prediction)
        if prediction not in matches or _assign(
            matches[prediction], candidates, matches, visited
        ):
            matches[prediction] = ref
            return True
    return False


def _score_page(reference: list, prediction: list, threshold: float) -> dict:
    matrix = [[_iou(truth, proposal) for proposal in prediction] for truth in reference]
    # Augmenting paths maximize the number detected. IoU sorts local choices and is
    # reported for the resulting pairs; their global sum is not an optimization target.
    candidates = [
        sorted(
            (index for index, iou in enumerate(row) if iou >= threshold),
            key=lambda index: (-row[index], index),
        )
        for row in matrix
    ]
    matches: dict[int, int] = {}
    for ref in range(len(reference)):
        _assign(ref, candidates, matches, set())

    by_reference = sorted((ref, pred) for pred, ref in matches.items())
    overlap = sum(matrix[ref][pred] for ref, pred in by_reference)
    inversions = sum(
        first > second for (_, first), (_, second) in combinations(by_reference, 2)
    )
    matched = len(matches)
    comparable = comb(matched, 2)
    return {
        "reference_regions": len(reference),
        "predicted_regions": len(prediction),
        "matched_regions": matched,
        "missing_regions": len(reference) - matched,
        "extra_regions": len(prediction) - matched,
        "reference_order_pairs": comb(len(reference), 2),
        "comparable_order_pairs": comparable,
        "inverted_order_pairs": inversions,
        "iou_sum": overlap,
        "matches": [
            {
                "reference_position": ref + 1,
                "prediction_position": pred + 1,
                "iou": matrix[ref][pred],
            }
            for ref, pred in by_reference
        ],
    }


def score_aligned_pages(payload: dict, threshold: float = 0.5) -> dict:
    """Score geometry and pairwise order only for explicitly aligned scan records."""
    if not 0 < threshold <= 1:
        raise ValueError("IoU threshold must be in (0, 1]")
    records = payload.get("pages")
    if not isinstance(records, list) or not records:
        raise ValueError("reference requires a non-empty pages list")
    results = []
    keys: set[tuple[str, int]] = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each reference page must be a JSON object")
        doc, page = record.get("doc"), record.get("page")
        if not isinstance(doc, str) or not doc or type(page) is not int or page < 1:
            raise ValueError(
                "reference page requires a non-empty doc and a positive integer page"
            )
        if (doc, page) in keys:
            raise ValueError(f"duplicate reference scan {doc}:{page}")
        keys.add((doc, page))
        if record.get("same_image_coordinates") is not True:
            raise ValueError(f"{doc}:{page} requires confirmed same_image_coordinates")
        arrays = (record.get("reference"), record.get("prediction"))
        for label, regions in zip(("reference", "prediction"), arrays, strict=True):
            if not isinstance(regions, list) or not all(
                _valid_rectangle(box) for box in regions
            ):
                raise ValueError(
                    f"{doc}:{page} has invalid rectangles or array in {label}"
                )
        results.append({"doc": doc, "page": page, **_score_page(*arrays, threshold)})

    totals = {
        key: sum(record[key] for record in results)
        for key in results[0]
        if key not in {"doc", "page", "matches"}
    }
    matched = totals["matched_regions"]
    comparable = totals["comparable_order_pairs"]
    truth = totals["reference_regions"]
    predicted = totals["predicted_regions"]
    return {
        "iou_threshold": threshold,
        "reference_recall": matched / truth if truth else None,
        "prediction_precision": matched / predicted if predicted else None,
        "mean_matched_iou": totals["iou_sum"] / matched if matched else None,
        "reading_order_agreement": 1 - totals["inverted_order_pairs"] / comparable
        if comparable
        else None,
        "reading_order_pair_coverage": comparable / totals["reference_order_pairs"]
        if totals["reference_order_pairs"]
        else None,
        "counts": totals,
        "pages": results,
    }


def _write_report(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", newline="\n", delete=False
    ) as handle:
        pending = Path(handle.name)
    try:
        pending.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tei-dir", type=Path, default=ROOT / "output" / "tei_final")
    parser.add_argument("--layout-dir", type=Path, default=ROOT / "output" / "layout")
    parser.add_argument("--image-dir", type=Path, default=ROOT / "docs" / "images")
    parser.add_argument(
        "--reference",
        type=Path,
        help="explicitly aligned reference and prediction regions",
    )
    parser.add_argument("--iou-threshold", type=float, default=0.5)
    parser.add_argument(
        "--force", action="store_true", help="replace the existing audit report"
    )
    args = parser.parse_args()
    if REPORT.exists() and not args.force:
        parser.error(f"report exists: use --force to replace {REPORT}")
    try:
        report = audit(args.tei_dir, args.layout_dir, args.image_dir)
        if args.reference is not None:
            report["layout_reference_comparison"] = score_aligned_pages(
                _read_record(args.reference), args.iou_threshold
            )
        _write_report(report, REPORT)
    except (OSError, ValueError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1
    if report["errors"]:
        print(
            f"WARNUNG: {len(report['errors'])} input findings; see {REPORT}",
            file=sys.stderr,
        )
    print(
        f"OK: report written for {report['counts'].get('pages', 0)} scan positions: {REPORT}"
    )
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
