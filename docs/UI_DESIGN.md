# BioImage interface design

The aim is an interface that works like a well-made Mac app: the image is the
centre of attention, the next step is always obvious, and every control lives in
one predictable place. This file records the structure and the visual system, so
later changes stay consistent.

## Who it is for and what they do

A biologist or student with a folder of fluorescence images. Their job, in
order: open images, check the calibration, segment, check the outlines by eye,
read and compare the numbers, export. Everything on screen serves one of those
steps; anything else is hidden until asked for.

## Structure (desktop, 1100 px and wider)

```
┌───────────────────────────────────────────────────────────────────────────┐
│ ◧  image name            View: Image|Nuclei|Outlines|Flagged  Display▾  Export▾  [Analyse] ? │  toolbar
├──────────┬──────────────────────────────────────────────┬─────────────────┤
│ Images  +│                                              │ Analyse|Results|Info │
│ ▣ img 1  │                 canvas (black)                │                 │
│ ▣ img 2  │                                              │  inspector      │
│          │          ( − + Fit 1:1 112% )  zoom pill      │                 │
│          ├──────────────────────────────────────────────┤                 │
│ Analyse  │ Measurements | Charts | Cell cycle       ˅   │                 │
│ all (2)  │ data drawer (collapsible)                    │                 │
└──────────┴──────────────────────────────────────────────┴─────────────────┘
```

- **Toolbar.** Holds the actions that act on the current image: what you see
  (View), how it is displayed (Display popover: contrast, channel, z, time,
  overlay opacity, seeds, intermediate layers), Export, and the one primary
  button, **Analyse**. The primary action never scrolls out of sight.
- **Sidebar.** The image library, with thumbnails. The batch action sits at its
  foot because it acts on the whole library; batch results open in a sheet.
- **Canvas.** Only the image, with a floating zoom pill and the cursor position.
  Empty state: one drop target with Open images and Try a sample image.
- **Inspector.** Three panes, chosen with a segmented control:
  - *Analyse*: method choice and its settings, advanced settings folded away.
  - *Results*: count, review flags, warnings, the selected nucleus, population
    statistics and previous runs. Opens by itself when an analysis finishes.
  - *Info*: file metadata and pixel-size calibration.
- **Data drawer.** The per-nucleus table, charts and cell cycle, below the image
  so they can be read beside it. It can be collapsed to a single bar.

## Smaller screens

- **760–1100 px (tablet, small laptop).** The sidebar collapses to a toggle and
  slides over the canvas when opened.
- **Below 760 px (phone).** One pane at a time, switched with a bottom tab bar:
  Images, Image, Analyse, Results, Data. The toolbar keeps the title, Analyse
  and a menu. The viewer supports pinch to zoom.

## Behaviour

- After settings change, results are marked as out of date and the button reads
  **Analyse again**. Ctrl/⌘ + Enter runs the analysis.
- The same thing has the same name everywhere: "Analyse" in the toolbar, in the
  inspector and in the tutorial.
- Errors say what happened and what to do; empty panes say what to do next.

## Visual system

- **Type.** The system UI font (San Francisco on Apple devices, Segoe UI on
  Windows), with tabular figures for numbers. Sizes: 13 px body, 11 px
  secondary, 15 px pane titles, 28 px for the nucleus count.
- **Colour.** Follows the system light or dark setting; the canvas is always
  black so the image looks the same in both.

  | Token | Dark | Light | Use |
  |---|---|---|---|
  | window | `#1d1d1f` | `#f5f5f7` | toolbar, drawer |
  | sidebar | `#252527` | `#ebebee` | sidebar |
  | panel | `#202022` | `#ffffff` | inspector |
  | separator | `rgba(255,255,255,.09)` | `rgba(0,0,0,.1)` | 1 px lines |
  | accent | `#5b8cff` | `#2f62e6` | Hoechst blue: primary button, selection |
  | warning | `#ffb340` | `#b25e00` | review flags, uncalibrated |

- **Shape.** 6 px radius on controls, 10 px on popovers and sheets, a full pill
  for the floating zoom control. Separators, not boxes, divide areas.
- **Motion.** Only in answer to an action: panes slide, popovers fade. Off when
  the system asks for reduced motion.
