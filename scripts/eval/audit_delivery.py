"""Audit the delivery and entity preview from every source PDF.

Run python -m scripts.eval.audit_delivery. Read-only inputs, one row per source
in output/delivery-audit.json. Strict XML parsing precedes schema and project
checks. File hashes bind each finding to the examined inputs.
"""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from lxml import etree

from scripts.config import (
    DATA_DIR,
    OUTPUT_DIR,
    SCANS_DIR,
    TEI_FINAL_DIR,
    TEI_NS,
    TEI_SCHEMA_PATH,
)
from scripts.eval.relation_integrity_audit import audit_root
from scripts.tei.tei_validator import _check_project_rules

NS = f"{{{TEI_NS}}}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def fingerprint(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect(path: Path, schema: etree.RelaxNG, register: set[str]) -> dict:
    if not path.is_file():
        return {"state": "missing"}
    row = {"sha256": fingerprint(path)}
    try:
        root = etree.parse(
            str(path), etree.XMLParser(no_network=True, resolve_entities=False)
        ).getroot()
    except etree.XMLSyntaxError as exc:
        return {**row, "state": "malformed", "detail": str(exc)}
    valid = schema.validate(root)
    schema_errors = [str(error) for error in schema.error_log]
    errors, warnings = _check_project_rules(root)
    text = root.find(NS + "text")
    ids = {node.get(XML_ID) for node in root.iter() if node.get(XML_ID)}
    unknown, unresolved = [], []
    marks = 0
    if text is not None:
        for node in text.iter():
            for token in node.get("resp", "").split():
                if token.startswith("#") and token[1:] not in ids:
                    unresolved.append({"line": node.sourceline, "resp": token})
            for ref in node.get("ref", "").split():
                if ref.startswith("GND:"):
                    marks += 1
                    if ref[4:] not in register:
                        unknown.append({"line": node.sourceline, "ref": ref})
    return {
        **row,
        "state": "parsed",
        "schema_valid": valid,
        "schema_errors": schema_errors,
        "project_errors": errors,
        "warnings": warnings,
        "relations": audit_root(root),
        "text_sha256": hashlib.sha256("".join(text.itertext()).encode()).hexdigest()
        if text is not None
        else None,
        "gnd_mentions": marks,
        "outside_register": unknown,
        "unresolved_resp": unresolved,
    }


def compare_text(delivery: dict, preview: dict) -> bool | None:
    a, b = delivery.get("text_sha256"), preview.get("text_sha256")
    return a == b if a is not None and b is not None else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delivery-dir", type=Path, default=TEI_FINAL_DIR)
    parser.add_argument(
        "--preview-dir", type=Path, default=OUTPUT_DIR / "entity_preview"
    )
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR / "delivery-audit.json")
    args = parser.parse_args()
    if (
        args.delivery_dir != TEI_FINAL_DIR
        or args.preview_dir != OUTPUT_DIR / "entity_preview"
    ) and args.out.resolve() == (OUTPUT_DIR / "delivery-audit.json").resolve():
        parser.error("Select a separate --out for candidate configurations")
    schema = etree.RelaxNG(etree.parse(str(TEI_SCHEMA_PATH)))
    register_path = DATA_DIR / "entities" / "all_entities.json"
    entity_data = json.loads(register_path.read_text(encoding="utf-8"))
    register = {
        str(entry["GND_id"])
        for entries in entity_data.values()
        for entry in entries
        if entry.get("GND_id")
    }
    pdfs = sorted(SCANS_DIR.glob("*.pdf"))
    if not pdfs or not register:
        raise ValueError("Missing source PDFs or empty entity register")
    rows = {}
    for pdf in pdfs:
        filename = f"{pdf.stem}_final.xml"
        delivery = inspect(args.delivery_dir / filename, schema, register)
        preview = inspect(args.preview_dir / filename, schema, register)
        rows[pdf.stem] = {
            "pdf_sha256": fingerprint(pdf),
            "delivery": delivery,
            "preview": preview,
            "preview_preserves_text": compare_text(delivery, preview),
        }
    report = {
        "schema_sha256": fingerprint(TEI_SCHEMA_PATH),
        "register_sha256": fingerprint(register_path),
        "documents": rows,
    }
    dest = args.out
    dest.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=dest.parent, delete=False
    ) as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    Path(stream.name).replace(dest)
    print(f"{len(rows)} source PDFs checked. Report: {dest}")


if __name__ == "__main__":
    main()
