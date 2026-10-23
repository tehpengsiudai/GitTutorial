# Amathle — Daily A-Math Challenge

A Wordle-style daily puzzle for Singapore O-Level **Additional Mathematics** (syllabus 4049).
There is one challenging question a day, from **23 Oct 2026 to 30 Nov 2027** (404 puzzles).

- **4 tries** per question. The tiles go green (correct), yellow (within 10%, or the right size with the wrong sign) or grey.
- A **hint** unlocks after the 2nd miss.
- Win or lose, you get a **step-by-step worked solution** and **tips & common traps**.
- **Statistics**: games played, win %, current and max streak, guess distribution, and win rate by topic.
- **Archive**: a calendar of every past puzzle. It is colour-coded by result and can be filtered by topic. Archive plays don't count towards your streak.
- **Share**: copies an emoji summary of your result, like Wordle.
- A new puzzle comes out at **midnight Singapore time**. There is a dark mode, and the page works well on phones.

Progress is saved in the browser (`localStorage`), so there are no accounts and no server.

## Run it

It's a static site. Serve the folder with any web server:

```sh
cd amathle
python3 -m http.server 8000
# open http://localhost:8000
```

To host it for free, use GitHub Pages: Settings → Pages → deploy from your branch, then open `/amathle/`.

## Topics covered

Quadratic functions (discriminant, line–curve, roots α/β, always-positive), equations & inequalities (modulus, integer
solution sets), surds, polynomials (remainder/factor theorem, cubics), partial fractions, binomial theorem,
exponentials & logarithms, trigonometry (equations, identities, compound angles, R-formula, graphs), coordinate geometry,
linear law, circles, differentiation (stationary points, rates of change, optimisation, tangents/normals, eˣ / ln / trig),
integration (areas, partial-fraction and trig integrals), and kinematics.

## How the questions are made

`tools/generate_questions.py` builds `data/questions.js`. It has 25 question templates, and most have several
variants. For each day it draws parameters from a fixed seed, so every build gives the same questions. All arithmetic
is exact (`fractions.Fraction`), so each worked solution is computed rather than typed by hand. Before a question is
accepted, it is checked numerically against its own statement: roots are substituted back in, derivatives are
compared with finite differences, and integrals with Simpson's rule. No question repeats.

To regenerate the bank after editing a template (needs Python 3.12+):

```sh
python3 amathle/tools/generate_questions.py
```

The data file is base64-encoded, so the answers aren't visible at a glance in the page source. It isn't real security.

## Files

| File | Purpose |
| --- | --- |
| `index.html` | Page shell, dialogs |
| `style.css` | Wordle-inspired styling, light/dark themes |
| `app.js` | Game logic, answer checking, stats, archive, share |
| `data/questions.js` | Generated question bank (do not edit by hand) |
| `tools/generate_questions.py` | Question generator |

Maths is rendered with [KaTeX](https://katex.org) from the jsDelivr CDN.
