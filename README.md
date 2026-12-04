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

issue-grapher is a GitHub Action, a ready-made step for a workflow that GitHub runs for you.

It draws your repo's issues labeled `task` as a chart in one Discussion, a forum-style page in your repo. It redraws after most changes to an issue.

- Each box is an issue. Each arrow points to the issue it holds up.
- Issues outside the task list have dashed boxes and dotted arrows.
- Tables under the chart list what is in progress, ready and blocked. The Done table is folded away.

## Colors and statuses

| Status&nbsp;word | Color&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | When |
|---|---|---|
| **done** | <img src="docs/swatches/mediumpurple.svg" alt="purple" width="16" height="16">&nbsp;purple | The issue is closed |
| **in-progress** | <img src="docs/swatches/goldenrod.svg" alt="yellow" width="16" height="16">&nbsp;yellow | Open and labeled `in-progress` |
| **ready** | <img src="docs/swatches/forestgreen.svg" alt="green" width="16" height="16">&nbsp;green | Open, not in progress, and nothing it waits on is still open |
| **blocked** | <img src="docs/swatches/firebrick.svg" alt="red" width="16" height="16">&nbsp;red | Open, not in progress, and waiting on at least one open issue |
| **external** | <img src="docs/swatches/darkgray.svg" alt="gray" width="16" height="16">&nbsp;gray | An open issue that holds up a task but has no `task` label, or lives in another repo, and counts when deciding whether a task is blocked. Once closed, it keeps its dashed border and shows **done** |

Issues closed as "not planned" or as a duplicate are left off, with their arrows. To leave done issues off too, set `show_done` to `false`.

## Set it up

