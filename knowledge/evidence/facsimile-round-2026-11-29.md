# Diagnostic facsimile review round, 29 November 2026

Four physical scans per project were locked before inspection. The Hersch selection combined a known regression, its paired neighbouring scan, a targeted diagnostic and a control drawn from the earlier reproducible unflagged sample. The SZD selection used one known regression, two targeted diagnostics and a reproducibly selected unflagged control. A separate image-only pass recorded regions and reading order without baseline OCR, layout or TEI. The operators subsequently compared available saved outputs and staged bounded corrections. The results describe these selected scans.

- Hersch manifest, SHA-256 `57a8c836e27593c5881a2952c64d7bb1972b6a11e82c3657286818c9c29b8366`. Project schema SHA-256 `e436a56c003065377d6196f88c11bb2b054f8ec8e22569c8d5e8de7f3db0c4fc`. Baseline repository revision `0aecf337`.
- SZD manifest, SHA-256 `56b15617d44f1586ada09d4870e07c99fc84b1e22808fc79675e48024b132a9b`. Return schema SHA-256 `ecc49f00c37f490b5df716b672e3dba635eb1e49ccd88fb969859498df42c084`. Baseline repository revisions `7110521` (HTR) and `3b9435c` (return tool).

## Hersch

The replay at 810/6 clears text attributed to mirrored show-through and retains the printed passages on 810/5. At 330/318, the candidate retains the binding-cover scan and clears unsupported OCR paragraphs. At 2820/5, the initially unflagged control, a source comparison supports a one-word correction. The delivery already preserves the visual order of the paragraphs on that control. Two regions in the raw Docling list are reversed.

All three staged candidates passed the project schema and the unchanged-scan check. There were no new unresolved facsimile references. Existing unresolved references remain recorded where present. Replays reused identical candidate bytes and the status is `not-assessed`.

## SZD

The new candidate at 101/4 restores the order of two lines on a rotated cover. The saved layout has no regions on that scan. The return preserves the words, other scans and the facsimile. The replay at 143/161 retains the five recovered table headings and an explicit transcription gap for the remainder. Both staged candidates passed the return checks and retained draft status. Replays reused identical candidate bytes.

At 105/1, the enriched TEI already marks the uncertain reading. On the control at 2560/3, the running head and printed folio sit in the same paragraph as the body text. Both remain review findings.

## Evidence and replay

The local bundle is in `output/runde-1-2026-11-29/`, entered through `Pruefrunde.md`. It contains the frozen per-scan inputs, blind observations, scoped candidate evidence, technical return reports and `SHA256SUMS.txt`. Hersch uses the existing isolated editor return. SZD uses the offline return with `--stage-evidence`. The verification checks the assigned image hashes, each staged XML and sidecar, the appropriate schema and the text outside the target scan. Delivery inputs retained their frozen identities.
