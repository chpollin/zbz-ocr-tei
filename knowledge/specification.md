---
title: Specification
project:
  name: zbz-ocr-tei
  repository: https://github.com/chpollin/zbz-ocr-tei.git
method:
  name: Promptotyping
  url: https://dhcraft.org/Promptotyping/
template:
  name: Vorlage Specification
  version: 0.3
  url: https://dhcraft.org/Promptotyping/promptotyping-document/specification
status: complete
language: en
version: 1.0
created: 2026-07-07
updated: 2026-12-25
authors: [Christopher Pollin]
related: [project, tei-mapping, pipeline, workflow, verification, decisions]
---

# Specification

What the system must do and how fulfillment is checked. This document consolidates the
normative requirements that were previously spread across the constitution (CLAUDE.md),
the decision register, the editorial guidelines and the schema. The register
[decisions.md](decisions.md) keeps the dated provenance of every decision; this document
states the current binding requirement and points to the register entry. On conflict, the
newest ratified register entry wins and this document is updated to match.

## Sources of authority

1. ZBZ editorial guidelines (`data/source/guidelines/`, immutable input; E49).
2. Project schema `data/schema/zbz_hersch.rng` (E48/E49, extended E68), the formal
   contract every delivered TEI must satisfy.
3. Decision register [decisions.md](decisions.md), with the dated rationale and the
   rejected alternatives.
4. This document, the consolidated requirement view.

## System requirements

- R-OCR: every delivered PDF page receives OCR text from the base text layer engine;
  alternative engines produce benchmark artifacts only (E64). Which engine holds that
  role, and how the delivered corpus is reproduced, is stated in
  [pipeline.md](pipeline.md), deployment section.
- R-LAYOUT: every page receives a layout analysis (regions with bounding boxes) from
  Docling with Gemini QA (E19/E20, E25/E26/E31).
- R-PAGE-XML: PAGE-XML plus METS is generated as a parallel export for the Transkribus
  round trip (E13, E81). The TEI generator reads layout and OCR directly (E22), so this
  export stays outside the TEI path.
- R-TEI: each document has exactly one final TEI in `output/tei_final/`, the single
  source of truth of the delivered data (E43), produced by the unified pipeline
  (E22/E32) and mirrored, never hand-edited in the mirror.
- R-SCHEMA: every final TEI validates against `zbz_hersch.rng`; test-gated (E68).
- R-CONFORMITY: the ZBZ conformity rules Z1 to Z6 and Z8 hold corpus-wide; the entity
  rules Z1 to Z4 and Z8 become sharp only on curated inline-GND output (E88; lesson L14).
- R-READING-ORDER: generated block order follows the canonical column- and band-aware
  reading order (E90). Validator warning W19 scopes legacy deviations in the delivered
  corpus; machine reordering of that corpus was tested against the 25 references and
  refuted (E99, no document improved and nine degraded), so flagged pages are corrected
  page-wise and facsimile-verified through `tei_reading_order_fix`.
- R-STATUS: every document carries a per-stream workflow status
  (`unverifiziert` | `in_arbeit` | `verifiziert`; E66/E67/E77) whose transitions are
  human-only, with provenance history in the per-object manifest and deterministic
  projection into the TEI `<revisionDesc>` at handover (E66).
- R-BLANK: safe blank pages are marked as `<pb type="blank"/>` (E63/E65).
- R-PBN: `pb@n` carries the printed page number in square brackets where footer
  detection, interpolation, or a stable scan-to-print offset supports it; pages
  without a reliable signal keep the unbracketed scan number (E94, ratified
  2026-07-07; applied corpus-wide by `tei_pb_folio`, executed with E94/E95, backup
  in `output/_backup_pre_pb_folio/`).
- R-PERSISTENCE: every viewer save writes the payload canonically to `output/` and
  mirrors it to `docs/data/`, so both the pipeline and the server-less viewer see the
  same state (E72/E78/E79).
- R-HEADER: header enrichment from Alma is ZBZ domain (E76, O8); the pipeline states in
  the header only what its own sources support.
