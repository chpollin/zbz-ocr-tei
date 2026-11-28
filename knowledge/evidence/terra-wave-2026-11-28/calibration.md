---
title: Terra calibration on eight physical scans
status: complete
created: 2026-11-28
updated: 2026-11-28
---

# Terra calibration on eight physical scans

The [wave protocol](protocol.md) was exercised on eight purposively selected scans. Two source-only readers and a separate source-only comparison reader inspected all eight with GPT-6.1 Terra requested. A fourth assignment saw the saved baseline before the image on four scans. The source-only readers had separate contexts. Their shared model family and the purposive case selection limit the interpretation. The comparison reading is agent-produced and has no scholarly acceptance.

Hersch scans 2910/3, 1460/5 and 2330/85 represent the recorded B and C layout strata in this calibration. Hersch 270/3 is a known layout regression case. SZD has a typescript on 1222/1, handwriting on 72/6, and known diagnostics on 2778/1 and 143/161. No sample-wide exposure screen was carried out. The scope was fixed from the image before the agents received it. The baseline-visible assignment was run after the three source-only assignments.

## Text comparison

The six scored units are short, explicitly aligned text selections, one per scan. Hersch 270/3 serves as a layout test. The prompt included its heading, so that heading was excluded from text scoring. Uncertainty in the handwritten reading of SZD 72/6 excludes its excerpt from the accuracy counts. Unicode NFC and whitespace folding were applied in both text comparisons. A second comparison also folds curly and straight apostrophes.

- After apostrophe folding, the existing output agreed with the comparison reading on all three Hersch selections and the SZD typescript selection. Before folding, the Hersch title and interview selections showed three and four character differences, respectively.
- On SZD 2778/1, the existing Page-JSON omits one word in a 26-word selection. The previously staged corrected TEI has zero edit differences against the agent comparison reading in that selection. The first two readers and the baseline-visible assignment recovered the word from the image.
- On SZD 143/161, the existing Page-JSON marks the page blank after a recorded parse error. Its text field held none of the five sampled printed table headers. Both first readings and the baseline-visible assignment read all five. Text outside those headers stayed outside this measurement.
- Both first readings agree with the separate comparison reading on all six scored selections. On the three scoreable selections shared with the baseline-visible assignment, its reported text agrees as well. This small comparison gives no measurable performance difference between those assignment contexts. The handwritten case remains open despite agreement in the submitted string, because the source-only readers recorded uncertainty.

## Layout comparison

On Hersch 270/3 the raw Docling list, delivered TEI and Terra readings were aligned to the same physical image and its dimensions. The comparison reader provided approximate boxes for the heading and five body regions. At intersection-over-union thresholds of 0.50 and 0.75, all four compared streams matched six regions. Docling inverted one of 15 comparable pairs. The delivered TEI and the two source-only readings inverted zero. At 0.85, raw Docling and delivery matched five of six regions and had ten comparable pairs. The two agent readings still matched all six. The pair-order result survived this sensitivity check. The geometry estimates are exploratory.

## Consequences for the wave

Retain clear text alongside deliberately known regressions, fresh layout cases and controls. Report a blank classification or a parse failure separately from a character error within a present text region. Record a source-only reading before presenting the baseline on uncertain material. Fix target descriptions without quoting the target reading. Record quantitative layout coverage and pair order separately. Preserve unscorable spans and class disagreements for adjudication. Broader accuracy and the effect of baseline context require an independently checked reference and more paired observations within each stratum.

The local experiment package contains `sources.json`, the four role responses, the scorer and comparison figure. It produced identical `calibration-results.json` in two runs, SHA-256 `eb3800704f62dcf2b91d4882484f1382ed6700a14baea87271253582e482bbd6`. The report binds the source manifest, readings and compared outputs by hash. The experiments leave the source and delivery data in their existing states.
