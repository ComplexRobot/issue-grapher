# issue-grapher

Turn your GitHub issues into a color-coded chart of what is done, what is next and what is stuck.

See it working in this repo: [the Live dependency graph discussion](../../discussions/1).

```mermaid
---
config:
  theme: redux-dark
  look: neo
  layout: dagre
  flowchart:
    curve: basis
  themeVariables:
    fontFamily: "Recursive, Georgia, Arial"
  themeCSS: "a, a * {text-decoration: none !important} .nodeLabel, .nodeLabel * {color: inherit !important} .done .nodeLabel strong {color: mediumpurple !important} .in_progress .nodeLabel strong {color: goldenrod !important} .ready .nodeLabel strong {color: forestgreen !important} .blocked .nodeLabel strong {color: firebrick !important} .external .nodeLabel strong {color: darkgray !important}"
---
flowchart TB
  i2("`Write design doc
**done**`")
  i3("`Set up CI pipeline
**in-progress**`")
  i4("`Build input parser
**ready**`")
  i6("`Add end#45;to#45;end tests
**blocked**`")
  x9("`Reserve package name on…
**external**`")
  i2 --> i4
  i3 --> i6
  i4 --> i6
  x9 -.-> i6
  linkStyle default stroke:lightslategray
  classDef done stroke:lightslategray
  classDef in_progress stroke:lightslategray
  classDef ready stroke:lightslategray
  classDef blocked stroke:lightslategray
  classDef external stroke:lightslategray,stroke-dasharray:5 5
  class i2 done
  class i3 in_progress
  class i4 ready
  class i6 blocked
  class x9 external
```

## What it does

issue-grapher is a GitHub Action, a ready-made step for a workflow. A workflow is a small job that GitHub runs for you on its own servers. When an issue is opened, edited, closed, reopened, deleted, moved or relabeled, it redraws a chart of every issue labeled `task` and posts it in one Discussion, a forum-style page inside your repo.

- Each box is an issue, with its status written in color under the title. Boxes for issues outside the task list have a dashed border.
- Each arrow points from an issue to the issue it holds up. Arrows from outside issues are dotted.
- Under the chart, tables show what is in progress, ready and blocked, with what is done folded away. Each row starts with the issue number, which GitHub turns into a link.

## What the colors and statuses mean

Each box shows the issue's title, with its status written in bold and in color on the line below.

| Status&nbsp;word | Color&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | When |
|---|---|---|
| **done** | <img src="docs/swatches/mediumpurple.svg" alt="purple" width="16" height="16">&nbsp;purple | The issue is closed |
| **in-progress** | <img src="docs/swatches/goldenrod.svg" alt="yellow" width="16" height="16">&nbsp;yellow | Open and labeled `in-progress` |
| **ready** | <img src="docs/swatches/forestgreen.svg" alt="green" width="16" height="16">&nbsp;green | Open, not in progress, and nothing it waits on is still open |
| **blocked** | <img src="docs/swatches/firebrick.svg" alt="red" width="16" height="16">&nbsp;red | Open, not in progress, and waiting on at least one open issue |
| **external** | <img src="docs/swatches/darkgray.svg" alt="gray" width="16" height="16">&nbsp;gray | An open issue that holds up a task but has no `task` label, or lives in another repo, and counts when deciding whether a task is blocked. Once closed, it keeps its dashed border and shows **done** |

An issue closed as "not planned" or as a duplicate is left off the chart, with its arrows. To leave done issues off too, set `show_done` to `false`.

## Set it up

1. Create a label (a tag you can put on issues) named `task`.
2. In your repo's Settings, turn on Discussions. Keep the `Announcements` category, which GitHub adds by default.
3. Create a fine-grained personal access token (a key that acts as your account) for your repo, with the permission **Discussions: Read and write**, from the repo owner's account. Save it as a repository secret (a password the workflow can read) under Settings, Secrets and variables, Actions. This guide names it `TASK_GRAPH_TOKEN`. Any name works if the workflow uses the same one.

   A token with an expiry date stops working on that date, so put a new one in the secret before then.
