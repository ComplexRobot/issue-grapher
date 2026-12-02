# issue-grapher

Turn your GitHub issues into a colour-coded chart of what is done, what is next and what is stuck.

See it working in this repo: [the Task graph discussion](../../discussions/1).

```mermaid
---
config:
  theme: redux-dark
  look: neo
  layout: dagre
  flowchart:
    curve: basis
  themeCSS: "a, a * {text-decoration: none !important} .nodeLabel * {color: inherit !important} .done .nodeLabel strong {color: palegreen !important} .in_progress .nodeLabel strong {color: goldenrod !important} .ready .nodeLabel strong {color: cornflowerblue !important} .blocked .nodeLabel strong {color: lightcoral !important} .external .nodeLabel strong {color: gainsboro !important}"
---
flowchart LR
  i2(["`Write design doc
**done**`"])
  i3(["`Set up CI pipeline
**in-progress**`"])
  i4(["`Build input parser
**ready**`"])
  i6(["`Add end#45;to#45;end tests
**blocked**`"])
  x9("`Reserve package name on…
**external**`")
  i2 --> i4
  i3 --> i6
  i4 --> i6
  x9 -.-> i6
  linkStyle default stroke:lightslategray
  classDef done fill:darkolivegreen,stroke:palegreen,color:honeydew,stroke-width:2px
  classDef in_progress fill:saddlebrown,stroke:goldenrod,color:cornsilk,stroke-width:2px
  classDef ready fill:midnightblue,stroke:cornflowerblue,color:aliceblue,stroke-width:2px
  classDef blocked fill:maroon,stroke:lightcoral,color:mistyrose,stroke-width:2px
  classDef external fill:dimgray,stroke:gainsboro,color:white,stroke-width:2px,stroke-dasharray:5 5
  class i2 done
  class i3 in_progress
  class i4 ready
  class i6 blocked
  class x9 external
```

## What it does

issue-grapher is a workflow, a small job that GitHub runs for you on its own servers. Whenever an issue changes, it redraws a chart of every issue labelled `task` and posts it in one Discussion, a forum-style page inside your repo.

- Each box is an issue, coloured by its status. Boxes for issues outside the task list have a dashed border.
- Each arrow points from an issue to the issue it holds up. Arrows from outside issues are dotted.
- Under the chart, tables show what is in progress, ready and blocked, with what is done folded away. Each row starts with the issue number, which GitHub turns into a link.

## What the colours and shapes mean

Each box shows the issue's title, with its status written in bold on the line below.

| Default look | Status | When |
|---|---|---|
| ![darkolivegreen](docs/swatches/darkolivegreen.svg) green pill | Done | The issue is closed |
| ![saddlebrown](docs/swatches/saddlebrown.svg) brown pill | In progress | Open and labelled `in-progress` |
| ![midnightblue](docs/swatches/midnightblue.svg) dark blue pill | Ready | Open, not in progress, and nothing it waits on is still open |
| ![maroon](docs/swatches/maroon.svg) dark red pill | Blocked | Open, not in progress, and waiting on at least one open issue |
| ![dimgray](docs/swatches/dimgray.svg) grey rounded box with a dashed border | External | An issue that holds up a task but has no `task` label, or lives in another repo. It still counts when deciding whether a task is blocked |

An issue closed as "not planned" or as a duplicate is left off the chart, with its arrows.

## Set it up

1. Create a label (a tag you can put on issues) named `task`.
2. In your repo's Settings, turn on Discussions. Keep the `Announcements` category, which GitHub adds by default.
3. Create a fine-grained personal access token (a key that acts as your account) for your repo, with the permission **Discussions: Read and write**, from the repo owner's account. Save it as a repository secret (a password the workflow can read) named `TASK_GRAPH_TOKEN`, under Settings, Secrets and variables, Actions.

   A token with an expiry date stops working on that date, so put a new one in the secret before then.
4. Last, add these three files to `main`, at the same paths. This starts the first run, which creates the `Task graph` discussion.
   - `.github/workflows/task-graph.yml`
   - `.github/task-graph/render.py`
   - `.github/task-graph/config.json`

## Day to day

| To show | Do this on the issue's page |
|---|---|
| A new task | Add the `task` label |
| In progress | Add the `in-progress` label. Remove it to undo |
| Waiting on another issue | In the sidebar, under Relationships, mark it as blocked by that issue |
| Done | Close the issue |
| Gone from the chart | Close it as not planned or as a duplicate |

Adding or removing a "blocked by" link does not start a run. The chart catches up at the next issue change, or straight away when you press **Run workflow** on the Actions tab, under Task graph.

## Settings

All settings live in `.github/task-graph/config.json`. Leave one out to use its default, and save a change on `main` to redraw the chart.

An unknown setting or a bad value stops the run with a message that names the setting. The styling was checked with Mermaid 12.3.0, but GitHub draws the chart with its own version, so an option may look different there.