- R-ENTITY: entity markup comes from a deterministic closed-world matcher against the
  curated ZBZ entity list and is written read-only to `output/entity_preview/`;
  `output/tei_final/` stays entity-free until an operator releases the stock run (M7).
  The world is closed by decision, so only identifiers present in the curated list can
  reach a mark, and an unlisted name travels through the proposal channel instead of
  becoming markup. Which surfaces are eligible for a mark, which tier a hit belongs to and
  which zones are excluded is the marking scope defined in
  [tei-mapping.md](tei-mapping.md), which owns the entity target model together with the
  `ref` pattern and the attribute vocabulary. Every preview mark carries `@resp` and
  `@source`. The former distinguishes deterministic matching, agent review, agent
  annotation, independent LLM review and person-bound editorial verification; the latter
  names the producing matcher rule. Entity marks carry no `@cert` because an ordinal token
  does not identify the evidence path (E105-E131). Agentic promotion remains a preview-only
  operation, accepts only GND identifiers supplied in the bound candidate set, preserves
  text byte-equivalence and must validate against the project schema.

## Quality measurement

The quality measure for the delivered text is the fidelity CER against the 25
ground-truth reference TEIs, calibrated against the print-OCR literature (E80), since the
corpus is print and the Transkribus quality bands come from HTR practice. The method is
binding since the correctness wave (E70/E73) and is defined in full in
[methodology.md](methodology.md), CER measurement section, which owns the CER formula, the
decomposition of edit operations into fidelity and scope with its threshold, the TEI
extraction rules and the normalization regimes. The requirements this document holds are
the following.

- Every published CER value rests on a document-level full-text comparison against
  the reference and is decomposed into a fidelity share and a scope share. Pipeline
  text beyond the selective reference transcription therefore appears as its own
  share and leaves the fidelity figure untouched.
- Every published point estimate carries a confidence interval from a percentile
  bootstrap with the document as the resampling block, B=10000 and seed 42, because
  the CER distribution is skewed. The pipeline gain over raw OCR uses a paired
  bootstrap on per-document deltas (Du 2025, arXiv:2511.19794).
- Four normalization regimes (`raw`, `nfc`, `nfc_hyphen`, `nfc_hyphen_case`) and a
  frequency-based HCPR adaption for diacritic preservation (Levchenko 2025,
  arXiv:2510.06743) are published in parallel.
- Selection-bias diagnostics (chi-square and Kolmogorov-Smirnov tests of the
  reference subset against the corpus) are published alongside the values, and
  the known deviation in character volume is disclosed with them.
- Corpus-wide, the dictionary hit rate (`quality_proxy`, after Stroebel et
  al. 2022) is a plausibility bound. Its composite estimator does not
  generalize (negative LOOCV R^2), so every display labels it an estimate.
- LLM stability, the run-to-run variance of the non-deterministic OCR and
  refinement stages, is measured (5 docs x 3 runs, E100); the `stability` block of
  `docs/data/cer_statistics.json` carries the per-document spread and reads
  `status: measured`.

Every published figure names its method. The measured values live,
deterministically regenerable with seed 42, in `docs/data/cer_statistics.json`
(rendered by `docs/methode.html`) and are reported in `docs/project-report.md`. How every
published claim was verified, and which findings stayed open, is in
[verification.md](verification.md).

## Validation rule catalog

`tei_validator` applies three rule layers to `output/tei_final/`, the source of truth. The
first two run in the default pass, the third under `--conformity`.

1. Blocking errors R1 to R7, the RelaxNG schema plus the project rules. R1 root
   `type="naegeli"`, R2 teiHeader present, R3 body present, R4 at least one div,
   R5 div `@type` from the valid set and every div carrying `@type` or `@n`, R6
   note with `@place`, R7 no `<figure>` inside `<p>`.
2. Warnings, informative curation signals that never block, numbered W1 to W7
   and W11 to W19. W1 language code "und", W2 empty title or author, W3
   facsimile/pb mismatch, W4 empty div, W5 text volume below 50 chars/page, W6
   missing lb, W7 graphic without url, W11 too many top-level divs sharing the
   same `@n`, W12 footnote without `@n`, W13 footnote xml:id pattern, W14
   back/div types, W15 div with `@type` and `@n` (exclusive), W16 figure without
   xml:id, W17 empty speaker (curation slot), W18 foreign `@xml:lang` not
   normalized to ISO 639-2/T, W19 page reading order not canonical (E90).
