"""Stage a returned Hersch TEI working copy in the local script pipeline.

Run with python -m scripts.tei.tei_editor_return. The expected SHA-256 comes
from the editor's import record. A receipt binds the returned bytes to the
entity preview and project schema. This route records no editorial acceptance.
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
PURPOSES = ("technical-test", "editorial-handoff")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse(data: bytes, description: str) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    try:
        document = etree.fromstring(data, parser)
    except etree.XMLSyntaxError as error:
        raise ValueError(f"{description}: {error}") from error
    if document.getroottree().docinfo.doctype:
        raise ValueError(f"{description}: DOCTYPE declarations are not allowed")
    return document


def _check_identity(document: etree._Element, doc_id: str) -> None:
    path = f"{TEI}teiHeader/{TEI}fileDesc/{TEI}publicationStmt/{TEI}idno"
    ids = [item.text for item in document.findall(path) if item.get("type") == "docID"]
    if document.tag != f"{TEI}TEI" or ids != [doc_id]:
        raise ValueError(f"Expected one TEI document with docID {doc_id}")


def _facs_issues(document: etree._Element) -> Counter[tuple[str, str, str]]:
    facsimile = document.find(f"{TEI}facsimile")
    if facsimile is None:
        raise ValueError("The TEI has no facsimile")
    ids = {
        "#" + node.get(XML_ID)
        for node in facsimile.iter()
        if node.tag in (f"{TEI}surface", f"{TEI}zone") and node.get(XML_ID)
    }
    issues: Counter[tuple[str, str, str]] = Counter()
    page = ""
    for node in document.iter():
        if node.tag == f"{TEI}pb":
            page = node.get("facs", "")
        value = node.get("facs")
        if value is not None:
            for token in value.split() or [""]:
                if token not in ids:
                    issues[page, etree.QName(node).localname, token] += 1
    return issues


def _check_roles(document: etree._Element) -> None:
    path = f"{TEI}teiHeader/{TEI}fileDesc/{TEI}titleStmt/{TEI}respStmt"
    role_ids = {
        "#" + node.get(XML_ID) for node in document.findall(path) if node.get(XML_ID)
    }
    for node in document.iter():
        value = node.get("resp")
        if value is not None and (not value.split() or set(value.split()) - role_ids):
            raise ValueError(
                f"Invalid @resp reference at line {node.sourceline}: {value!r}"
            )


def _pages(document: etree._Element) -> list[tuple[str | None, str | None]]:
    return [(node.get("facs"), node.get("n")) for node in document.iter(f"{TEI}pb")]


def _workflow_status(document: etree._Element) -> list[tuple[str | None, str | None]]:
    path = f"{TEI}teiHeader/{TEI}revisionDesc"
    revision = document.find(path)
    if revision is None:
        return []
    statuses = [(None, revision.get("status"))] if revision.get("status") else []
    streams = {"ocr", "layout", "tei", "entities"}
    statuses.extend(
        (key, node.get("status"))
        for node in revision.iter(f"{TEI}change")
        if (key := node.get("n")) and key.removesuffix("-summary") in streams
    )
    return statuses


def _check_boundaries(
    source: etree._Element, returned: etree._Element
) -> Counter[tuple[str, str, str]]:
    old_facs = source.find(f"{TEI}facsimile")
    new_facs = returned.find(f"{TEI}facsimile")
    if old_facs is None or new_facs is None:
        raise ValueError("The source and return both need a facsimile")
    if etree.tostring(old_facs, method="c14n") != etree.tostring(
        new_facs, method="c14n"
    ) or _pages(source) != _pages(returned):
        raise ValueError("The return changes the facsimile or the ordered page anchors")
    if _workflow_status(source) != _workflow_status(returned):
        raise ValueError("The return changes the recorded workflow status")
    old_issues = _facs_issues(source)
    new_issues = _facs_issues(returned)
    if added := new_issues - old_issues:
        raise ValueError(f"The return adds unresolved @facs references: {dict(added)}")
    _check_roles(returned)
    return new_issues


def stage_return(
    root: Path,
    doc_id: str,
    working_copy: Path,
    source_sha256: str,
    purpose: str,
) -> tuple[Path, bool]:
    """Write one immutable receipt and TEI. Return the directory and created flag."""
    if not re.fullmatch(r"[1-9][0-9]*", doc_id):
        raise ValueError("Use one numeric document identifier")
    if not re.fullmatch(r"[0-9a-f]{64}", source_sha256):
        raise ValueError("Pass the lowercase SHA-256 from the editor's import record")
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown return purpose: {purpose}")

    root = root.resolve()
    source_rel = f"output/entity_preview/{doc_id}_final.xml"
    source_path = root / source_rel
    source_bytes = source_path.read_bytes()
    if _sha256(source_bytes) != source_sha256:
        raise ValueError(
            "The current entity preview differs from the imported source SHA-256"
        )
    returned_bytes = working_copy.read_bytes()
    if returned_bytes == source_bytes:
        raise ValueError("The working copy has no byte changes")

    schema_rel = "data/schema/zbz_hersch.rng"
    schema_path = root / schema_rel
    schema_bytes = schema_path.read_bytes()
    source = _parse(source_bytes, "Entity preview")
    returned = _parse(returned_bytes, "Returned working copy")
    schema = etree.RelaxNG(_parse(schema_bytes, "Project schema"))
    if not schema.validate(returned):
        raise ValueError(
            f"Returned working copy fails zbz_hersch.rng: {schema.error_log.last_error}"
        )
    _check_identity(source, doc_id)
    _check_identity(returned, doc_id)
    facs_issues = _check_boundaries(source, returned)

    stream = root / "output" / "tei_editor_returns" / purpose
    if stream.resolve() != stream:
        raise ValueError("The return stream must be a local directory in output")
    destination = stream / doc_id
    receipt = {
        "doc_id": doc_id,
        "purpose": purpose,
        "editorial_status": "not-assessed",
        "source": {"path": source_rel, "sha256": source_sha256},
        "returned": {"path": "returned.tei.xml", "sha256": _sha256(returned_bytes)},
        "schema": {"path": schema_rel, "sha256": _sha256(schema_bytes), "passed": True},
        "inherited_unresolved_facs": [
            {"page": page, "element": element, "target": token, "count": count}
            for (page, element, token), count in sorted(facs_issues.items())
        ],
        "checks": [
            "document-id",
            "xml-id-integrity",
            "facsimile-and-page-anchors",
            "responsibility-pointers",
            "workflow-status-preserved",
        ],
    }
    receipt_bytes = (json.dumps(receipt, indent=2) + "\n").encode()

    stream.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=stream.parent, prefix=f".{doc_id}-") as temporary:
        package = Path(temporary) / doc_id
        package.mkdir()
        (package / "returned.tei.xml").write_bytes(returned_bytes)
        (package / "receipt.json").write_bytes(receipt_bytes)
        if (
            _sha256(source_path.read_bytes()) != source_sha256
            or schema_path.read_bytes() != schema_bytes
        ):
            raise ValueError("The source or project schema changed during staging")
        try:
            if not destination.exists() and not destination.is_symlink():
                package.rename(destination)
                return destination, True
        except OSError:
            if not destination.exists():
                raise
        if (
            not destination.is_symlink()
            and destination.is_dir()
            and {item.name for item in destination.iterdir()}
            == {"returned.tei.xml", "receipt.json"}
            and not any(
                item.is_symlink() or not item.is_file()
                for item in destination.iterdir()
            )
            and (destination / "returned.tei.xml").read_bytes() == returned_bytes
            and (destination / "receipt.json").read_bytes() == receipt_bytes
        ):
            return destination, False
        raise ValueError(
            f"Conflicting or incomplete return already stored at {destination}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doc", required=True, help="Hersch document ID")
    parser.add_argument(
        "--working-copy", required=True, type=Path, help="Exported editor TEI"
    )
    parser.add_argument(
        "--source-sha256", required=True, help="SHA-256 in the editor import record"
    )
    parser.add_argument("--purpose", required=True, choices=PURPOSES)
    args = parser.parse_args()

    try:
        path, created = stage_return(
            ROOT, args.doc, args.working_copy, args.source_sha256, args.purpose
        )
    except (
        OSError,
        ValueError,
        etree.XMLSyntaxError,
        etree.RelaxNGParseError,
    ) as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 1
    if created:
        print(f"OK: Staged return at {path}")
    else:
        print(f"OK: Identical return already staged at {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
