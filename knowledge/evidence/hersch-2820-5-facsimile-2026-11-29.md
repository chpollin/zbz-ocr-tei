# Facsimile alignment in Hersch 2820, scan 5

## Observed mismatch

The [earlier delivery XML](https://github.com/chpollin/zbz-ocr-tei/blob/2ba166a3ad9ff624e4401e21431b17d2ca1100af/docs/data/pages/2820/2820_final.xml) records the original rectangles. Its fifth zone, referenced by the last paragraph, spans x=3044–4945 in a 799 by 1242 pixel image. The cached Gemini layout used `x_pct=381.0` for the title and also recorded the folio outside the percentage range. Positional matching associated the first four rectangles with the wrong text elements. The original delivery passed Relax NG.

The image-only review located the printed title above the four body paragraphs and the folio 21 at the lower right. The repair sets the title and folio boxes in the layout cache to percentages and puts the title before the body regions. The positional matcher then yields the following five associations. The named zone order is also the order of the corresponding paragraphs in the delivery.

| Zone | Image content | Pixel rectangle (ulx, uly, lrx, lry) |
|---|---|---|
| `facs_5_r_1` | Title | 304, 89, 494, 114 |
| `facs_5_r_2` | First body paragraph | 67, 133, 726, 407 |
| `facs_5_r_3` | Second body paragraph | 68, 402, 725, 524 |
| `facs_5_r_4` | Third body paragraph | 69, 523, 725, 647 |
| `facs_5_r_5` | Fourth body paragraph | 67, 645, 725, 771 |

The folio is represented by the existing page break `n="[21]"`. The new five coordinates are identical in the local delivery, the local entity preview and the generated delivery mirror. The delivery passed the project Relax NG schema again. Each of the five references resolves once to a rectangle within the image. Reversing the five replacements reproduces the previous XML bytes. The wording and the recorded editorial status remain as they were. The geometric alignment was checked with agent-assisted image review.

## Version evidence

- Facsimile `2820/2820_p005.png` in the local image store. The published image collection serves the corresponding physical scan at `2820/2820_p005.jpg`.
- [Delivery XML](../../docs/data/pages/2820/2820_final.xml), previous SHA-256 `d8169041d7367b774964bb42dc7b3dd2f4bf51b896d094073e4aea6eca29dedb`; corrected SHA-256 `bef3e39037b71eb968c3b0ee69886d80d2e7ff032ef4a962c03e0ae46c26dbd5`.
- [Gemini layout](../../docs/data/pages/2820/2820_p005_layout_gemini.json), previous SHA-256 `10a536400d633d0cf03f07eaf2e66f22d9d5b297bbea6101c6f86706dbf7369f`; corrected SHA-256 `32c3ff675f510ab5fab9029a76bed39eb66c91c52c4bfdf2f5b01dfc26c75321`.