3. ZBZ conformity (`zbz_conformity.py`, inline-GND model, E88), the guideline
   rules a RelaxNG cannot express.

| Rule | Requirement | Severity |
|---|---|---|
| Z1 | entity `@ref` must be `GND:...` | violation |
| Z2 | no foreign authority file (GeoNames/Wikidata) | violation |
| Z3 | no places/events as entities, only person/organization/work | violation |
| Z4 | no standOff register, no `<name ref>` mention (inline GND) | violation |
| Z5 | rendering vocabulary only from `{#b,#i,#u,#g,#sup,#sub,#k}` | violation |
| Z6 | `<pb>` with `@facs` and `@n` | violation |
| Z8 | entity without GND reference = curation gap | advisory |

The entity rules Z1 to Z4 and Z8 turn sharp only on curated inline-GND output,
because the delivered corpus is entity-free (lesson L14); Z5 and Z6 bind on the
real corpus today. One guideline self-contradiction (entity markup inside
captions) is an open ZBZ question (O27).

One class of defect stays below this catalog. Footnotes that the generator turned into body
text outside the verified candidate set, and body text demoted to a note below the
verification threshold, are a standing curation risk that no rule flags; the evidence and
the verification history of the demotion runs are in [verification.md](verification.md).

## Gates

| Gate | Check | Requirement |
|---|---|---|
| Schema | `pytest tests/test_tei_schema.py` | R-SCHEMA |
| ZBZ conformity | `pytest tests/test_zbz_conformity.py`, `tei_validator --conformity` | R-CONFORMITY |
| Validator warnings | `tei_validator --all` (non-blocking curation signals) | R-TEI, R-READING-ORDER |
| Corpus audit | `python -m scripts.eval.corpus_audit` (funnel + drift check) | corpus claims |
| Reading-order evidence | `reading_order_audit` (triage), `tei_reading_order_fix` (page-wise instrument, dry-run default); the machine rollout was refuted and its preview instrument removed in the 2026-08 refactoring, evidence in [decisions.md](decisions.md) E99 | W19 curation basis |
| Full suite | `python -m pytest` (CI gate on every push) | all of the above |

What the full suite guarantees, which part of it survives a fresh clone and which classes
of defect it deliberately leaves uncovered, is described in
[verification.md](verification.md), quality assurance section. The invocations stay in
[CLAUDE.md](../CLAUDE.md).

## Epics and user stories

An agent wrote these stories, US-01 on 2026-11-28 and the others on 2026-12-25. They rest
on the commission in [project.md](project.md), the known problem cases and curation rules of
this repository, and the open points in [decisions.md](decisions.md), plan section. Neither
the ZBZ project team nor another researcher has stated or confirmed one of them.
[decisions.md](decisions.md), plan section, records that feedback from ZBZ is unavailable in
this project phase, so the occasion for an adoption is open.

