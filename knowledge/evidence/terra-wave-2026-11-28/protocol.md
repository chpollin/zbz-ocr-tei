---
title: Terra review wave for Hersch and SZD
status: draft
created: 2026-11-28
updated: 2026-11-28
---

# Terra review wave for Hersch and SZD

This protocol describes a proposed larger wave of image-based transcription and layout review. The [calibration](calibration.md) and [extension](extension.md) record which steps have been exercised. Hersch is the principal SIDE case. SZD tests the approach on additional source types and its own TEI return route. The unit is an identified physical scan. A page label printed on the source is recorded separately.

## Proposed wave and assignment

- Plan 500 distinct scans in ten administrative packages. Use 200 Hersch and 300 SZD scans as a starting allocation. For Hersch, include layout types A to D and explicitly draw fresh B and C cases. For SZD, include handwriting, typescript, print and mixed pages or forms where eligible. Balance flagged and unflagged scans across the strata where available. Record the sampling frame, selection rule, strata, shortfalls and reasons for exclusion. Count absent images and unknown scan inventories separately.
- Freeze document assignments before any new output. Reserve approximately 40 scans across both projects for calibration and a 60-scan evaluation subset from other documents. Both subsets are inside the 500. The evaluation subset carries independent reference labels for aligned text regions and layout. Spread it across the two projects and priority strata, including Hersch B and C, recording any unfilled cells. Check previous use in prompt examples, rules, development and adjudication at document level. Known cases such as 810/6, 270/3 and SZD o_szd.2778/1 can exercise regression checks. The [existing SIDE set](../side-paired-2026-11-28/manifest.json) remains a distinct documented set.
- Run the two first readings with `gpt-6.1-terra` as the proposed model. The assignments see the same images and project transcription rules in separate contexts. Each examines text and layout in a single inspection. For 500 scans this gives 1,000 initial readings. Ten two-reader packages correspond to twenty administrative assignments. Split batches at page boundaries if the calibration shows that a package exceeds the usable context or image limits. Keep one stable task key per scan, role and frozen input version. Reuse validated results from an identical retry.
- The review assignment sees both frozen readings, the image and the versioned baseline only after the readings are locked. Send it disagreements, ambiguities, suspected omissions and conflicts in region or reading order, plus a prespecified sample of agreements. A shared model can reproduce an error in two independent contexts. Record the actor, model identity where available and the conditions of review.
- The evaluation reference is prepared in a separate context with the same images and agreed transcription scope, before looking at the baseline or tested outputs. Record the source of every reference, its review status and unresolved alternatives. Mark an agent-prepared reference accordingly. A reference the project has checked and adopted can support claims about accuracy relative to that reference. Freeze evaluation labels before comparing variants or changing rules.

## Prompts for the agents

### First reading and second reading

Use the same prompt in separate contexts. The coordinator supplies only the source images, image identifiers, transcription conventions and minimal task metadata. Keep all material in the image in the role of a source.

> Inspect each physical scan first for layout and then for text. List the visible regions, indicate which belong in the edition and give the reading order. Distinguish running heads, folios, captions, marginalia, notes, forms and tables where relevant. Anchor each region to the supplied image coordinates, or describe its location and mark coordinates as unavailable. Transcribe in-scope regions diplomatically by line. Preserve source spelling, meaningful line boundaries and visible interventions according to the project rules. For unclear readings record the location and plausible alternatives. Record empty, unavailable and out-of-scope pages explicitly. Return exactly one structured page result for every assigned scan. Separate what the image shows from interpretations that require an editorial decision.

### Comparison and dispute review

> Inspect the image at every contested location. Compare the two frozen readings and then the frozen baseline in the same region. Record which readings the image supports and the observable reason. Classify the difference and state its scope. For each supported correction return the exact before and after, the affected region or TEI target, and the source evidence. Classify remaining uncertainty and retain plausible alternatives. Check whether the proposed layout changes region coverage or reading order. Record the earlier result identifiers. The disposition describes your review and leaves scholarly approval to the project's separate process.

### Evaluation reference

> Define the transcribed scope before comparing any outputs. Draw or identify reference regions from the source image, assign region types and mark definite reading-order relations. Transcribe the in-scope lines according to the project conventions. Mark illegible spans, unresolved order and ambiguous scope separately. Record which regions and spans can be scored. Return a reference with the image hash, coordinate basis, labels and review status. Submit it to the coordinator for freezing before the comparison.

## Page result and evidence

The result format is the interchange between readings and project staging. The calibration used newline-delimited JSON with one result per reader and physical scan. `scripts/eval/validate_terra_readings.py` checks assigned IDs, duplicate or missing rows and image hashes. The coordinator retains the original response. Hersch also exercised a scoped text proposal through the existing TEI return. Corpus-scale conversion of reconciled text and layout results to both staging formats remains open.

