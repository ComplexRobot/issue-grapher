## Files
- `.github/workflows/task-graph.yml`: runs `render.py` on every issue event, on `workflow_dispatch`, and on a push to `main` that changes `.github/task-graph/**`.
- `.github/task-graph/render.py`: Python 3, standard library only. Reads every `task` issue and writes the graph.
- `.github/task-graph/config.json`: styling and naming. Keys are under Config.

## Status rules
Only issues labelled `task` are tasks.
| Status | Rule |
|---|---|
| Done | Closed for any reason except not planned or duplicate |
| In progress | Open and labelled `in-progress` |
| Ready | Open, not `in-progress`, and every blocker is closed |
| Blocked | Open, not `in-progress`, and at least one blocker is open |
| Hidden | Closed as not planned or duplicate. Dropped with its arrows |
| External | A blocker without the `task` label, or a blocker in another repository. Drawn grey |

## Output
The graph is the Task graph discussion in the Announcements category. The run finds it by category and by the marker `<!-- task-graph:generated -->` at the start of the body, and creates it if none exists. Never edit its body by hand. The next run overwrites it.

## Mark status
Replace `N` and `BLOCKER_DB_ID`. gh fills in `{owner}/{repo}` from the checkout. In link commands `N` is the blocked issue. GraphQL `addBlockedBy` and `removeBlockedBy` do the same with `issueId` and `blockingIssueId` node ids.

- Done: `gh api -X PATCH repos/{owner}/{repo}/issues/N -f state=closed -f state_reason=completed`
- Hidden: the same call with `-f state_reason=not_planned`
- Add `in-progress`: `gh api -X POST repos/{owner}/{repo}/issues/N/labels -f 'labels[]=in-progress'`
- Remove `in-progress`: `gh api -X DELETE repos/{owner}/{repo}/issues/N/labels/in-progress`
- Blocker database id, with the blocker's number as `N`: `gh api repos/{owner}/{repo}/issues/N --jq .id`
- Add a link: `gh api -X POST repos/{owner}/{repo}/issues/N/dependencies/blocked_by -F issue_id=BLOCKER_DB_ID`
- Remove a link: `gh api -X DELETE repos/{owner}/{repo}/issues/N/dependencies/blocked_by/BLOCKER_DB_ID`

After any link change, run `gh workflow run task-graph.yml`. No workflow trigger fires on a link change.

## Local preview
Prints the body and writes nothing. The token needs read access to issues.
```
GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 .github/task-graph/render.py --dry-run
```

## Config
A missing key uses its default. `theme`: `default`, `base`, `dark`, `forest`, `neutral` (default), `neo`, `neo-dark`, `redux`, `redux-dark`, `redux-color`, `redux-dark-color`. `look`: `classic` (default), `handDrawn`, `neo`. `layout`: `dagre` (default), `elk`. `direction`: `LR` (default), `RL`, `TB`, `BT`. `title_max`: an integer of 1 or more, default `60`. `labels.task`: default `task`. `labels.in_progress`: default `in-progress`. `discussion.category`: default `Announcements`. `discussion.title`: default `Task graph`, used only when the discussion is created. `colors.<status>.fill`, `.stroke` and `.color` for `done`, `in_progress`, `ready`, `blocked` and `external`.

An unknown key fails the run, and the error names the key and the allowed keys. These values also fail the run, and the error names the key, the value and what is allowed: an unknown `theme`, `look`, `layout` or `direction`, a colour that is neither a hex value nor a word of letters such as a CSS colour name, a `title_max` that is not an integer of 1 or more, and an empty label or discussion string.

## Permissions
The workflow declares `issues: read`, `discussions: read` and `contents: read`, and passes `github.token` as `GITHUB_TOKEN` for reads. The `TASK_GRAPH_TOKEN` secret, a token with Discussions read and write, creates and edits the discussion.