4. Add this one file to your default branch, usually `main`, as `.github/workflows/task-graph.yml`:

   ```yaml
   name: Task graph
   on:
     issues:
       types: [opened, edited, deleted, transferred, closed, reopened, labeled, unlabeled]
     workflow_dispatch:
   permissions:
     issues: read
     discussions: read
   concurrency:
     group: task-graph
     cancel-in-progress: true
   jobs:
     graph:
       runs-on: ubuntu-latest
       timeout-minutes: 5
       steps:
         - uses: ComplexRobot/issue-grapher@main
           with:
             token: ${{ secrets.TASK_GRAPH_TOKEN }}
             config: |
               { "direction": "LR", "show_numbers": true }
   ```

   The `config` lines are optional. They change two settings, and [Settings](#settings) lists the rest.
5. Last, start the first run: on the Actions tab, under Task graph, press **Run workflow**. It creates the `Live dependency graph` discussion. After that, every issue change redraws it.

To check your settings before anything is written, add `dry-run: true` under `with`. The run then draws the chart on its summary page and writes nothing.

### Keep settings in a file

This is optional. To keep settings in a JSON file in your repo, use this whole file as `.github/workflows/task-graph.yml`, in place of the one from step 4:

```yaml
name: Task graph
on:
  issues:
    types: [opened, edited, deleted, transferred, closed, reopened, labeled, unlabeled]
  workflow_dispatch:
  push:
    branches: [main]
    paths: [path/to/file.json]
permissions:
  issues: read
  discussions: read
  contents: read
concurrency:
  group: task-graph
  cancel-in-progress: true
jobs:
  graph:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    steps:
      - uses: ComplexRobot/issue-grapher@main
        with:
          token: ${{ secrets.TASK_GRAPH_TOKEN }}
          config-file: path/to/file.json
```

It differs from the first file in three places:

- `config-file: path/to/file.json` names your settings file. Put your file's path in place of `path/to/file.json`, in both places.
- `contents: read` lets the action fetch the file. No checkout step is needed. The action reads the file from GitHub at the commit that started the run.
- The `push` trigger redraws the chart when you save a change to the file on `main`. If your default branch has another name, write that name in place of `main`. A push to any other branch, or of a tag, starts no run.

### Inputs

All inputs are optional.

| Input | What it does | Default |
|---|---|---|
| `token` | The token that creates and edits the discussion, such as `${{ secrets.TASK_GRAPH_TOKEN }}`. A dry run, or a run whose chart has not changed, does not need it | empty |
| `read-token` | The token that reads issues and the settings file. See below for blockers in other repos | the workflow's own token |
| `config` | Settings as JSON, written in the workflow. Give only the settings you change | empty |
| `config-file` | The path of a JSON settings file in your repo. No file is read unless you name one | empty |
| `dry-run` | `true` draws the chart on the run's summary page and writes nothing | `false` |
| `summary` | `true` puts the link and the chart on the run's summary page, `false` leaves them off | `true` |

A blocker in another repo shows on the chart only if `read-token` can see that repo. The workflow's own token sees your repo and public repos, so a blocker in another private repo needs a personal access token that can read issues there, passed as `read-token`. The `permissions` in the workflow then no longer limit what the run can read, as they apply only to the workflow's own token.

### Outputs

A later step in the same job can read these. Give the action's step an `id`, such as `id: graph`, and read `${{ steps.graph.outputs.result }}`.

| Output | After a normal run | After a dry run |
|---|---|---|
| `result` | `created`, `updated` or `unchanged` | `dry-run` |
| `changed` | `true` if the discussion was created or updated, `false` if it was unchanged | `false` |
| `discussion-number` | the discussion's number | empty |
| `discussion-url` | the link to the discussion | empty |

### What a run prints

Each run prints one short line per stage, then a closing line with the link. For example:

```text
config: defaults, .github/graph.json (3 settings), config input (2 settings)
issues: 9 tasks, 1 outside issue, 11 links
graph: 10 boxes, 11 arrows
discussion: updated #1
Done. Task graph: https://github.com/owner/repo/discussions/1
```

The first line says where the settings came from. A dry run prints the text it would have written and ends with `Done. Dry run, nothing written.`

Above these lines the log shows the action's own script, which contains the words `No Python found`. That text is part of the script, not an error. It becomes an error only on a runner with no Python.

The run's summary page, which opens when you click the run on the Actions tab, starts with the same closing line, with the link, and then shows the chart. If the run fails, the summary shows the error instead.

### Where it runs

It runs on GitHub's own Linux, Windows and macOS runners, such as `ubuntu-latest`, `windows-latest` and `macos-latest`, with the Python that is already on them. It installs nothing. Tested on Python 3.9 to 3.15.

Do not start it from `pull_request` events or from forks. GitHub passes secrets as empty there, so the run cannot write.

`@main` always runs the newest code. To stay on one version, put a full commit SHA from [the commit list](../../commits/main) in place of `main`, such as `ComplexRobot/issue-grapher@` followed by the 40 characters of the SHA, and change it when you want an update.

## Day to day

| To show | Do this on the issue's page |
|---|---|
| A new task | Add the `task` label |
| In progress | Add the `in-progress` label. Remove it to undo |
| Waiting on another issue | In the sidebar, under Relationships, mark it as blocked by that issue |
| Done | Close the issue |
| Gone from the chart | Close it as not planned or as a duplicate |

Adding or removing a "blocked by" link does not start a run, and neither does assigning an issue or setting its milestone. The chart catches up at the next issue change that does, or straight away when you press **Run workflow** on the Actions tab, under Task graph.

## Settings

Every setting has a built-in default, listed below. Two inputs change them, and both are optional:

- `config-file` names a JSON file in your repo.
- `config` holds JSON written in the workflow itself.

Each one changes only the settings it names and keeps the rest. A group such as `styles.done` changes field by field, and a list such as `page.tables` is replaced whole. When both name the same setting, `config` wins. A value of `null` sets that setting to `null`. It does not bring back the default. Both take JSON only.

A change in the workflow file applies from the next run. A change in the settings file redraws the chart when you save it on your default branch, if the workflow has the push trigger from [Keep settings in a file](#keep-settings-in-a-file).

To try the settings without editing a file, open the [settings playground](https://complexrobot.github.io/issue-grapher/), which redraws a sample chart as you change them. When it looks right, copy the changed settings from there into the `config` input, or the full JSON into your settings file.

> [!WARNING]
> An unknown setting or a bad value stops the run with a message that names the setting and where it came from: the file's path, or `config input`. The styling was checked with Mermaid 12.3.0, but GitHub draws the chart with its own version, so an option may look different there.

| Setting | Allowed values | Default |
|---|---|---|
| `theme` | the color scheme: `default`, `base`, `dark`, `forest`, `neutral`, `neo`, `neo-dark`, `redux`, `redux-dark`, `redux-color`, `redux-dark-color` | `redux-dark` |
| `look` | the drawing style: `classic`, `handDrawn`, `neo` | `neo` |
| `direction` | `LR`, `RL`, `TB`, `BT` (left to right, right to left, top to bottom, bottom to top) | `TB` |
| `show_status` | `true` writes each issue's status in bold under its title, `false` shows the title only | `true` |
| `show_done` | `true` draws done issues, `false` leaves them and their arrows off the chart, which keeps a big chart small. Done tasks then appear only in the Done table, if `done` is in `page.tables` | `true` |
| `styles.done` | `fill`, `border` and `text`: the box, border and title color of done tasks, each a color or `null` for the theme's | the theme's fill and text, and a ![lightslategray](docs/swatches/lightslategray.svg) lightslategray border |
| `styles.in_progress` | the same, for issues in progress | the same as `styles.done` |
| `styles.ready` | the same, for ready issues | the same as `styles.done` |
| `styles.blocked` | the same, for blocked issues | the same as `styles.done` |
| `styles.external` | the same, for outside issues, open or closed | the same as `styles.done` |

A color is a color name such as `navy`, or a hex code such as `#1f2937`. A color of `null` leaves it to the theme.

<details><summary>More settings</summary>

| Chart | Allowed values | Default |
|---|---|---|
| `layout` | how boxes are arranged: `dagre`, `elk` | `dagre` |
| `curve` | the shape of the arrows' lines: `basis`, `linear`, `step`, `stepAfter`, `monotoneX` | `basis` |
| `font_family` | font names split by commas, each word starting with a letter and using only letters and digits, or `null` for the theme's font | `Recursive, Georgia, Arial` |
| `font_size` | text size in pixels, 8 to 40, or `null` for the theme's size | `null` |
| `show_numbers` | `true` shows the issue number before its title, `false` the title only | `false` |
| `show_repo` | `true` starts the box of an issue from another repo with that repo's name, such as `PalworldRandomizer` when its owner is your repo's owner and `octocat/Hello-World` when not, and `false` leaves it out. The name is always on its own first line, above the title | `true` |
| `repo_max` | a whole number, 1 or more. A repo name longer than that is cut in the chart, ending in `…`, and a number on its line is never cut. The name stays on one line | `20` |
| `repo_color` | the color of the repo name on a box from another repo. It is gray by default, the same gray as the word `external`. Set another color to change only the repo name, or `null` to give it no color of its own, so it has the same color as the rest of the box's text. While `number_on_own_line` is `true`, the number that `show_numbers` adds joins the name on its line and gets the same color. Otherwise the number has the title's color. The title and the status word keep their own colors | ![darkgray](docs/swatches/darkgray.svg) darkgray |
| `number_on_own_line` | `true` puts the title on a line under the number. In a box from another repo, the number then joins the repo name on its line, such as `PalworldRandomizer#6`. `false` puts the number before the title, on the title's line. It does nothing while `show_numbers` is `false` | `false` |
| `title_max` | a whole number, 1 or more. Longer titles are cut to that length in the chart, ending in `…` | `25` |
| `labels.task` | the label that marks a task | `task` |
| `labels.in_progress` | the label that marks a task in progress | `in-progress` |
| `discussion.category` | the Discussions category for the chart | `Announcements` |
| `discussion.title` | the discussion's title. A run renames the discussion when its title differs | `Live dependency graph` |

> Viewers without Recursive see Georgia, then Arial, as each viewer gets the first font in the list that their browser has.

Labels, category and title can be any text that is not empty.

| Each `styles.<status>` | Allowed values | Default |
|---|---|---|
| `status_color` | the color of the status word, or `null` for the color of the title. It does nothing while `show_status` is `false` | ![mediumpurple](docs/swatches/mediumpurple.svg) mediumpurple for `done`, ![goldenrod](docs/swatches/goldenrod.svg) goldenrod for `in_progress`, ![forestgreen](docs/swatches/forestgreen.svg) forestgreen for `ready`, ![firebrick](docs/swatches/firebrick.svg) firebrick for `blocked`, ![darkgray](docs/swatches/darkgray.svg) darkgray for `external` |
| `shape` | `rectangle`, `rounded`, `pill`, `hexagon`, `slanted`, `cylinder`, `framed` | `rounded` |
| `border_width` | border thickness in pixels, 1 to 10, or `null` for the theme's | `null` |
| `border_style` | `solid`, `dashed` | `dashed` for `external`, `solid` for the rest |
| `bold`, `italic` | `true`, `false` | `false` |

| Arrows | Allowed values | Default |
|---|---|---|
| `arrows.color` | a color, or `null` for the theme's | ![lightslategray](docs/swatches/lightslategray.svg) lightslategray |
| `arrows.width` | thickness in pixels, 1 to 10, or `null` for the theme's. It must be `null` while an arrow style is `thick` | `null` |
| `arrows.style` | `solid`, `dotted`, `thick` | `solid` |
| `arrows.from_external` | the same, for arrows from outside issues | `dotted` |

| Under the chart | Allowed values | Default |
|---|---|---|
| `page.tables` | the status tables to show, in the order listed: `in_progress`, `ready`, `blocked`, `done`, each at most once. Leave a name out to hide its table, or use `[]` to hide them all | `["in_progress", "ready", "blocked", "done"]` |
| `page.done_collapsed` | `true` folds the Done table away under its title, `false` shows it like the other tables | `true` |
| `page.show_counts` | `true` shows the number of issues after each table's title, `false` the title only | `true` |
| `page.show_note` | `true` ends the page with a note that the workflow writes it, `false` leaves the note out | `true` |
| `page.show_credit` | `true` shows a small line with a link to issue-grapher, `false` leaves it out | `true` |

For example, this hides the Done table and keeps the other three:

```json
"page": { "tables": ["in_progress", "ready", "blocked"] }
```

The settings playground leaves these five out, as its preview shows only the chart.

</details>

## Good to know

- The action reads issues with the workflow's own token, which cannot edit a discussion, so it writes with the `token` input. Without it, a run that needs to write stops with an error naming the `token` input.
- Do not edit the discussion by hand. The next run replaces its text.
- The workflow cannot pin the discussion. The repo owner can pin it by hand.

## For developers

`action.yml` defines the action, and it runs `render.py`, which needs only Python 3, with no extra packages. `AGENTS.md` has the commands for scripts and a preview that writes nothing.
