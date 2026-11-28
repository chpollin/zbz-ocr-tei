"""Audit frozen Hersch scans before evaluating new text or layout readings.

Run python -m scripts.eval.audit_hersch_reference_readiness from the project
root. The dated B/C candidate freeze is the authority for inputs and exposure.
A local companion can bind source-only region labels to that exact manifest.
The report contains readiness counts without transcriptions or accuracy scores.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[2]
_SCOPE = frozenset({"included", "excluded", "unresolved"})


def _digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _records(payload: dict, key: str, *, allow_empty: bool = False) -> list[dict]:
    rows = payload.get(key) if isinstance(payload, dict) else None
    if (
        not isinstance(rows, list)
        or (not rows and not allow_empty)
        or any(not isinstance(row, dict) for row in rows)
    ):
        raise ValueError(f"Expected object records in {key}")
    return rows


def _file_status(root: Path, entry: dict) -> str:
    candidate = Path(entry["path"])
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError("Frozen paths must lie within the project")
    file = (root / candidate).resolve()
    if not file.is_relative_to(root) or file.name.casefold() == ".env":
        raise ValueError("Frozen paths must lie within the project")
    if not file.is_file():
        return "missing"
    if file.stat().st_size != entry["bytes"] or _digest(file) != entry["sha256"]:
        return "changed"
    return "verified"


def _reference_status(
    reference: dict, image_hash: str, width: int, height: int
) -> tuple[str, dict]:
    if reference.get("image_sha256") != image_hash:
        raise ValueError("Reference image hash differs from frozen source")
    if reference.get("source_only") is not True:
        raise ValueError("Reference needs a source-only provenance declaration")

    producer = reference.get("producer")
    review = reference.get("review")
    if not isinstance(producer, str) or not producer.strip():
        raise ValueError("Reference needs a producer identifier")
    if review is not None and (
        not isinstance(review, dict)
        or review.get("role") != "editor"
        or not isinstance(review.get("identifier"), str)
        or not review["identifier"].strip()
    ):
        raise ValueError("Adoption needs a recorded editorial reviewer")

    regions = _records(reference, "regions")
    ids = set()
    counts: Counter[str] = Counter()
    for region in regions:
        region_id = region.get("id")
        if not isinstance(region_id, str) or not region_id.strip() or region_id in ids:
            raise ValueError("Region IDs must be unique and nonempty")
        ids.add(region_id)
        scope, bbox, transcription = (
            region.get("scope"),
            region.get("bbox"),
            region.get("transcription"),
        )
        if not isinstance(scope, str) or scope not in _SCOPE:
            raise ValueError("Unknown region scope")
        if bbox is not None:
            if (
                not isinstance(bbox, list)
                or len(bbox) != 4
                or any(type(coord) is not int for coord in bbox)
                or not (0 <= bbox[0] < bbox[2] <= width)
                or not (0 <= bbox[1] < bbox[3] <= height)
            ):
                raise ValueError("Region bounds do not fit the frozen image")
        elif scope != "unresolved":
            raise ValueError("Resolved regions need image coordinates")
        if not isinstance(transcription, str) and transcription is not None:
            raise ValueError("Expected transcription text or null")
        if scope != "included" and transcription is not None:
            raise ValueError("Transcription belongs only to included regions")
        counts[scope] += 1
        counts["bounded_regions"] += bbox is not None
        if scope == "included" and transcription is not None:
            counts["text_regions"] += 1
            counts["empty_text_regions"] += not transcription.strip()

    status = "recorded_editor_review" if review is not None else "provisional"
    return status, dict(counts)


def audit(manifest_path: Path, root: Path, references: Path | None = None) -> dict:
    root = root.resolve()
    manifest_raw = manifest_path.read_bytes()
    manifest_hash = hashlib.sha256(manifest_raw).hexdigest()
    manifest = json.loads(manifest_raw)
    pages = _records(manifest, "pages")
    exposure = manifest["exposure_screen"]
    excluded_docs = (
        set(exposure["historical_reference_documents"])
        | set(exposure["excluded_calibration_documents"])
        | set(exposure["excluded_extension_documents"])
        | {exposure["c_document_prior_evidence"]["document"]}
    )

    labels = {}
    label_hash = None
    if references is not None:
        label_raw = references.read_bytes()
        label_hash = hashlib.sha256(label_raw).hexdigest()
        label_set = json.loads(label_raw)
        if not isinstance(label_set, dict) or (
            label_set.get("candidate_manifest_sha256") != manifest_hash
        ):
            raise ValueError("Reference file belongs to a different candidate freeze")
        for row in _records(label_set, "pages", allow_empty=True):
            key = row.get("case_id")
            if not isinstance(key, str) or not key or key in labels:
                raise ValueError("Invalid or duplicate reference case ID")
            labels[key] = row

    identities = set()
    case_ids = set()
    rows = []
    errors = []
    for page in pages:
        doc, scan, case, layout = (
            page["document"],
            page["pdf_page"],
            page["case_id"],
            page["layout_type"],
        )
        if (
            not isinstance(doc, str)
            or not doc
            or type(scan) is not int
            or scan < 1
            or case != f"hersch-{doc}-{scan}"
            or case in case_ids
            or (doc, scan) in identities
            or layout not in {"B", "C"}
            or page["reference_status"]
            not in {"paired_candidate", "conditional_prior_entity_excerpt"}
            or page["reference_labels"] is not None
        ):
            raise ValueError("Invalid or duplicate frozen B/C scan")
        case_ids.add(case)
        identities.add((doc, scan))
        excluded = (
            doc in excluded_docs
            or page["reference_status"] == "conditional_prior_entity_excerpt"
        )

        source = page["source"]
        assets = {
            "image": source["image"],
            "pdf": source["pdf"],
            "mistral_ocr": page["baseline"]["mistral_ocr"],
            "docling_layout": page["baseline"]["docling_layout"],
            "delivered_tei": page["baseline"]["delivered_tei"],
        }
        width, height = source["width"], source["height"]
        if any(
            type(dimension) is not int or dimension < 1 for dimension in (width, height)
        ):
            raise ValueError("Frozen source needs positive image dimensions")
        checks = {name: _file_status(root, asset) for name, asset in assets.items()}
        for name, status in checks.items():
            if status != "verified":
                errors.append({"case_id": case, "input": name, "reason": status})

        status = "missing"
        counts = {}
        if case in labels:
            try:
                status, counts = _reference_status(
                    labels[case],
                    source["image"]["sha256"],
                    width,
                    height,
                )
            except ValueError as error:
                status = "invalid"
                errors.append(
                    {"case_id": case, "input": "reference", "reason": str(error)}
                )
        rows.append(
            {
                "case_id": case,
                "document": doc,
                "pdf_page": scan,
                "layout_type": layout,
                "exposure": "excluded" if excluded else "eligible",
                "inputs": checks,
                "reference_status": status,
                "region_counts": counts,
            }
        )
    if unknown := labels.keys() - case_ids:
        raise ValueError(f"Unexpected reference case IDs: {sorted(unknown)}")

    strata = {}
    for layout in ("B", "C"):
        group = [row for row in rows if row["layout_type"] == layout]
        eligible = [row for row in group if row["exposure"] == "eligible"]
        reviewed = [
            row
            for row in eligible
            if row["reference_status"] == "recorded_editor_review"
            and all(status == "verified" for status in row["inputs"].values())
        ]
        resolved = [
            row for row in reviewed if not row["region_counts"].get("unresolved")
        ]
        strata[layout] = {
            "candidate_scans": len(group),
            "candidate_documents": len({row["document"] for row in group}),
            "eligible_scans": len(eligible),
            "exposure_excluded_scans": len(group) - len(eligible),
            "missing_eligible_references": sum(
                row["reference_status"] == "missing" for row in eligible
            ),
            "provisional_eligible_references": sum(
                row["reference_status"] == "provisional" for row in eligible
            ),
            "reviewed_eligible_scans_with_verified_inputs": len(reviewed),
            "reviewed_eligible_scans_with_resolved_scope": len(resolved),
            "bounded_regions_on_resolved_scans": sum(
                row["region_counts"].get("bounded_regions", 0) for row in resolved
            ),
            "included_text_regions_on_resolved_scans": sum(
                row["region_counts"].get("text_regions", 0) for row in resolved
            ),
            "empty_text_regions_on_resolved_scans": sum(
                row["region_counts"].get("empty_text_regions", 0) for row in resolved
            ),
        }
    return {
        "ready_for_pairing": not errors
        and all(
            group["eligible_scans"] > 0
            and group["reviewed_eligible_scans_with_resolved_scope"]
            == group["eligible_scans"]
            for group in strata.values()
        ),
        "candidate_manifest_sha256": manifest_hash,
        "reference_file_sha256": label_hash,
        "checked_files_per_scan": 5,
        "strata": strata,
        "errors": errors,
        "pages": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--references", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        parser.error("--out must name a new report")
    try:
        report = audit(args.manifest, args.root, args.references)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=args.out.parent, delete=False
    ) as file:
        pending = Path(file.name)
    try:
        pending.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        args.out.hardlink_to(pending)
    except FileExistsError:
        parser.error("--out already exists")
    finally:
        pending.unlink(missing_ok=True)
    return int(not report["ready_for_pairing"])


if __name__ == "__main__":
    raise SystemExit(main())
