# Visual Storytelling

Treat figures and tables as the paper's visual argument. Plan the sequence before plotting,
generate every quantitative chart from durable data, and inspect the rendered paper rather
than individual image files alone.

## Storyboard

Write `01-shared/style/visual-storyboard.md` after the global architecture. Map each visual
to one reader question, one core conclusion, the preceding claim, and the next decision.
For a 20--25 page MCM-style paper, register at least 15 numbered figures, 9 numbered tables,
and 6 distinct figure types unless the problem genuinely requires a stricter profile.
Every modeled official question must register at least two passing figures in
`quality-profile.json`. An official letter-only question may be initialized with a zero local
minimum through `--letter-question qN`; the reason is recorded and the full-paper figure
target remains unchanged.

Use a deliberate mix such as system architecture, timeline or capacity buildup, network or
flow diagram, time--cost frontier, uncertainty distribution, sensitivity tornado or heatmap,
scenario small multiples, environmental inventory, and decision map. Multiple panels count
as one numbered figure and must share one conclusion.

## Style lock

Complete `figure-style.md` before creating charts. Lock:

- the same serif family used by the LaTeX paper; prefer TeX Gyre Termes for MCM templates
- a colorblind-safe semantic palette with stable meanings across all questions
- line styles and markers that remain distinguishable in grayscale
- final-width font sizes, line weights, panel labels, decimal precision, and units
- legend placement rules and export formats

Use the bundled `assets/plotting/contest_plot_style.py`. Export quantitative visuals as
vector PDF and 300 DPI PNG. Do not use red--green-only distinctions, rainbow colormaps,
unjustified dual axes, 3-D effects, or legends covering data.

The final font inventory rejects DejaVu Sans, Liberation Sans, Arial, and Calibri unless the
registered paper font itself uses that family. This prevents a visually plausible chart from
passing while silently embedding a different default plotting font.

## Figure contract and QA

Extend each figure-manifest row with:

```text
figure_type,paper_section,paper_font,palette,legend_qa,label_qa,grayscale_qa,caption_claim,qa_status
```

Record one row per numbered figure. For every row verify:

1. source data and generation script reproduce both exports
2. the font family matches the paper and remains legible at final width
3. axes, units, uncertainty, sample size, and comparison baseline are explicit
4. the legend is outside the data-dense region or demonstrably non-overlapping
5. labels, annotations, and tick text do not collide or clip
6. color, line style, and markers remain interpretable in grayscale
7. the caption states the conclusion and does not merely name plotted variables
8. the figure is readable in the rendered PDF at normal zoom

Create a contact sheet for each review round. An independent reviewer must inspect all
figures and the final page rendering. Record defects in the review loop and regenerate the
source figure; do not patch pixels in the exported image.