| Setting | Allowed values | Default |
|---|---|---|
| `theme` | the colour scheme: `default`, `base`, `dark`, `forest`, `neutral`, `neo`, `neo-dark`, `redux`, `redux-dark`, `redux-color`, `redux-dark-color` | `redux-dark` |
| `look` | the drawing style: `classic`, `handDrawn`, `neo` | `neo` |
| `direction` | `LR`, `RL`, `TB`, `BT` (left to right, right to left, top to bottom, bottom to top) | `LR` |
| `show_status` | `true` writes each issue's status in bold under its title, `false` shows the title only | `true` |
| `styles.done` | `fill`, `border` and `text`: the box, border and text colour of done issues | ![darkolivegreen](docs/swatches/darkolivegreen.svg) darkolivegreen, ![palegreen](docs/swatches/palegreen.svg) palegreen, ![honeydew](docs/swatches/honeydew.svg) honeydew |
| `styles.in_progress` | the same, for issues in progress | ![saddlebrown](docs/swatches/saddlebrown.svg) saddlebrown, ![goldenrod](docs/swatches/goldenrod.svg) goldenrod, ![cornsilk](docs/swatches/cornsilk.svg) cornsilk |
| `styles.ready` | the same, for ready issues | ![midnightblue](docs/swatches/midnightblue.svg) midnightblue, ![cornflowerblue](docs/swatches/cornflowerblue.svg) cornflowerblue, ![aliceblue](docs/swatches/aliceblue.svg) aliceblue |
| `styles.blocked` | the same, for blocked issues | ![maroon](docs/swatches/maroon.svg) maroon, ![lightcoral](docs/swatches/lightcoral.svg) lightcoral, ![mistyrose](docs/swatches/mistyrose.svg) mistyrose |
| `styles.external` | the same, for outside issues | ![dimgray](docs/swatches/dimgray.svg) dimgray, ![gainsboro](docs/swatches/gainsboro.svg) gainsboro, ![white](docs/swatches/white.svg) white |

A colour is a colour name such as `navy`, or a hex code such as `#1f2937`.

<details><summary>More settings</summary>

| Chart | Allowed values | Default |
|---|---|---|
| `layout` | how boxes are arranged: `dagre`, `elk` | `dagre` |
| `curve` | the shape of the arrows' lines: `basis`, `linear`, `step`, `stepAfter`, `monotoneX` | `basis` |
| `font_family` | font names split by commas, each word starting with a letter and using only letters and digits, or `null` for the theme's font | `null` |
| `font_size` | text size in pixels, 8 to 40, or `null` for the theme's size | `null` |
| `show_numbers` | `true` shows the issue number before its title, `false` the title only | `false` |
| `number_on_own_line` | `true` puts the title on a line under the number. It does nothing while `show_numbers` is `false` | `false` |
| `title_max` | a whole number, 1 or more. Longer titles are cut to that length in the chart, ending in `…` | `25` |
| `labels.task` | the label that marks a task | `task` |
| `labels.in_progress` | the label that marks a task in progress | `in-progress` |
| `discussion.category` | the Discussions category for the chart | `Announcements` |
| `discussion.title` | the discussion's title, used only when it is first created | `Task graph` |

A viewer sees a font only if their browser or GitHub's renderer has it, and otherwise gets the next one in the list. Labels, category and title can be any text that is not empty.

| Each `styles.<status>` | Allowed values | Default |
|---|---|---|
| `status_color` | the colour of the status word, or `null` for the colour of the title. It does nothing while `show_status` is `false` | its border colour: ![palegreen](docs/swatches/palegreen.svg) palegreen for `done`, ![goldenrod](docs/swatches/goldenrod.svg) goldenrod for `in_progress`, ![cornflowerblue](docs/swatches/cornflowerblue.svg) cornflowerblue for `ready`, ![lightcoral](docs/swatches/lightcoral.svg) lightcoral for `blocked`, ![gainsboro](docs/swatches/gainsboro.svg) gainsboro for `external` |
| `shape` | `rectangle`, `rounded`, `pill`, `hexagon`, `slanted`, `cylinder`, `framed` | `rounded` for `external`, `pill` for the rest |
| `border_width` | border thickness in pixels, 1 to 10, or `null` for the theme's | `2` |
| `border_style` | `solid`, `dashed` | `dashed` for `external`, `solid` for the rest |
| `bold`, `italic` | `true`, `false` | `false` |

| Arrows | Allowed values | Default |
|---|---|---|
| `arrows.color` | a colour, or `null` for the theme's | ![lightslategray](docs/swatches/lightslategray.svg) lightslategray |
| `arrows.width` | thickness in pixels, 1 to 10, or `null` for the theme's. It must be `null` while an arrow style is `thick` | `null` |
| `arrows.style` | `solid`, `dotted`, `thick` | `solid` |
| `arrows.from_external` | the same, for arrows from outside issues | `dotted` |

</details>

## Good to know

- The workflow reads issues with GitHub's built-in access, which cannot edit a discussion, so it writes with `TASK_GRAPH_TOKEN`. Without that secret, a run that needs to write stops with an error naming it.
- Do not edit the discussion by hand. The next run replaces its text.
- The workflow cannot pin the discussion. The repo owner can pin it by hand.

## For developers

`render.py` needs only Python 3, with no extra packages. `AGENTS.md` has the commands for scripts and a preview that writes nothing.
