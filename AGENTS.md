## Files
- `.github/workflows/task-graph.yml`: runs `render.py` on the issue events that can change the graph (opened, edited, deleted, transferred, closed, reopened, labeled, unlabeled), on `workflow_dispatch`, and on a push to the default branch that changes `.github/task-graph/**`.
- `.github/task-graph/render.py`: Python 3, standard library only. Reads every `task` issue and writes the graph.
- `.github/task-graph/config.json`: styling, naming and the page under the graph. Keys are under Config.
- `docs/index.html`: the settings playground page, generated from the `OPTIONS` table in `render.py`. Regenerate it whenever a setting changes, and never edit it by hand.

## Status rules
Only issues labelled `task` are tasks.
| Status | Rule |
|---|---|
| Done | Closed for any reason except not planned or duplicate. A closed External blocker keeps its dashed border. Left out of the graph, with its arrows, while `show_done` is false |
| In progress | Open and labelled `in-progress` |
| Ready | Open, not `in-progress`, and every blocker is closed |
| Blocked | Open, not `in-progress`, and at least one blocker is open |
| Hidden | Closed as not planned or duplicate. Dropped with its arrows |
| External | An open blocker without the `task` label, or in another repository. Drawn with a dashed border by default |

## Output
The graph is the Live dependency graph discussion in the Announcements category. The run finds it by category and by the marker `<!-- task-graph:generated -->` at the start of the body, and creates it if none exists. Never edit its body by hand. The next run overwrites it.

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
A missing key, at any level, uses its default. Top-level keys: `theme`, `look`, `layout`, `direction`, `curve`, `font_family`, `font_size`, `show_status`, `show_done`, `show_numbers`, `show_repo`, `repo_max`, `repo_color`, `number_on_own_line`, `title_max`. Groups: `labels`, `discussion`, `styles.<status>` (box colors, status word color, shape, border, bold, italic for `done`, `in_progress`, `ready`, `blocked`, `external`), `arrows` and `page` (which status tables show and in what order, Done folded or open, counts, note, credit). Every key, its allowed values and default are one row of `OPTIONS` in `render.py`, and are listed in the README's Settings section.

An unknown key fails the run, and the error names the key and the allowed keys. A bad value also fails the run, and the error names the key, the value and what is allowed. `arrows.width` must be null while an arrow style is `thick`.

## Permissions
The workflow declares `issues: read`, `discussions: read` and `contents: read`, and passes `github.token` as `GITHUB_TOKEN` for reads. The `TASK_GRAPH_TOKEN` secret, a token with Discussions read and write, creates and edits the discussion.