1. Create the labels `task` and `in-progress`. Labels are the tags you can put on issues.
2. In your repo's Settings, turn on Discussions. Keep the `Announcements` category, which GitHub adds by default.
3. Make a token that lets the workflow write the discussion. The workflow's own token cannot.
   - Create a fine-grained personal access token for your repo, with the repo's owner as its resource owner. A token is a key that acts as your account.
   - Give it the permissions **Discussions: Read and write** and **Issues: Read-only**.
   - Save it as a repository secret named `TASK_GRAPH_TOKEN`, under Settings, Secrets and variables, Actions. A secret is a password the workflow can read.
   - If the token has an expiry date, put a new one in the secret before then.

   A GitHub App with the same permissions works too. Its token is made in each run, as in [this repo's workflow](.github/workflows/task-graph.yml). To copy it, create and install your own App, set the `APP_CLIENT_ID` variable and the `APP_PRIVATE_KEY` secret, write `ComplexRobot/issue-grapher@v1` in place of `./`, and drop the `push` trigger, whose `paths` are this repo's files. With a `config-file` in a private repo and no checkout step, also add `permission-contents: read` and give the App **Contents: Read-only**.
4. Add this file to your default branch, usually `main`, as `.github/workflows/task-graph.yml`:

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
         - uses: ComplexRobot/issue-grapher@v1
           with:
             token: ${{ secrets.TASK_GRAPH_TOKEN }}
             config: |
               { "direction": "LR", "show_numbers": true }
   ```

   The `config` lines are optional. They change two [settings](#settings).
5. On the Actions tab, under Task graph, press **Run workflow**. This first workflow run creates the `Live dependency graph` discussion.

To try your settings without writing anything, add `dry-run: true` under `with`.

### Keep settings in a file

To keep settings in a JSON file in your repo, name it in the `config-file` input. The action gets the file in one of two ways, and either works:

- Through the GitHub API, with no checkout step. The action fetches the file at the run's commit, which for issue events is the newest commit on the default branch.
- From a checkout. If an `actions/checkout` step comes before the action, the action reads the file from disk. If an earlier step in the job wrote or changed the file, the action uses that version.

The action looks on disk first. It fetches the file only when there is no copy on disk.

For the API way, use this whole file in place of the one from step 4:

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
      - uses: ComplexRobot/issue-grapher@v1
        with:
          token: ${{ secrets.TASK_GRAPH_TOKEN }}
          config-file: path/to/file.json
```

- Put your file's path in `config-file: path/to/file.json` and in the `push` trigger. That trigger redraws the chart when the file changes.
- If your default branch is not `main`, write its name in place of `main`.
- Your token fetches the file. No checkout step is needed. If your repo is private, also give your token **Contents: Read-only**. `contents: read` lets the workflow's own token fetch it when `token` is empty.

### Inputs

All inputs are optional.

| Input | What it does | Default |
|---|---|---|
| `token` | The token that reads issues and the settings file, and reads and writes the discussion, such as `${{ secrets.TASK_GRAPH_TOKEN }}`. A dry run, or a workflow run that leaves the discussion unchanged, works without it | the workflow's own token |
| `config` | Settings as JSON, written in the workflow. Give only the settings you change | empty |
| `config-file` | The path of a JSON settings file in your repo. No file is read unless you name one | empty |
| `dry-run` | `true` draws the chart on the summary page and writes nothing. With `summary` set to `false`, the chart is only in the log | `false` |
| `summary` | `true` puts the link and the chart on the summary page of the workflow run. That is the page that opens when you click a workflow run on the Actions tab. `false` leaves them off | `true` |

A blocker in another repo shows on the chart only if `token` can see that repo. For a blocker in another private repo, give your token **Issues: Read-only** there too. Without it, an open blocker there shows as a dashed `Hidden blocker` box, its task counts as blocked, and the run warns.

### Outputs

Give the action's step an `id`, such as `graph`. A later step can then read `${{ steps.graph.outputs.result }}`.

| Output | After a normal workflow run | After a dry run |
|---|---|---|
| `result` | `created`, `updated` or `unchanged` | `dry-run` |
| `changed` | `true` if the discussion was created or updated, `false` if it was unchanged | `false` |
| `discussion-number` | the discussion's number | empty |
| `discussion-url` | the link to the discussion | empty |
| `history-url` | the link to the comment that `discussion.history` added, or empty | empty |

### What a run prints

A run's log ends like this:

```text
config: defaults, .github/graph.json (3 settings), config input (2 settings)
issues: 9 tasks, 1 outside issue, 11 links
graph: 10 boxes, 11 arrows
discussion: updated #1
Done. Task graph: https://github.com/owner/repo/discussions/1
```

A dry run prints the text it would write and ends with `Done. Dry run, nothing written.` If a run fails, its summary page shows the error.

Without a working Python 3.6 or newer, the run stops with `No Python found`, `No working Python found` or `Python 3.6 or newer is needed`. Add `actions/setup-python` before the step.

### Where it runs

It works on GitHub's Linux, Windows and macOS runners, such as `ubuntu-latest`, `windows-latest` and `macos-latest`. It uses the Python already on them and installs nothing. It needs Python 3.6 or newer. It is tested on Python 3.6 to 3.15, and on the 3.16 pre-release.

It needs bash on the runner. GitHub's own runners have it. In a job container, install bash and Python first, for example `apk add bash python3` on Alpine.

In `pull_request` runs from forks or Dependabot, secrets are empty, so the action cannot write. Pull requests from a branch of your repo get secrets.

## Day to day

| To show | Do this on the issue's page |
|---|---|
| A new task | Add the `task` label |
| In progress | Add the `in-progress` label. Remove it to undo |
| Waiting on another issue | In the sidebar, under Relationships, mark it as blocked by that issue |
| Done | Close the issue |
| Gone from the chart | Close it as not planned or as a duplicate |

Adding or removing a "blocked by" link, assigning an issue or setting its milestone starts no workflow run. Neither does closing or changing a blocker in another repo. To redraw at once, press **Run workflow** as in [step 5](#set-it-up).

## Settings

Every setting below has a default. Change them with the `config` input or a [settings file](#keep-settings-in-a-file). Both take JSON:

- Each changes only the settings it names. A group such as `styles.done` changes field by field. A list such as `page.tables` is replaced whole.
- When both name the same setting, `config` wins.
- `null` sets a setting to `null`, not back to its default.

A change to `config` shows from the next workflow run. Try settings first in the [settings playground](https://complexrobot.github.io/issue-grapher/), which redraws a sample chart.

> [!WARNING]
> An unknown setting or a bad value stops the workflow run. The error names the setting and where it came from.
>
> Styling was checked with Mermaid 12.3.0, the tool that draws the chart. GitHub may draw some options differently.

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

A color is a color name such as `navy`, or a hex code such as `#1f2937`.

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
| `discussion.history` | `true` adds a comment with the graph each time a run creates or updates the post, even if only its title, tables or a setting changed, as a log, `false` adds none | `false` |
| `discussion.history_max` | a whole number, 1 or more. Keeps only this many log comments and deletes older ones. `null` keeps all | `50` |
| `discussion.history_notice` | `true` leaves a short note at the top of the log saying older comments are deleted, `false` leaves none | `true` |

Viewers see the first font in the list that their browser has. Labels, category and title can be any text that is not empty.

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
{ "page": { "tables": ["in_progress", "ready", "blocked"] } }
```

The settings playground leaves out the `page` settings.

</details>

### Keep a log of changes

With `{"discussion": {"history": true}}` in your settings, each workflow run that creates or updates the discussion post adds a comment with the chart under it, even if only the title, the tables or a setting changed.

Only the newest 50 log comments stay. Set `discussion.history_max` to another number, or `null` to keep all. The oldest becomes a short note that explains the cleanup, or is deleted too if `discussion.history_notice` is `false`.

The action deletes and edits only log comments that its own `token` account wrote, never other comments or the post with the chart. If you later change `token` to another account, the log comments of the old one are no longer cleaned up. If adding the log comment fails after the chart was updated, that entry is missing from the log.

Like the post, a log comment holds at most 65,536 characters. If the comment would be too big, only a run that would change the post fails. It stops before writing anything and says what to change.

## Good to know

- Do not edit the discussion by hand. The next workflow run replaces its text.

## For developers

`action.yml` defines the action and runs `render.py`. [AGENTS.md](AGENTS.md) has the commands and a preview that writes nothing.

The tests are in [tests/](tests). A change to the action and the change to its tests go in the same commit. [tests/README.md](tests/README.md) says how to run one test or all six checks, and what each needs.

## Notes

- A chart too big for the post fails every run, dry runs included.
- If you add a checkout step to the workflow from step 4, also add `contents: read` under `permissions`. Without it, the checkout fails in a private repo.
- If a run fails after it wrote the discussion, the step fails, but the outputs are set. Unless `summary` is `false`, the run summary shows the error, the link and any warning.
