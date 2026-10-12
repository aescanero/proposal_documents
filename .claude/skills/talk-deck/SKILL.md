---
name: talk-deck
description: Write, change, rebuild and verify the one-hour HTML talks under talks/ in both languages — slide sources in talks/src/{en,es}, the shared engine in talks/tools, the built decks in talks/ and talks/es/. Use when a talk is added or edited, or the deck engine changes.
argument-hint: "[NN or new talk subject]"
---

# Talk decks

Talks are not specification (`talks/README.md`). They are vendor-neutral, carry no client, source or model identifier, and exist in English (`talks/NN-*.html`) and Spanish (`talks/es/NN-*.html`) with the same file name and the same number of slides.

## Layout

| Path | What |
|---|---|
| `talks/src/en/NN.body.html`, `talks/src/es/NN.body.html` | slide sources: `<section class="slide">` elements, each with an `aside.notes` |
| `talks/tools/engine.css`, `engine.js` | the shared engine, 1280×720 stage; keys N (presenter), O (overview), F, P |
| `talks/tools/decks.tsv` | number, file name, accent colours and title per language |
| `talks/tools/build.py` | assembles one deck; `es` also translates the engine's own strings |
| `talks/tools/build-all.sh [NN …]` | rebuilds decks in both languages |
| `talks/tools/check-all.sh [shotdir]` | browser check of every deck plus en/es slide counts |
| `talks/tools/check.js`, `montage.js` | one deck with screenshots; 2×2 montage of screenshots |

The built HTML is committed. A rebuild with no source change is byte-identical — if it is not, the tooling changed and that is the first thing to explain.

## Steps

1. **Content first, in the main session.** Research what is current (state the date; mark anything not confirmed on a primary source as "reported" or "in development"), outline the talk (~40–50 slides for an hour), write the English source. Diagrams are inline SVG themed with the CSS variables — reuse the patterns in the existing sources.
2. **Spanish copy**: delegate to the `translator` agent, giving it the English source and the target path.
3. **New deck**: add its line to `talks/tools/decks.tsv` (pick an accent not yet used).
4. **Build and check**: delegate to the `deck-verifier` agent with the deck numbers; ask for screenshots of every slide with an `<svg>`.
5. **Look at the montages yourself.** The checker does not measure SVG text: overlapping labels and labels outside their boxes are found only by eye, and are more frequent in Spanish. Fix the source, rebuild, re-check.
6. Update `talks/README.md` (both language sections) and, for a new talk, the closing "series" slide of the others and the root `README.md` row.
7. Run `/bilingual-sync` and `/leak-sweep`, then ship.
8. **Republish the tablet copy.** The decks are presented from a private claude.ai Artifact: an index page plus `en/NN-*.html` and `es/NN-*.html` — <https://claude.ai/artifact/Ce87eEMG64HAH7mTeiMhz5>. Copy the built decks next to the index in the scratchpad and publish with that URL as `url` (read it first from a new conversation), so the link the presenter has keeps working. GitHub's file view never runs the decks.

## Touch and previews

`check-all.sh` also runs each deck on an emulated tablet (tap the right third, swipe both ways, centre tap shows the toolbar, the notes button opens the in-page drawer) and with JavaScript disabled (every slide visible, as a file preview shows it). The stage is `position: fixed` on purpose: an unscaled 1280 px stage in the flow widens a tablet's layout viewport before `fit()` runs, and the whole deck renders zoomed out. Popups, fullscreen and `history.replaceState` are optional — a framed or mobile browser refuses them — so the engine falls back (notes drawer) or ignores the refusal.
