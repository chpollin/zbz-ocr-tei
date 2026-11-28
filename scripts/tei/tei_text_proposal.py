"""Create one bounded Hersch TEI text proposal for the existing staged return.

The supplied JSON names an exact substring inside one existing paragraph or
segment and binds delivery and evidence to the physical scan. The adapter
writes an isolated candidate and its receipt. It changes no delivery state.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree

from scripts.config import PROJECT_ROOT, TEI_NS
from scripts.tei.tei_editor_return import _check_boundaries, _parse

TEI = f"{{{TEI_NS}}}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _single(nodes: list, label: str) -> etree._Element:
    if len(nodes) != 1:
        raise ValueError(f"Expected one {label}, found {len(nodes)}")
    return nodes[0]


def _replace_text(target: etree._Element, before: str, after: str) -> None:
    slots = [
        (node, part)
        for node in target.iter()
        for part in ("text", "tail")
        if not (node is target and part == "tail")
        and before in (getattr(node, part) or "")
    ]
    if len(slots) != 1:
        raise ValueError("The original reading must occur in exactly one text node")
    node, part = slots[0]
    content = getattr(node, part)
    if content.count(before) != 1:
        raise ValueError("The original reading is ambiguous at the target")
    setattr(node, part, content.replace(before, after, 1))


def build_candidate(
    root: Path, proposal: dict, source_record: bytes
) -> tuple[bytes, dict]:
    """Build a working copy from an exact, document-local reading proposal."""
    doc = proposal.get("doc_id")
    scan = proposal.get("scan")
    label = proposal.get("proposal_id")
    date = proposal.get("when")
    before = proposal.get("before")
    after = proposal.get("after")
    if (
        not isinstance(doc, str)
        or not re.fullmatch(r"[1-9][0-9]*", doc)
        or type(scan) is not int
        or scan < 1
        or not isinstance(label, str)
        or not re.fullmatch(r"[a-z][a-z0-9-]{0,48}", label)
        or not isinstance(date, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)
        or not isinstance(before, str)
        or not before
        or not isinstance(after, str)
        or before == after
    ):
        raise ValueError("Invalid document, scan, proposal ID, date or text change")
    path = root / f"output/tei_final/{doc}_final.xml"
    image = root / "docs" / "images" / doc / f"{doc}_p{scan:03d}.png"
    original = path.read_bytes()
    schema_bytes = (root / "data/schema/zbz_hersch.rng").read_bytes()
    image_hash = _sha(image.read_bytes())
    baseline_hash = _sha(original)
    if baseline_hash != proposal.get("baseline_sha256") or image_hash != proposal.get(
        "image_sha256"
    ):
        raise ValueError("The baseline or physical source image changed")
    if (
        not isinstance(proposal.get("source_review"), str)
        or not proposal["source_review"].strip()
    ):
        raise ValueError("The proposal needs a source-review description")
    tree = _parse(original, "Delivery XML")
    baseline = _parse(original, "Baseline XML")
    surface = _single(
        [
            node
            for node in tree.iter(TEI + "surface")
            if any(
                graphic.get("url") == image.name
                for graphic in node.findall(TEI + "graphic")
            )
        ],
        "surface for the physical scan",
    )
    surface_id = surface.get(XML_ID)
    target_id = proposal.get("target_facs")
    if not isinstance(target_id, str) or target_id not in {
        "#" + z.get(XML_ID) for z in surface.iter(TEI + "zone") if z.get(XML_ID)
    }:
        raise ValueError("The proposed target does not belong to the source scan")
    body = tree.find(f"{TEI}text/{TEI}body")
    if body is None:
        raise ValueError("Delivery XML has no body")
    target = _single(
        [
            node
            for node in body.iter()
            if node.get("facs") == target_id and node.tag in {TEI + "p", TEI + "seg"}
        ],
        "text element at target zone",
    )
    target_before = "".join(target.itertext())
    if target_before.count(before) != 1:
        raise ValueError(
            "The supplied before reading is missing or repeated at the target"
        )
    _replace_text(target, before, after)
    if "".join(target.itertext()) != target_before.replace(before, after, 1):
        raise ValueError("Unexpected change outside the requested text span")
    titles = tree.find(f"{TEI}teiHeader/{TEI}fileDesc/{TEI}titleStmt")
    revisions = tree.find(f"{TEI}teiHeader/{TEI}revisionDesc")
    if titles is None or revisions is None:
        raise ValueError(
            "Expected delivery header with title and revision descriptions"
        )
    identifiers = {node.get(XML_ID) for node in tree.iter()}
    proposed = f"change-{label}"
    checked = f"check-{label}"
    reviewed = f"review-{label}"
    agent = f"resp-{label}-proposal"
    validator = f"resp-{label}-validation"
    reviewer = f"resp-{label}-source-review"
    if {proposed, checked, reviewed, agent, validator, reviewer} & identifiers:
        raise ValueError("Proposal identifiers already exist")
    target.set("change", " ".join([*target.get("change", "").split(), f"#{proposed}"]))
    for identifier, desc in (
        (agent, "Prepare an image-reviewed text proposal"),
        (reviewer, "Image review described in the linked source record"),
        (validator, "Deterministic validation of the scoped XML change"),
    ):
        stmt = etree.SubElement(titles, TEI + "respStmt", {XML_ID: identifier})
        etree.SubElement(stmt, TEI + "resp").text = desc
        etree.SubElement(stmt, TEI + "orgName").text = "DHCraft"
    attributes = {"when": date, "facs": f"#{surface_id}", "source": "evidence.json"}
    edit = etree.SubElement(
        revisions,
        TEI + "change",
        {**attributes, XML_ID: proposed, "who": f"#{agent}", "status": "proposed"},
    )
    edit.text = "Prepared a bounded text proposal from the recorded source comparison."
    review = etree.SubElement(
        revisions,
        TEI + "change",
        {
            **attributes,
            XML_ID: reviewed,
            "who": f"#{reviewer}",
            "corresp": f"#{proposed}",
        },
    )
    review.text = proposal["source_review"]
    check = etree.SubElement(
        revisions,
        TEI + "change",
        {
            **attributes,
            XML_ID: checked,
            "who": f"#{validator}",
            "corresp": f"#{proposed}",
        },
    )
    check.text = "Checked the scoped text delta, local references and project RelaxNG."
    _check_boundaries(baseline, tree)
    schema = etree.RelaxNG(_parse(schema_bytes, "Project schema"))
    if not schema.validate(tree):
        raise ValueError(
            f"Candidate schema validation failed: {schema.error_log.last_error}"
        )
    working = etree.tostring(tree, encoding="UTF-8", xml_declaration=True)
    return working, {
        "proposal": proposal,
        "proposal_sha256": _sha(source_record),
        "baseline_sha256": baseline_hash,
        "image_sha256": image_hash,
        "candidate_sha256": _sha(working),
        "schema_sha256": _sha(schema_bytes),
        "editorial_status": "not-assessed",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposal", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        source = args.proposal.read_bytes()
        proposal = json.loads(source)
        if not isinstance(proposal, dict):
            raise ValueError("Proposal must be a JSON object")
        candidate, receipt = build_candidate(PROJECT_ROOT, proposal, source)
        if args.out_dir.exists() or args.out_dir.is_symlink():
            raise ValueError("The candidate directory already exists")
        with TemporaryDirectory(dir=args.out_dir.parent) as temporary:
            package = Path(temporary) / "proposal"
            package.mkdir()
            (package / "candidate.tei.xml").write_bytes(candidate)
            (package / "evidence.json").write_text(
                json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            package.rename(args.out_dir)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