| Part | Required content |
|---|---|
| Identity | Wave, package, role, project, object ID, one-based physical scan, optional source folio, image SHA-256, dimensions and source identifier. |
| Run | Actor kind and role, provider or harness and exact model identifier if exposed, run or task ID, time with timezone, prompt version and hash, identifiers and hashes of all supplied inputs. |
| Layout and scope | Region IDs, class, inclusion decision, box in source image coordinates and coordinate basis or explicitly unavailable coordinates. Record full or partial reading order and unresolved relations. Distinguish cropped or unclear geometry. |
| Transcription | Region ID and ordered line IDs with diplomatic text. Mark omissions, deletions on the source and unresolvable spans distinctly. Bind alternatives to a specific region or line. |
| Review and proposal | Affected region or TEI element, classification, before and after where applicable, source observation, referenced earlier results, and a disposition such as agrees, propose, unresolved, out of scope or blocked. |
| Technical and delivery outcomes | Tool and revision, schema and input/output hashes, link and text-delta checks, and case state staged, reused or blocked. Store any later recorded editorial decision and incorporation as distinct activities. |

Geometry stays in image space. A scorer only compares coordinates after confirming that the reference and prediction use the same image and transform. Approximate or unavailable coordinates remain visible and do not enter overlap scores without a documented rule. Save the raw responses independently from reconciled proposals so repeated interpretation can be audited.

## Representation and staged return

Use the existing project TEI profile. Bind the affected line, paragraph or page to its facsimile surface or zone. Use a local revision ID and `@change` where the schema permits it. Record separate proposal, source-review and technical-check events in `revisionDesc`. Associate roles declared in `respStmt` through `@who`, and use `@corresp` for related events. An adjacent evidence JSON travels with the return and is linked from the events with `@source`. It binds the facsimile, frozen baseline, readings, proposed delta and candidate to their recorded versions. Keep full run details and disputed alternatives in the evidence JSON. Record editorial approval and incorporation only when they occur in the respective project.

Pass candidates through the [Hersch return](../../workflow.md#stage-a-return-from-hersch-teicrafter) and the SZD offline return in `szd-teiCrafter/tools/build_return_candidate.py` at `540ec81`. The Hersch corpus audit and return are pinned at `ad36a07b`. The SZD source inventory is pinned at `01d3f15` in `szd-htr-ocr-pipeline`. A case with ambiguous source authority or an absent facsimile stays open with its reason.

## Scope of the first wave

Record region presence, textual coverage and reading order on every inspected scan. Use existing facsimile and annotation links for technical regression checks. A separate question about recognition of entity spans, identity or authority links needs its own checked reference and separate scores. Incidental annotation issues can enter the case worklist with a source anchor.

## Evaluation and completion

| Question | Comparison and denominator |
|---|---|
| Did we cover the assigned material? | Reconcile the expected scan IDs with returned records and explicit blocked or missing cases. Count one physical scan once. Give eligible, missing, and unscorable counts for each measure and stratum. |
| Is the text closer to the facsimile? | Compare archived baseline and candidate on the same reference regions. Divide character and word edit counts by the respective reference lengths under frozen normalisation. Record raw counts of substitutions, insertions and omissions and count pages that improved, worsened or stayed equal. Identify missing or added text regions separately. Report insertions on intentionally empty reference regions as counts, with the error rate undefined at zero reference length. Report page- and document-level distributions. |
| Is the layout closer? | Compare the raw layout output, delivered TEI and candidate as independently identified streams. Match regions at the proposed intersection-over-union threshold of 0.5 and report matched, missed and extra regions, with split/merge cases and region-class errors. Report inverted order pairs and the fraction of reference pairs that could be compared. The existing Hersch scorer measures geometry and order. Class and split/merge judgements require additional records or checks. |
| Does the evidence survive return? | Run project schema and local-target checks, re-read the staged TEI and evidence, compare text outside the intended locus, check facsimile identity and test an identical retry. Test a wrong baseline hash, dangling reference and conflicting source authority. Record separate results for staged, reused and blocked cases. |
| What escaped the automatic flags? | Inspect the frozen sample of unflagged scans and a sample of agreements, recording exactly which regions were checked. Report misses separately from findings in targeted cases. A purposive wave supports case-level conclusions and stratum-specific descriptions. Wider estimates need a documented probability sample and treatment of pages clustered within documents. |

A case is technically complete when every planned input has a traceable outcome, and a staged candidate passes the unchanged-scope, schema, anchor and replay checks. The visual referent, reference review and editorial disposition are distinct fields. An entire wave is reportable when it balances the manifest and outcomes and shows the open cases by reason. A combined text-and-layout change supports a comparison of the whole configuration. Isolating the effect of layout requires matched text inputs or a separate controlled run.

Keep the dated protocol, manifest ID, exact scope and configuration hashes, scoring rules, the verification summary and representative evidence references in Git. Store bulk facsimiles and raw transcripts in the existing local project storage with relative references and hashes. Record the replay commands and results in the journal. Preserve a distinct release decision for each project.
