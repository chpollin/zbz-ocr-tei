"""Stage a returned Hersch TEI working copy in the local script pipeline.

Run with python -m scripts.tei.tei_editor_return. Supply the SHA-256 of the
editor import or choose the delivery baseline explicitly. A receipt binds the
returned bytes to the baseline and project schema. Staging grants no acceptance.
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
PURPOSES = ("technical-test", "editorial-handoff")
BASELINES = {"entity-preview": "entity_preview", "delivery": "tei_final"}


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


def _revision_events(document: etree._Element) -> dict[str, etree._Element]:
    path = f"{TEI}teiHeader/{TEI}revisionDesc/{TEI}change"
    return {
        "#" + node.get(XML_ID): node
        for node in document.findall(path)
        if node.get(XML_ID)
    }


def _provenance_issues(
    document: etree._Element, event_ids: set[str]
) -> Counter[tuple[str, str, str, str]]:
    role_path = f"{TEI}teiHeader/{TEI}fileDesc/{TEI}titleStmt/{TEI}respStmt"
    role_ids = {
        "#" + node.get(XML_ID)
        for node in document.findall(role_path)
        if node.get(XML_ID)
    }
    ids = {
        "#" + node.get(XML_ID) for node in document.iter(f"{TEI}*") if node.get(XML_ID)
    }
    body = document.find(f"{TEI}text")
    text_ids = (
        {"#" + node.get(XML_ID) for node in body.iter(f"{TEI}*") if node.get(XML_ID)}
        if body is not None
        else set()
    )
    # An event can correspond to another event or to an anchored place in the text.
    correspondence_ids = event_ids | text_ids
    issues: Counter[tuple[str, str, str, str]] = Counter()
    page = ""
    for node in document.iter(f"{TEI}*"):
        element = etree.QName(node).localname
        if node.tag == f"{TEI}pb":
            page = node.get("facs", "")
        targets = {"resp": role_ids, "change": event_ids}
        if node.tag == f"{TEI}change":
            if node.get(XML_ID) or any(
                value.startswith("#") for value in node.get("who", "").split()
            ):
                targets["who"] = role_ids
            targets["corresp"] = correspondence_ids
            targets["source"] = ids
        for attribute, allowed in targets.items():
            value = node.get(attribute)
            if value is None and attribute != "who":
                continue
            for token in (value or "").split() or [""]:
                if attribute in {"source", "corresp"} and not token.startswith("#"):
                    continue
                if token not in allowed:
                    issues[attribute, page, element, token] += 1
    return issues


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
) -> tuple[
    Counter[tuple[str, str, str]], Counter[tuple[str, str, str, str]], list[str]
]:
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
    old_events = _revision_events(source)
    new_events = _revision_events(returned)
    if any(
        identifier not in new_events
        or etree.tostring(event, method="c14n", exclusive=True)
        != etree.tostring(new_events[identifier], method="c14n", exclusive=True)
        for identifier, event in old_events.items()
    ):
        raise ValueError("The return changes an existing identified revision event")
    old_provenance = _provenance_issues(source, set(old_events))
    new_provenance = _provenance_issues(returned, set(new_events))
    if added := new_provenance - old_provenance:
        attribute = next(iter(added))[0]
        raise ValueError(f"Invalid @{attribute} reference introduced: {dict(added)}")
    return new_issues, new_provenance, sorted(new_events.keys() - old_events.keys())


def _linked_evidence(
    returned: etree._Element, working_copy: Path, evidence_paths: tuple[Path, ...]
) -> dict[str, bytes]:
    linked = {
        target
        for event in _revision_events(returned).values()
        for target in event.get("source", "").split()
        if not target.startswith("#") and not urlsplit(target).scheme
    }
    if any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json", target)
        or target.casefold() == "staging-receipt.json"
        for target in linked
    ):
        raise ValueError("Local revision evidence must name an adjacent JSON file")
    supplied = {path.name: path for path in evidence_paths}
    if len(supplied) != len(evidence_paths) or supplied.keys() != linked:
        raise ValueError(
            f"Pass each linked revision evidence file once: {sorted(linked)}"
        )
    if len({name.casefold() for name in linked}) != len(linked):
        raise ValueError("Linked evidence filenames must also differ ignoring case")
    directory = working_copy.resolve().parent
    evidence: dict[str, bytes] = {}
    for name, path in sorted(supplied.items()):
        if path.resolve() != directory / name or path.is_symlink():
            raise ValueError(
                "Revision evidence must be a local file beside the working copy"
            )
        data = path.read_bytes()
        try:
            json.loads(data)
        except (UnicodeError, json.JSONDecodeError) as error:
            raise ValueError(f"Invalid revision evidence JSON: {name}") from error
        evidence[name] = data
    return evidence


def stage_return(
    root: Path,
    doc_id: str,
    working_copy: Path,
    source_sha256: str,
    purpose: str,
    *,
    baseline: str = "entity-preview",
    evidence_paths: tuple[Path, ...] = (),
) -> tuple[Path, bool]:
    """Write one immutable receipt and TEI. Return the directory and created flag."""
    if not re.fullmatch(r"[1-9][0-9]*", doc_id):
        raise ValueError("Use one numeric document identifier")
    if not re.fullmatch(r"[0-9a-f]{64}", source_sha256):
        raise ValueError("Pass the lowercase SHA-256 of the baseline")
    if purpose not in PURPOSES:
        raise ValueError(f"Unknown return purpose: {purpose}")

    if baseline not in BASELINES:
        raise ValueError(f"Unknown return baseline: {baseline}")

    root = root.resolve()
    source_rel = f"output/{BASELINES[baseline]}/{doc_id}_final.xml"
    source_path = root / source_rel
    if source_path.resolve() != source_path:
        raise ValueError("The baseline must be a local file in the project output")
    source_bytes = source_path.read_bytes()
    if _sha256(source_bytes) != source_sha256:
        raise ValueError(
            f"The current {baseline} baseline differs from the imported source SHA-256"
        )
    returned_bytes = working_copy.read_bytes()
    if returned_bytes == source_bytes:
        raise ValueError("The working copy has no byte changes")

    schema_rel = "data/schema/zbz_hersch.rng"
    schema_path = root / schema_rel
    schema_bytes = schema_path.read_bytes()
    source = _parse(source_bytes, f"{baseline} baseline")
    returned = _parse(returned_bytes, "Returned working copy")
    schema = etree.RelaxNG(_parse(schema_bytes, "Project schema"))
    if not schema.validate(returned):
        raise ValueError(
            f"Returned working copy fails zbz_hersch.rng: {schema.error_log.last_error}"
        )
    _check_identity(source, doc_id)
    _check_identity(returned, doc_id)
    facs_issues, provenance_issues, added_events = _check_boundaries(source, returned)
    evidence = _linked_evidence(returned, working_copy, evidence_paths)

    stream = root / "output" / "tei_editor_returns" / purpose
    if baseline == "delivery":
        stream /= Path("delivery") / doc_id
    if stream.resolve() != stream:
        raise ValueError("The return stream must be a local directory in output")
    destination = stream / (source_sha256 if baseline == "delivery" else doc_id)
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
    if baseline == "delivery":
        receipt["source"]["baseline"] = baseline
    if _revision_events(returned) or provenance_issues:
        receipt["provenance"] = {
            "added_events": added_events,
            "inherited_unresolved_pointers": [
                {
                    "attribute": attribute,
                    "page": page,
                    "element": element,
                    "target": token,
                    "count": count,
                }
                for (attribute, page, element, token), count in sorted(
                    provenance_issues.items()
                )
            ],
        }
    staging_receipt = "receipt.json"
    if evidence:
        if any(name.casefold() == staging_receipt for name in evidence):
            staging_receipt = "staging-receipt.json"
        receipt["evidence"] = [
            {"path": name, "sha256": _sha256(data)} for name, data in evidence.items()
        ]
    package_files = {
        "returned.tei.xml": returned_bytes,
        staging_receipt: (json.dumps(receipt, indent=2) + "\n").encode(),
        **evidence,
    }

    stream.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=stream.parent, prefix=f".{doc_id}-") as temporary:
        package = Path(temporary) / doc_id
        package.mkdir()
        for name, data in package_files.items():
            (package / name).write_bytes(data)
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
            and {item.name for item in destination.iterdir()} == package_files.keys()
            and not any(
                item.is_symlink() or not item.is_file()
                for item in destination.iterdir()
            )
            and all(
                (destination / name).read_bytes() == data
                for name, data in package_files.items()
            )
        ):
            return destination, False
        raise ValueError(
            f"Conflicting or incomplete return already stored at {destination}"
        )


STAGING_ERRORS = (OSError, ValueError, etree.XMLSyntaxError, etree.RelaxNGParseError)


def stage_manifest(root: Path, manifest: Path) -> dict[str, object]:
    """Stage each manifest entry and report blocked cases without dropping later entries."""
    data = json.loads(manifest.read_bytes())
    if not isinstance(data, dict) or not isinstance(data.get("returns"), list):
        raise ValueError("The return manifest must contain a returns list")
    if not data["returns"]:
        raise ValueError("The return manifest lists no cases")

    results = []
    counts = {"staged": 0, "reused": 0, "blocked": 0}
    for index, entry in enumerate(data["returns"], 1):
        result = {"case": index}
        try:
            if not isinstance(entry, dict):
                raise ValueError("Each return manifest case must be an object")
            names = ("doc_id", "working_copy", "source_sha256", "purpose")
            if any(
                not isinstance(entry.get(name), str) or not entry[name]
                for name in names
            ):
                raise ValueError(
                    "Each return case needs doc_id, working_copy, source_sha256 and purpose"
                )
            baseline = entry.get("baseline", "entity-preview")
            evidence = entry.get("evidence", [])
            result.update(doc_id=entry["doc_id"], purpose=entry["purpose"])
            if not isinstance(baseline, str):
                raise ValueError("The baseline must be a string")
            result["baseline"] = baseline
            if not isinstance(evidence, list) or any(
                not isinstance(path, str) or not path for path in evidence
            ):
                raise ValueError("The evidence field must be a list of paths")
            path, created = stage_return(
                root,
                entry["doc_id"],
                manifest.parent / entry["working_copy"],
                entry["source_sha256"],
                entry["purpose"],
                baseline=baseline,
                evidence_paths=tuple(manifest.parent / path for path in evidence),
            )
            status = "staged" if created else "reused"
            result["package"] = str(path)
        except STAGING_ERRORS as error:
            status = "blocked"
            result["error"] = str(error)
        result["status"] = status
        counts[status] += 1
        results.append(result)
    return {"total": len(results), **counts, "cases": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--manifest", type=Path, help="JSON batch of return cases")
    selection.add_argument("--doc", help="Hersch document ID")
    parser.add_argument("--working-copy", type=Path, help="Exported editor TEI")
    parser.add_argument("--source-sha256", help="SHA-256 of the exact source")
    parser.add_argument("--purpose", choices=PURPOSES)
    parser.add_argument(
        "--baseline", choices=BASELINES, help="Working copy source stream"
    )
    parser.add_argument(
        "--evidence",
        action="append",
        type=Path,
        default=[],
        help="Adjacent JSON linked by a revision event, repeat once per file",
    )
    args = parser.parse_args()

    try:
        if args.manifest:
            if any(
                (
                    args.working_copy,
                    args.source_sha256,
                    args.purpose,
                    args.baseline,
                    args.evidence,
                )
            ):
                parser.error(
                    "--manifest cannot be combined with single-return arguments"
                )
            result = stage_manifest(ROOT, args.manifest)
            print(json.dumps(result, indent=2))
            return int(bool(result["blocked"]))
        if not all((args.working_copy, args.source_sha256, args.purpose)):
            parser.error("--doc requires --working-copy, --source-sha256 and --purpose")
        path, created = stage_return(
            ROOT,
            args.doc,
            args.working_copy,
            args.source_sha256,
            args.purpose,
            baseline=args.baseline or "entity-preview",
            evidence_paths=tuple(args.evidence),
        )
    except STAGING_ERRORS as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 1
    if created:
        print(f"OK: Staged return at {path}")
    else:
        print(f"OK: Identical return already staged at {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
