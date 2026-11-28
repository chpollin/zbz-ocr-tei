"""Validate paired Terra JSONL responses against a frozen scan assignment.

Run python -m scripts.eval.validate_terra_readings with the trusted assignment
manifest and separately submitted reader files. The report is an agreement and
coverage diagnostic. It records no accuracy or editorial decision.
"""

import argparse
import hashlib
import json
import unicodedata
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

_LAYOUTS = frozenset(
    {"single_column", "multiple_columns", "table", "mixed", "nontext", "uncertain"}
)
_STATUSES = frozenset({"read", "nontext", "ambiguous", "unreadable", "blocked"})
_ROLES = ("a", "b")


def _sha(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _assignment(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_bytes())
    rows = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Assignment must contain a non-empty cases list")
    cases = {}
    scans = set()
    for item in rows:
        try:
            key = item["case"]
            identity = (item["project"], item["object_id"], item["scan"])
            digest = item["image_sha256"]
            source = path.parent / item["source"]
        except (KeyError, TypeError) as error:
            raise ValueError("Incomplete scan assignment") from error
        if (
            not isinstance(key, str)
            or not key
            or key in cases
            or any(not isinstance(v, str) or not v for v in identity[:2])
            or type(identity[2]) is not int
            or identity[2] < 1
            or identity in scans
        ):
            raise ValueError(f"Invalid or duplicate physical scan assignment: {key!r}")
        if not source.is_file() or _sha(source) != digest:
            raise ValueError(f"Source image absent or changed for {key}")
        scans.add(identity)
        cases[key] = item
    return cases


def _validate_response(item: dict, case: dict, role: str) -> None:
    if item.get("reader") != role or item.get("image_sha256") != case["image_sha256"]:
        raise ValueError("Wrong reader or image hash")
    status = item.get("status")
    if status not in _STATUSES or item.get("layout") not in _LAYOUTS:
        raise ValueError("Unknown status or layout")
    text = item.get("text")
    if not isinstance(text, str) or (status == "read" and not text.strip()):
        raise ValueError("A read result needs text")
    order = item.get("region_order")
    if not isinstance(order, list) or any(
        not isinstance(v, str) or not v.strip() for v in order
    ):
        raise ValueError("Expected a region order list")
    if len(order) != len(set(order)):
        raise ValueError("Duplicate region labels")
    if status == "read" and not order:
        raise ValueError("A read result needs an ordered region")
    uncertainty = item.get("uncertainties")
    if not isinstance(uncertainty, list) or any(
        not isinstance(v, str) or not v.strip() for v in uncertainty
    ):
        raise ValueError("Expected a list of uncertainty descriptions")
    if status in {"ambiguous", "unreadable", "blocked"} and not uncertainty:
        raise ValueError("Unresolved status needs a reason")


def _submissions(
    paths: list[Path], cases: dict[str, dict], role: str, errors: list[dict]
) -> dict[str, dict]:
    rows = {}
    seen = set()
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeError) as error:
            errors.append({"reader": role, "file": str(path), "reason": str(error)})
            continue
        for number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            key = None
            try:
                item = json.loads(line)
                key = item.get("case") if isinstance(item, dict) else None
                if not isinstance(key, str) or key not in cases:
                    raise ValueError("Unexpected or missing case")
                if key in seen:
                    rows.pop(key, None)
                    raise ValueError("Duplicate response for case")
                seen.add(key)
                _validate_response(item, cases[key], role)
                rows[key] = item
            except (ValueError, TypeError) as error:
                errors.append(
                    {
                        "reader": role,
                        "case": key,
                        "file": str(path),
                        "line": number,
                        "reason": str(error),
                    }
                )
    for key in sorted(cases.keys() - rows.keys()):
        errors.append(
            {"reader": role, "case": key, "reason": "No unique valid response"}
        )
    return rows


def _normal(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def evaluate(manifest: Path, a: list[Path], b: list[Path]) -> dict:
    """Check source identity, assignment completeness and agreement."""
    cases = _assignment(manifest)
    errors = []
    responses = {
        role: _submissions(files, cases, role, errors)
        for role, files in zip(_ROLES, (a, b), strict=True)
    }
    compared = []
    for key, case in cases.items():
        left = responses["a"].get(key)
        right = responses["b"].get(key)
        result = {
            "case": key,
            "project": case["project"],
            "stratum": case.get("stratum"),
        }
        if left is None or right is None:
            compared.append({**result, "state": "incomplete"})
            continue
        if any(
            row["status"] != "read" or row["uncertainties"] for row in (left, right)
        ):
            state = "review_required"
        elif (
            _normal(left["text"]) == _normal(right["text"])
            and left["layout"] == right["layout"]
            and left["region_order"] == right["region_order"]
        ):
            state = "agrees"
        else:
            state = "review_required"
        compared.append(
            {
                **result,
                "state": state,
                "text_agrees": _normal(left["text"]) == _normal(right["text"]),
                "layout_class_agrees": left["layout"] == right["layout"],
                "region_order_labels_agree": left["region_order"]
                == right["region_order"],
            }
        )
    return {
        "manifest_sha256": _sha(manifest),
        "response_sha256": {
            role: [_sha(path) for path in files if path.is_file()]
            for role, files in zip(_ROLES, (a, b), strict=True)
        },
        "expected_scans": len(cases),
        "accepted_responses": {role: len(v) for role, v in responses.items()},
        "summary": dict(Counter(row["state"] for row in compared)),
        "cases": compared,
        "errors": sorted(
            errors,
            key=lambda error: (
                error["reader"],
                str(error.get("case")),
                error.get("line", 0),
            ),
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--reader-a", type=Path, action="append", required=True)
    parser.add_argument("--reader-b", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or args.out.is_symlink():
        parser.error("--out must name a new report")
    try:
        report = evaluate(args.manifest, args.reader_a, args.reader_b)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=args.out.parent, delete=False
    ) as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    Path(file.name).replace(args.out)
    print(
        f"{report['expected_scans']} expected scans, {len(report['errors'])} validation findings. {args.out}"
    )
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
