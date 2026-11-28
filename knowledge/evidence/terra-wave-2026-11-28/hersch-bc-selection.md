# Hersch B and C candidate freeze

The [candidate manifest](hersch-bc-candidate-manifest.json) fixes six physical scans across five documents before the evaluation readings. The layout family and language come from the corpus catalogue. The selection is purposive and uses distinct documents from the earlier calibrations and the new calibration extension. The page IDs refer to one-based scans within the source PDF. Printed folios remain source metadata.

## Exposure screen

The screen compared the earlier SIDE manifests, the eight-scan calibration, the document IDs assigned to the calibration extension, the historical TEI and Transkribus reference inventories, and the targeted precision, recall, footnote, stability and repair records. A search in the project knowledge, scripts and tests checked documented diagnostic cases. The screen treats a prior targeted judgement or use in the same wave as exposure at document level. Corpus-wide machine output and a sortable risk ranking establish prior processing. The local copy of the false-positive hunt contains the ranking and protocol. Its per-case verdict files were unavailable during the screen. The tracked mention-verdict store and available adjudication samples were checked separately.

The four B documents did not match the inspected targeted samples. For C, the automatic decision-evidence table for work-title matching contains a generated excerpt from 1810/28. The inspected records gave no evidence of targeted visual transcription or layout adjudication for 1810. Its scans 9 and 17 are conditional candidates for a source-only text and layout reference. A rule excluding all documented prior excerpts across a document leaves the C slot unfilled. The pending C shortfall cannot be remedied by moving pages from calibration documents into evaluation after readings have begun.

## Image-only scope proposals

- B 1430/4 has two columns with internal headings. Record the columns and headings as ordered regions. Keep the printed folio separate from running text.
- B 1840/3 and B 3220/4 each contain a facing-page spread in one physical scan. Record the left and right page regions and keep folios, margins and material outside the sheets separate.
- B 2170/2 has a photograph, a caption, three narrow printed columns and a byline. The corpus metadata still assigns B. Record the observed layout separately and label the caption and byline before deciding their scoring scope.
- C 1810/9 has single-column prose, a photograph and a caption. Record prose and caption as separate reference regions.
- C 1810/17 has single-column prose and two internal headings. Include the visible headings in the region inventory and preserve the order of the continuation and sections.

The scope proposals come from a source-image contact sheet. An independent reader should work from the source images and project transcription rules. Keep the saved OCR, layout and TEI streams out of the reference reader's input. The manifest establishes the identity of the chosen inputs and comparison baseline. The reference text, region boundaries, treatment of captions and ordering within spreads still require reference decisions before scoring.

A second independently prompted source-only inspection of the B scans used the same frozen image bytes. It identified the same coarse work-text order on all four scans: two columns, two left-to-right facing spreads and three columns below a photograph. It separated headings, page numbers and attribution more finely than the first pass. The caption and attribution on 2170/2 still need a scope decision. The two readings use approximate geometry and do not establish matching full-region transcriptions. The second record was reconstructed from the reader's observations after a sandbox transfer failed. Its local JSON is identified by SHA-256 `c007e6dc8e869a28e4118b6d988245e74d09710d8780267b40d01fe641c7a08c`.

The subsequent catalogue-level screen found a documented reason to exclude every current C document under this rule. It joined the earlier freeze exclusions with the recorded reference, ranking and targeted adjudication lists, including the [earlier paired freeze](../../verification.md) and the retained precision and recall verdicts. A strict C comparison requires source material outside this screened set. A comparison on the current C candidates must declare their exposure and the resulting change of design.

## Reference readiness audit

Run the audit from the repository root before aligning the evaluation streams.

```sh
python -m scripts.eval.audit_hersch_reference_readiness --manifest knowledge/evidence/terra-wave-2026-11-28/hersch-bc-candidate-manifest.json --out output/hersch-bc-readiness.json
```

The audit checks the image, source PDF and three saved baseline streams against their frozen file sizes and hashes. It applies the exposure rules at document level and reports candidate scans, eligible scans and missing references for B and C separately. Exit status `1` records an incomplete cohort. An exposure-eligible scan is ready for alignment once its inputs are verified, editorial review is recorded and the region scope is resolved. Exit status `0` allows alignment to begin when both strata contain eligible scans and all of these scans meet the reference gate.

Use `--references PATH` to supply an optional local JSON companion. Its `candidate_manifest_sha256` binds the exact manifest. Each entry in `pages` gives the `case_id`, `image_sha256`, `producer` and `source_only: true`. The `review` value is null for a proposal and records the role `editor` and an `identifier` after review. Each object in `regions` gives a unique `id`, a `scope` of `included`, `excluded` or `unresolved` and a `bbox` in full-image pixels in the order left, top, right, bottom. An unresolved region can leave `bbox` null. Use `transcription: null` when no comparable text is available. An empty string records an intentionally empty transcription in an included region. The audit checks the rectangle bounds and the recorded scope. It reports available region counts, including empty text regions, without publishing text. Comparing OCR and layout outputs still requires the corresponding aligned regions and reading-order decisions.

The first replay checked all five inputs for each of the six frozen scans. Four B scans, one per document, were eligible for reference preparation. Both C scans were excluded from the strict comparison because their document appears in earlier entity evidence. The local companion recorded fifteen provisional rectangles for the six scans. Earlier first-line readings did not cover these full rectangles, so their text was left out of the companion. All B references remained provisional, and the strict C stratum remained empty. The report reproduced byte for byte on repeat.
