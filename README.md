# Eight Mile Sans

Brand typeface for Eight Mile Services Ltd. Version 1.000, weights 100–900.

Eight Mile Sans is a modified version of [Outfit](https://github.com/Outfitio/Outfit-Fonts) by Rodrigo Fuenzalida, licensed under the SIL Open Font License 1.1 (see `OFL.txt`). The fonts stay under the same licence.

## What changed from Outfit

- **Taller x-height (+6%).** Lowercase is taller, ascenders unchanged, dots and accents lifted to match. This gives it a friendlier, more open UI feel, in the spirit of Google Sans.
- **Wider lowercase (+3.5%)** so the round letters stay round at the new height.
- **Weight compensation.** Lowercase strokes are pulled back about 5%, so they don't come out heavier than the capitals after the stretch.
- **Looser spacing.** 7 units are added to every side bearing, for better readability at small sizes.
- **Azerbaijani support.** Adds ə (U+0259), Ə (U+018F) and the manat sign ₼ (U+20BC). ₼ takes its size from the figure zero, so it sits with the numbers of a price.
- **Russian support.** Adds the full Russian Cyrillic alphabet (А–Я, а–я, Ё, ё) and №. Letters that look like Latin ones (А, В, Е, К, М, Н, О, Р, С, Т, Х, а, е, о, р, с, у, х) reuse the Latin glyphs. The rest are built from the font's own stems, bowls and diagonals, so they match every weight. б is the bowl of o with an ascender that sweeps into a flat arm. Cyrillic е and ё follow `ss01` like Latin e.
- **Outfit's own wordmark ligatures removed.** Typing "outfit" no longer swaps in a logo ligature.

The other OpenType features are unchanged: `ss01` (alternate e, g, k, m, n, t, 1, &), `tnum`, `frac`, `dlig` and `liga`.

## Files

- `variable/EightMileSans[wght].ttf`: one file covering all weights (desktop or app).
- `ttf/`: nine static weights, Thin to Black (desktop install).
- `webfonts/`: WOFF2 versions for the web.
- `source/`: the Glyphs source, the script that derives it from Outfit (`make_ems.py`) and the scripts that add the Cyrillic (`add_cyrillic.py`) and ₼ (`add_manat.py`), for refining later in Glyphs or Glyphs Mini.

## Web usage

```css
@font-face {
  font-family: "Eight Mile Sans";
  src: url("/fonts/EightMileSans[wght].woff2") format("woff2");
  font-weight: 100 900;
  font-style: normal;
  font-display: swap;
}

body { font-family: "Eight Mile Sans", system-ui, sans-serif; }
```

## Rebuilding

```sh
pip install fontmake glyphsLib brotli
python3 source/make_ems.py path/to/Outfit.glyphs source/EightMileSans.glyphs
python3 source/add_cyrillic.py source/EightMileSans.glyphs source/EightMileSans.glyphs
python3 source/add_manat.py source/EightMileSans.glyphs source/EightMileSans.glyphs

# variable font, then the nine static weights
fontmake -g source/EightMileSans.glyphs -o variable --filter DecomposeTransformedComponentsFilter
mv variable_ttf/EightMileSans-VF.ttf "variable/EightMileSans[wght].ttf"
fontmake -g source/EightMileSans.glyphs -o ttf -i --filter DecomposeTransformedComponentsFilter --output-dir ttf

# web fonts
for f in ttf/*.ttf "variable/EightMileSans[wght].ttf"; do
  fonttools ttLib.woff2 compress -o "webfonts/$(basename "${f%.ttf}").woff2" "$f"
done
```

`add_cyrillic.py` can be run again at any time. It replaces the Cyrillic glyphs it made before, so after a change to the Latin, run it again and the Cyrillic follows. That also means it overwrites hand edits to those glyphs: once someone starts refining the Cyrillic in Glyphs, stop running it, or take the edited letters out of its `RECIPES` list. `add_manat.py` likewise replaces ₼.

## Known first-pass limits

- The capital Ə is generated from the lowercase e and should get a hand-drawn pass.
- The Cyrillic is generated too. It reads well from Thin to Black, but the built letters (Б Д Ж З Л У Ф Ц Ч Ш Щ Ъ Ы Ь Э Ю Я and their lowercase) should get a type designer's review. The lowercase м in particular is a simple first take.
- ₼ is generated too and should get the same review.
- Cyrillic kerning reuses the Latin kerning classes of the matching shapes (Г kerns like T, У like Y, rounds like O). On its left б kerns like h, since its ascender would run into Т Г У if it tucked under them as o does. There are no pairs made just for Cyrillic.
- Kerning is inherited from Outfit and hasn't been retuned for the new spacing.
- No italics.
