# issue-grapher

A GitHub Actions workflow that draws the issues labelled `task` as a Mermaid dependency graph, coloured by status. The graph lives in one GitHub Discussion that updates itself whenever an issue changes. The live graph for this repo is in [the Task graph discussion](../../discussions/1).

The workflow runs on every issue event, on a manual run, and on a push to `main` that changes `.github/task-graph/**`. Each run reads all issues labelled `task`, works out each status, and writes a flowchart plus lists into a discussion titled `Task graph` in the `Announcements` category. The first run creates the discussion. Later runs rewrite its body only when it changed.

Sample of the output:

```mermaid
---
config:
  theme: neutral
  look: classic
  layout: dagre
---
flowchart LR
  i2["#2 Write design doc"]
  i3["#3 Set up CI pipeline"]
  i4["#4 Build input parser"]
  i5["#5 Build output exporter"]
  i6["#6 Add end-to-end tests"]
  x9["#9 Reserve package name on PyPI"]
  i2 --> i4
  i2 --> i5
  i3 --> i6
  i4 --> i6
  i5 --> i6
  x9 --> i6
  classDef done fill:#d1fae5,stroke:#15803d,color:#064e3b
  classDef in_progress fill:#fef3c7,stroke:#b45309,color:#78350f
  classDef ready fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
  classDef blocked fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
  classDef external fill:#e5e7eb,stroke:#6b7280,color:#1f2937
  class i2 done
  class i3 in_progress
  class i4,i5 ready
  class i6 blocked
  class x9 external
```

## Install

1. Copy these three files into your repo, at the same paths:
   - `.github/workflows/task-graph.yml`
   - `.github/task-graph/render.py`
   - `.github/task-graph/config.json`
2. Create a label named `task`.
3. Turn on Discussions for the repo. It needs an `Announcements` category, which GitHub's default set includes.
4. Create a fine-grained personal access token whose repository access includes your repo and whose repository permission `Discussions` is `Read and write`. Save it as an Actions repository secret named `TASK_GRAPH_TOKEN`, under Settings, Secrets and variables, Actions. GitHub lets the workflow's own token create a discussion but refuses to let it edit one, so the run uses this token for both writes. The token acts as the account that owns it. A discussion the run creates has that account as its author, and an edit is recorded under that account while the author stays the same. Create the token from an account that can post in `Announcements` and edit a discussion another account created, such as the repo owner or an admin. Without the secret, a run that has to create or edit the discussion fails with an error that names `TASK_GRAPH_TOKEN`. A token with an expiry date stops working on that date: from then on a run that has to create or edit the discussion fails with an error ending in `GitHub GraphQL returned HTTP 401` until you save a new token in the secret.
5. Push to `main`. The push changes files under `.github/task-graph/`, so it starts a run. You can also start one by hand with `gh workflow run task-graph.yml` or the "Run workflow" button.

`render.py` is Python 3 and uses only the standard library. The workflow declares its own permissions: `issues: read`, `discussions: read` and `contents: read`. It reads with its own token and writes the discussion with `TASK_GRAPH_TOKEN`.

The run finds its discussion again by its category and by the marker `<!-- task-graph:generated -->` on the first line of the body. Never edit that body by hand, because the next run overwrites it. GitHub has no API to pin a discussion. The repo owner can pin it by hand.

Each run prints one line: `created discussion #N`, `updated discussion #N` or `unchanged discussion #N`. A run that fails prints one line to stderr that starts with `error:` and exits with status 1.

## Mark status

Only issues with the `task` label are tasks. A blocker without the label is drawn as a grey external node.

- Done: close the issue as completed.
- Hidden: close the issue as not planned.
- In progress: add the `in-progress` label. Remove it to undo.
- Blocked: add a "Blocked by" link in the issue sidebar.

Links also work through the API. Add a link with `POST /repos/{owner}/{repo}/issues/{n}/dependencies/blocked_by` and the body field `issue_id`. Set it to the blocker's database id, which is the `id` field of the issue, not its number. Remove a link with `DELETE /repos/{owner}/{repo}/issues/{n}/dependencies/blocked_by/{issue_id}`. GraphQL has `addBlockedBy` and `removeBlockedBy`, which take `issueId` and `blockingIssueId` node ids.

## Status rules

| Status | Rule |
|---|---|
| Done | Closed as completed |
| In progress | Open and labelled `in-progress` |
| Ready | Open, not `in-progress`, and every issue that blocks it is closed |
| Blocked | Open, not `in-progress`, and at least one blocker is open |
| Hidden | Closed as not planned or as duplicate. It is dropped, with every arrow that touches it |
| External | A blocker that has no `task` label, or a blocker in another repository. It still counts toward the status of the issue it blocks, and it is drawn as a grey node |

## Configuration

`.github/task-graph/config.json` holds all styling and naming. A missing key falls back to its default. An unknown key fails the run, and the error names the key and the allowed keys. These values also fail the run, and the error names the key, the value and what is allowed: an unknown `theme`, `look`, `layout` or `direction`, a colour that is neither a hex value nor a word of letters such as a CSS colour name, a `title_max` that is not an integer of 1 or more, and an empty label or discussion string.

| Key | Allowed values | Default |
|---|---|---|
| `theme` | `default`, `base`, `dark`, `forest`, `neutral`, `neo`, `neo-dark`, `redux`, `redux-dark`, `redux-color`, `redux-dark-color` | `neutral` |
| `look` | `classic`, `handDrawn`, `neo` | `classic` |
| `layout` | `dagre`, `elk` | `dagre` |
| `direction` | `LR`, `RL`, `TB`, `BT` | `LR` |
| `title_max` | an integer of 1 or more. Longer titles are cut in the diagram | `60` |
| `labels.task` | label that marks an issue as a task | `task` |
| `labels.in_progress` | label that marks a task as in progress | `in-progress` |
| `discussion.category` | category that holds the graph | `Announcements` |
| `discussion.title` | title of the graph discussion, used only when the discussion is created | `Task graph` |
| `colors.<status>.fill`, `.stroke`, `.color` | colour values, for the statuses `done`, `in_progress`, `ready`, `blocked`, `external` | see below |

Default colours:

| Status | `fill` | `stroke` | `color` |
|---|---|---|---|
| `done` | `#d1fae5` | `#15803d` | `#064e3b` |
| `in_progress` | `#fef3c7` | `#b45309` | `#78350f` |
| `ready` | `#dbeafe` | `#2563eb` | `#1e3a8a` |
| `blocked` | `#fee2e2` | `#dc2626` | `#7f1d1d` |
| `external` | `#e5e7eb` | `#6b7280` | `#1f2937` |

To preview the body without writing anything, run this with a token that can read issues. It does not need `TASK_GRAPH_TOKEN`:

```
GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 .github/task-graph/render.py --dry-run
```

## Changing a link does not start a run

No workflow trigger fires when a blocked-by link changes. The graph shows the change after the next issue event. To redraw at once, run `gh workflow run task-graph.yml` or use the "Run workflow" button on the Actions tab.

## Limits

The run fails with a clear error if the diagram text passes 50,000 characters, the diagram has more than 500 edges, or the body passes 65,536 characters.

## Licence

GNU AGPL-3.0. See `LICENSE`.
