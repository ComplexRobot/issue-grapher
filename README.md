# issue-grapher

Turn your GitHub issues into a colour-coded chart of what is done, what is next and what is stuck.

See it working in this repo: [the Task graph discussion](../../discussions/1).

```mermaid
%%{init: {"theme": "neutral", "look": "classic"}}%%
flowchart LR
  i2["#2 Write design doc"]
  i3["#3 Set up CI pipeline"]
  i4["#4 Build input parser"]
  i6["#6 Add end-to-end tests"]
  x9["#9 Reserve package name on PyPI"]
  i2 --> i4
  i3 --> i6
  i4 --> i6
  x9 --> i6
  classDef done fill:lightgreen,stroke:green,color:darkgreen
  classDef in_progress fill:lemonchiffon,stroke:darkgoldenrod,color:saddlebrown
  classDef ready fill:lightskyblue,stroke:mediumblue,color:navy
  classDef blocked fill:lightpink,stroke:firebrick,color:darkred
  classDef external fill:whitesmoke,stroke:gray,color:darkslategray
  class i2 done
  class i3 in_progress
  class i4 ready
  class i6 blocked
  class x9 external
```

## What it does

issue-grapher is a workflow, a small job that GitHub runs for you on its own servers. Whenever an issue changes, it redraws a chart of every issue labelled `task` and posts it in one Discussion, a forum-style page inside your repo.

- Each box is a task, coloured by its status.
- Each arrow points from an issue to the issue it holds up.
- Under the chart, lists show what is ready, in progress and blocked, with a folded list of what is done.

## What the colours mean

| Colour | Status | When |
|---|---|---|
| ![lightgreen](docs/swatches/lightgreen.svg) | Done | The issue is closed |
| ![lemonchiffon](docs/swatches/lemonchiffon.svg) | In progress | Open and labelled `in-progress` |
| ![lightskyblue](docs/swatches/lightskyblue.svg) | Ready | Open, not in progress, and nothing it waits on is still open |
| ![lightpink](docs/swatches/lightpink.svg) | Blocked | Open, not in progress, and waiting on at least one open issue |
| ![whitesmoke](docs/swatches/whitesmoke.svg) | External | An issue that holds up a task but has no `task` label, or lives in another repo. It still counts when deciding whether a task is blocked |

An issue closed as "not planned" or as a duplicate is left off the chart, with its arrows.

## Set it up

1. Copy these three files into your repo, at the same paths:
   - `.github/workflows/task-graph.yml`
   - `.github/task-graph/render.py`
   - `.github/task-graph/config.json`
2. Create a label (a tag you can put on issues) named `task`.
3. In your repo's Settings, turn on Discussions. Keep the `Announcements` category, which GitHub adds by default.
4. Create a fine-grained personal access token (a key that acts for the account that made it) for your repo with the permission **Discussions: Read and write**, using an account that can post in Announcements and edit other people's discussions, such as the repo owner. Save it as a repository secret (a password the workflow can read) named `TASK_GRAPH_TOKEN`, under Settings, Secrets and variables, Actions.

   A token with an expiry date stops working on that date, so put a new one in the secret before then.
5. Push the files to `main`. This starts the first run, which creates the `Task graph` discussion.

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

All settings live in `.github/task-graph/config.json`. Leave one out to use its default.

An unknown setting or a bad value stops the run with a message that names the setting.

| Setting | Allowed values | Default |
|---|---|---|
| `theme` | `default`, `base`, `dark`, `forest`, `neutral`, `neo`, `neo-dark`, `redux`, `redux-dark`, `redux-color`, `redux-dark-color` | `neutral` |
| `look` | `classic`, `handDrawn`, `neo` | `classic` |
| `layout` | `dagre`, `elk` | `dagre` |
| `direction` | `LR`, `RL`, `TB`, `BT` (left to right, right to left, top to bottom, bottom to top) | `LR` |
| `title_max` | a whole number, 1 or more. Longer titles are cut short in the chart | `60` |
| `labels.task` | the label that marks a task | `task` |
| `labels.in_progress` | the label that marks a task in progress | `in-progress` |
| `discussion.category` | the Discussions category for the chart | `Announcements` |
| `discussion.title` | the discussion's title, used only when it is first created | `Task graph` |
| `colors.<status>.fill`, `.stroke`, `.color` | a colour name such as `navy`, or a hex code such as `#1f2937` | see below |

Labels, category and title can be any text that is not empty. The default colours, for box, border and text:

| Status | `fill` | `stroke` | `color` |
|---|---|---|---|
| `done` | ![lightgreen](docs/swatches/lightgreen.svg) lightgreen | ![green](docs/swatches/green.svg) green | ![darkgreen](docs/swatches/darkgreen.svg) darkgreen |
| `in_progress` | ![lemonchiffon](docs/swatches/lemonchiffon.svg) lemonchiffon | ![darkgoldenrod](docs/swatches/darkgoldenrod.svg) darkgoldenrod | ![saddlebrown](docs/swatches/saddlebrown.svg) saddlebrown |
| `ready` | ![lightskyblue](docs/swatches/lightskyblue.svg) lightskyblue | ![mediumblue](docs/swatches/mediumblue.svg) mediumblue | ![navy](docs/swatches/navy.svg) navy |
| `blocked` | ![lightpink](docs/swatches/lightpink.svg) lightpink | ![firebrick](docs/swatches/firebrick.svg) firebrick | ![darkred](docs/swatches/darkred.svg) darkred |
| `external` | ![whitesmoke](docs/swatches/whitesmoke.svg) whitesmoke | ![gray](docs/swatches/gray.svg) gray | ![darkslategray](docs/swatches/darkslategray.svg) darkslategray |

## Good to know

- The workflow reads issues with GitHub's built-in access, which cannot edit a discussion, so it writes with `TASK_GRAPH_TOKEN`. Without that secret, a run that needs to write stops with an error naming it.
- Do not edit the discussion by hand. The next run replaces its text.
- The workflow cannot pin the discussion. The repo owner can pin it by hand.

## For developers

`render.py` needs only Python 3, with no extra packages. `AGENTS.md` has the commands for scripts and a preview that writes nothing.
