# Labcoat Interface Specification

## Product question

Labcoat exists to answer:

> Given everything we tried, what did we believe, what did we test, what happened, and why did we go in the direction we did?

It is not a generic experiment tracker and does not own experiment state.

## Information hierarchy

1. **Reasoning lineage** — default view; explicit Labcoat `parents` relationships only.
2. **Evidence inspector** — hypothesis, expected observation, measured result, interpretation, limitations, outcome, repository decision, code, artifacts, replay snapshot.
3. **Timeline** — chronological reconstruction of work across directions.
4. **Directions** — human-authored clusters using Labcoat `direction`; semantic clustering can be added later as a separately labeled derived layer.
5. **Code history** — invert `code_refs` to answer why a file or symbol looks the way it does.

## Interaction rules

- Hover a lineage node for the evidence headline and outcome.
- Select an experiment to inspect its full evidence chain.
- Parent/child links in the inspector navigate the graph.
- Search covers note text, tags, directions, file paths, and symbols.
- Filters apply consistently across all views.
- Code references are repository-relative and may open in a local editor.
- Derived similarity must never be rendered as explicit causal lineage.

## Visual encoding

Node content is deliberately sparse:

- experiment ID
- domain
- evidence headline
- outcome color

Experiment class, direction, decision, metrics, and full prose live in hover/inspector layers rather than increasing graph density.

## Scaling strategy

V1 uses a deterministic SVG layout suitable for tens to low hundreds of experiments. The normalized graph API is visualization-library independent. If histories become much larger, replace only the lineage renderer with a dedicated graph engine while preserving parser, store, API, and Labcoat schema contracts.


## Interaction model (v0.4)

The lineage canvas behaves like a map without trapping ordinary page interaction.

- **Click** selects an experiment and updates the inspector. Direct graph-node clicks do not recenter the viewport; the user is already looking at that node.
- **Hover** previews an experiment and its direct selected↔hovered relationship without changing selection.
- **Command/Ctrl + drag** pans the graph. Pointer capture is acquired only for modifier-drag, so ordinary node clicks remain reliable.
- **Pinch or Command/Ctrl + wheel** zooms the graph. Zoom is deliberately gentle and anchored at the pointer location. The sensitivity is controlled by the single `LINEAGE_ZOOM_SENSITIVITY` constant.
- **Normal wheel/trackpad scroll** scrolls the page. The lineage viewport uses hidden overflow and does not consume ordinary wheel motion.
- **Fit** shows the whole graph; **Locate in lineage** explicitly recenters the selected experiment.

Selection must be obvious and reversible. The selected node receives a strong visual treatment; unrelated graph context dims; directly connected edges become prominent and display their typed Labcoat relation. The inspector exposes Back, Forward, and Locate-in-lineage controls.

The inspector has three stable tabs:

- **Overview** — hypothesis, expected observation, evidence, decision-relevant metrics, interpretation, limitations, and next question.
- **Lineage** — explicit upstream and downstream experiment cards with relation, reason, headline, and an Open-experiment action.
- **Code & replay** — code references, exact code snapshot, experiment/configuration/replay/input sections, artifacts, and canonical note.

Labcoat Markdown is rendered as structure; subheadings such as `### Observation`, `### Interpretation`, and `### Limitations` must never leak into the UI as literal heading markers.

Graph nodes are bounded summaries. Their text is clipped to the SVG node rectangle. Full headlines appear on hover; full experiment reasoning appears only after click in the inspector. No node text may bleed into neighboring graph content.

## Timeline ordering

Timeline chronology is a user-controlled projection, not canonical experiment state. The timeline exposes **Oldest first** and **Newest first** toggles. Both order dates and same-day experiment IDs consistently while preserving the same underlying experiment records.