"Today" was read from code and documents on 2026-12-25 without running tests or the viewer.
The work packages of the project, which stood here as epics A to E, follow in
[Work packages](#work-packages).

Edition researcher. Reads the writings of Jeanne Hersch as sources, quotes them and asks whom
and what they discuss. Knows that a transcription can differ from the print and needs to see
where. The repository serves this person indirectly, since the public edition is built at
ZBZ. Evidence: US-01, "Subject" and "Limits" in [project.md](project.md), data section.

Editor at ZBZ. Prepares the edition from the delivered TEI, knows the editorial guidelines
and decides at the facsimile what the page says. Evidence: "Delimitations" and
"Responsibilities" in [project.md](project.md), "The Viewer" in [workflow.md](workflow.md).

### Can this passage be relied on?

The delivered text comes from machine recognition, layout analysis and later corrections. Its
verification against the page is a task of ZBZ and is recorded for each document.

#### Proposed story for correction evidence

ID: US-01

*As an edition researcher, I want to open a changed passage at its physical scan and see the input, proposed change, review and version of the edition that contains it, so that I can assess the passage and cite the corresponding version.*

Acceptance criterion: The acceptance example starts from the delivered TEI anchor and resolves to the identified scan or region. It exposes the input and output hashes, the script and its revision or the model deployment and run settings, the selected text, the review evidence and the actor responsible for the decision. The record shows whether the candidate was incorporated, held or rejected. A schema check, an agent's reading and an editorial decision appear as separate events. When evidence is missing or readings conflict, the example shows that status and any available alternatives.

For an evaluation of correction quality, compare outputs on the same scans and the same transcribed regions against a reference prepared before viewing those outputs. Freeze input and reference versions, record prior document exposure, and show uncertainty in the reference readings. Report improvements, unchanged passages, regressions and omissions by document alongside any aggregate. See [the dated evidence and cases](verification.md#scan-linked-correction-evidence-28-november-2026).

Status: proposal (agent), 2026-11-28, occasion open.

Today: partly. Dated case records document this chain for single scans
([verification.md](verification.md#scan-linked-correction-evidence-28-november-2026)). The
viewer shows page and text side by side and the last status change of a stream
(`docs/assets/js/viewer-status.js`). The editing log per object and its display in the viewer
are open milestones of phase B in [decisions.md](decisions.md), plan section.

Derivation:

- journal, session 111
- phase B in [decisions.md](decisions.md), plan section

#### US-02 How far a text has been checked

*As an edition researcher, I want to know before quoting whether someone has read this text
against the page and which errors I have to expect, so that I can decide where I must consult
the scan myself.*

Acceptance criterion: For a chosen text the researcher states whether a person has checked
its transcription, who recorded this and when, and whether a measured error rate exists for
this text or only for the reference documents.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. The corpus overview shows the status of recognition, layout and TEI for each
document (`docs/assets/js/catalog.js`), and the viewer adds initials and time of the last
change (`docs/assets/js/viewer-status.js`). The status covers a whole document, so it does not
say which pages of a long text were read. Error rates exist for the reference documents on
the method page and are not shown at the text.

Derivation:

- R-STATUS
- "Quality measurement" above

### What does the printed page say, and in which order?

Columns, interviews and footnotes carry meaning that a line-by-line transcription loses.

#### US-03 The order of a two-column page

*As an editor at ZBZ, I want to see at the facsimile where the text of a page jumps between
columns and put it in the order of the print, so that the argument can be followed and quoted
as it was published.*

Acceptance criterion: The editor finds the suspect pages of a document, corrects one at the
facsimile and reads the corrected text in the order of the printed columns, with wording
unchanged.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. The layout editor changes the order of regions beside the facsimile
(`docs/assets/js/layout-editor.js`). The viewer does not show which pages warning W19 flags,
and the corrected order reaches the TEI only through commands run by hand
([workflow.md](workflow.md), round-trip section).

Derivation:

- R-READING-ORDER, E99
- work packages B and C

#### US-04 Who speaks in an interview

*As an editor at ZBZ, I want to assign each contribution in an interview to its speaker, so
that nobody quotes the interviewer's words as Hersch's.*

Acceptance criterion: In a chosen interview every contribution names its speaker or is marked
as undecided, and the editor has checked each assignment at the facsimile.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. Empty speaker slots are reported by warning W17 on the command line. In the
viewer the editor can fill them in the XML of the document, without a list of the open places
(`docs/assets/js/transcription-editor.js`).

Derivation:

- W17 in the validation rule catalog above
- work package B

#### US-05 A record of what was read

*As an editor at ZBZ, I want to record which pages I have read against the facsimile, so that
a colleague continues where I stopped and nobody takes unread pages for checked ones.*

Acceptance criterion: A second editor opens the document and names the checked and the
unchecked pages and the person who checked them.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. Initials, time and status are recorded for each stream of a document
(`docs/assets/js/viewer-status.js`). There is no record per page. A page strip with status
markers is noted as an idea in [decisions.md](decisions.md), plan section.

Derivation:

- R-STATUS
- work package B

### Whom and what does Hersch discuss?

The writings name persons, organisations and works, often by surname or short title only. A
wrong identification would place a person in a debate they had no part in.

#### US-06 Every text that mentions a person or a work

*As an edition researcher, I want to find the texts in which Hersch mentions a person or a
work and read each mention in its context, so that I can trace how she engages with them over
the years.*

Acceptance criterion: For a chosen name the researcher opens each mention at its passage,
sees the year of the text, and knows which mentions are uncertain and that names outside the
curated list are missing.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. The entity overview lists the texts for every person, organisation and work of
the curated list and separates marked from uncertain mentions
(`docs/assets/js/entity-overview.js`). Its links name only the document, so the
passage has to be looked for, and the list of texts under a name shows no year. The marks exist in a
preview and not in the delivered TEI.

Derivation:

- R-ENTITY
- "The Viewer", entity layer, in [workflow.md](workflow.md)

#### US-07 An uncertain identification

*As an editor at ZBZ, I want to decide at the page which bearer of a name is meant or leave
the question open, so that the edition identifies only persons for whom the text gives
grounds.*

Acceptance criterion: At an uncertain mention the editor sees the possible persons and the
reason for the doubt, records a decision or its absence, and finds it again on the next
visit.

Status: proposal (agent), 2026-12-25, occasion open.

Today: partly. The viewer names the possible bearers and the reason for the doubt
(`docs/assets/js/viewer-entities.js`). A decision cannot be recorded there. The channel for it
is an open operator question in [decisions.md](decisions.md), plan section.

Derivation:

- R-ENTITY
- work package D

### What the epics leave out

A full-text search over all writings does not exist, since the corpus overview searches
identifiers, titles, authors and descriptions. No document of this repository records a need
for it, and the public edition belongs to ZBZ. It therefore stands here as an observation and
not as a story.

## Work packages

The following packages structured this section before 2026-12-25 under the name of epics. They
keep their labels and wording, because [project.md](project.md) refers to Epic D. They
describe delivery, curation and measurement as work of the project. B and C overlap in the
W19 worklist. B names it among the tasks in the viewer, and C holds the binding procedure for
it.

- Epic A, delivery, is done. As ZBZ, I receive schema-valid TEI plus OCR, layout, and
  PAGE-XML for every delivered PDF, so edition work starts from data instead of scans.
  Content verification is tracked per stream under R-STATUS and is ZBZ's task.
- Epic B, curation. As a ZBZ curator, I open a document in the viewer, see facsimile,
  layout, text, and TEI side by side, correct layout or text, save once, and the status
  pill records my verification step with provenance. The stories are correcting the
  reading order on flagged pages (W19 worklist), resolving empty speaker slots (W17),
  confirming blank pages and reviewing the residual reading-order pages at the facsimile.
- Epic C, reading-order curation (E99). The corpus-wide machine rollout was tested and
  refuted, so as a ZBZ curator I work the W19 worklist page by page at the facsimile and
  release each verified fix through `tei_reading_order_fix`; the gates of the table above
  must stay green.
- Epic D, teiCrafter handover. As an annotator, I receive TEI stable enough for control
  and inline-GND annotation in teiCrafter; the entity gate Z1 to Z4 turns sharp on that
  output. The epic runs cross-lane and awaits the teiCrafter output-model switch; the
  handover contract and its open points are in [project.md](project.md), integration
  section.
- Epic E, measurement. As the project lead, I can cite the fidelity CER with a variance
  band, the run-to-run stability of the pipeline being measured (E100), and reproduce
  every published figure from a command.

## Scope

The pipeline delivers four streams per object, the OCR text layer, the layout analysis with
its PAGE-XML export, the final TEI in `output/tei_final/`, and the read-only entity preview.
What the delivered TEI asserts derives from the OCR and layout streams and answers to the
schema and the rule catalog above. Three decisions bound that scope and assign the
remainder.

- Header enrichment from Alma, including the MMSID (O8), and editorial subject headings
  (O13) belong to ZBZ (E76). The contract is in [project.md](project.md), integration
  section, the decision state in [decisions.md](decisions.md), plan section.
- Entity markup lives in the preview layer. Writing marks into the delivered TEI is the
  operator-gated stock run, planned as M7 in [decisions.md](decisions.md), plan section.
- `front`, `back`, cross-page `anchor` and `unclear` are set during curation in the viewer
  against the facsimile (E83), because their source signals are either document-level or
  per-character judgments the page-wise generator cannot make. The markup rule and the
  reason per case are in [tei-mapping.md](tei-mapping.md).

Forward-looking requirements, the open frontend findings and the milestones behind them are
in [decisions.md](decisions.md), plan section.
