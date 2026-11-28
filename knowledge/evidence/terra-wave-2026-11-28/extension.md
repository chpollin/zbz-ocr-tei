---
title: Extended Terra calibration and reference preparation
status: complete
created: 2026-11-28
updated: 2026-11-28
---

# Extended Terra calibration and reference preparation

The [first calibration](calibration.md) covered eight scans. This extension locked 32 additional physical image IDs, four scans for each Hersch layout stratum and sixteen SZD scans across confirmed, unflagged and coverage-signal groups. Each of two isolated GPT-6.1 Terra contexts returned a region outline and a scoping or reading decision for the first complete line in the primary region. A third source-only reading covered eight prespecified scans. Images and model responses remain local.

The entry validator checks each response and the current image against the manifest hash, reports duplicate, absent and invalid rows, and keeps reader uncertainty and unresolved scope explicit. It compares NFC and whitespace-normalized lines, coarse layout classes and the literal sequence of region labels. The labels are a review signal. A difference can concern granularity or paratext without changing the reading order of the main text.

| Korpus | Paired scans | Both returned a nonempty line | Matching normalized line | Same coarse layout class | Full agreement without recorded uncertainty |
|---|---:|---:|---:|---:|---:|
| Hersch | 16 | 12 | 12 | 15 | 3 |
| SZD | 16 | 9 | 7 | 15 | 2 |

All 64 returns were accepted by the input checks. The strict comparison routes 27 of 32 pairs to review. On a typescript, one reader chose the contract heading and the other chose the first body line. The third reader independently recorded the heading and its relation to the body. Such cases need two distinct location labels before text scoring. On an SZD reverse page, the source readers identified mirror show-through and gave no reading. These are calibration results on selected regions, with no corpus-level accuracy estimate.

## Reference preparation and scoped comparison

The [Hersch B/C candidate manifest](hersch-bc-candidate-manifest.json) retains four B scans from distinct documents and two conditional C scans of one document. The C document has prior entity evidence on another scan. See [selection and exposure](hersch-bc-selection.md). The source-only pass produced provisional column, page and caption boundaries for all six. The regions and line readings require independent confirmation before evaluation. Keep these documents separate from the calibration.

The local SZD freeze preserves 329 physical scan records across 63 objects with human-set status (61 `approved`, two `gt_verified`). For 239 of the 240 text pages, a local image matched the stored scan ID and was hashed at freeze. The original HTR record does not carry a hash for checking historical image identity. The original transcription survives separately where it was archived. The other baseline field is an inference from unchanged acceptance and is labelled as such.

A separate image-only Terra run read six short SZD pages whose original text was archived. After the reading, five selected regions could be aligned unambiguously to the confirmed text and original, covering 324 reference characters. Four had fewer character edits than the archived output. One matched in both output streams. The five observed regions had 49 original edits and zero Terra edits, with most edits due to an omitted stamp and a missing printed date label. An unresolved handwritten catalogue title stays unscored. Region selection after image reading, short excerpts and prior development exposure limit the result to these observations.

A [replay with the SZD project normalizer](https://github.com/chpollin/szd-htr-ocr-pipeline/blob/71105215644898cbd1adbafafa98ac4178dd5bcd/knowledge/transcription-verification.md#gepaarter-vergleich-auf-eingefrorenen-textregionen) used the same five selected regions. It counted 326 normalized reference characters, 51 archived HTR edits and four edits in the new reading. Three regions improved, one was unchanged and one worsened. The earlier exploratory count used a different normalization. These figures are a paired comparison of selected regions against human-collated model transcriptions.

## TEI return

The SZD pilot for physical scan 143/161 stages the five printed table headers and a gap for the undelivered part of the transcription. It preserves the source version, ordered pages, facsimile and other document text. The output records its proposal, source review and technical check separately. The real offline return found the unique source record and the replay reused the candidate. Its status is draft.

The Hersch bounded adapter was exercised on the known 1060/8 text proposal. Its target is a zone of the hashed source image. It changes exactly one text occurrence, records the proposal and review, validates RelaxNG and passes the existing staged return. The original delivery hash was checked again afterward. These tests use isolated working copies.

This extension completes the planned calibration count of approximately forty scans for workflow and scope testing. The prospective evaluation still needs its independent labels and matched regions. Report the SZD reference comparison at the level of the five checked regions and the Hersch agreement results as a measure of review workload.
