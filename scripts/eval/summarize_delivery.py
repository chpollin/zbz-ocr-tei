"""Join the three local Hersch audit reports by document ID.

Run python -m scripts.eval.summarize_delivery after audit_delivery,
audit_layout_coverage and audit_ocr_reference. Empty measures denote unavailable
evidence. Scope-inclusive CER is a ratio in this machine-readable CSV.
"""

import csv
import json
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile


def main() -> None:
    output = Path(__file__).resolve().parents[2] / "output"
    delivery = json.loads((output / "delivery-audit.json").read_text(encoding="utf-8"))
    layout = json.loads(
        (output / "audits/layout_coverage.json").read_text(encoding="utf-8")
    )
    ocr = json.loads(
        (output / "ocr-reference-audit/report.json").read_text(encoding="utf-8")
    )
    pages = defaultdict(list)
    for row in layout["pages"]:
        pages[str(row["doc"])].append(row)
    references = {str(row["document"]): row for row in ocr["documents"]}
    columns = [
        "document",
        "delivery",
        "schema_valid",
        "preview_preserves_text",
        "warnings",
        "relation_findings",
        "linked_mentions",
        "scan_positions",
        "docling_pages_with_invalid_boxes",
        "gemini_pages_with_invalid_boxes",
        "ocr_reference_pages",
        "scope_inclusive_cer_ratio",
    ]
    with NamedTemporaryFile(
        mode="w", encoding="utf-8-sig", newline="", dir=output, delete=False
    ) as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        for doc, record in sorted(
            delivery["documents"].items(), key=lambda item: int(item[0])
        ):
            final = record["delivery"]
            reference = references.get(doc, {})
            scans = pages[doc]
            writer.writerow(
                [
                    doc,
                    final["state"],
                    final.get("schema_valid"),
                    record["preview_preserves_text"],
                    len(final["warnings"]) if "warnings" in final else None,
                    sum(map(len, final["relations"].values()))
                    if "relations" in final
                    else None,
                    record["preview"].get("gnd_mentions"),
                    len(scans) or None,
                    *[
                        sum(
                            bool(page[engine].get("invalid_region_positions"))
                            for page in scans
                        )
                        if scans
                        else None
                        for engine in ("docling", "gemini")
                    ],
                    reference.get("compared_pages", 0),
                    reference.get("pagewise_scope_inclusive_cer"),
                ]
            )
    Path(stream.name).replace(output / "delivery-audit-summary.csv")


if __name__ == "__main__":
    main()
