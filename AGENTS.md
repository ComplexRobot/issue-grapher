## Files
- `action.yml`: composite action. Inputs `token`, `config`, `config-file`, `dry-run`, `summary` reach `render.py` as env vars through `env:`, never `${{ }}` in a script line. `token` becomes `GITHUB_TOKEN`, or `github.token` when empty. Outputs `result`, `changed`, `discussion-number`, `discussion-url`, and `history-url` only while `discussion.history` is on.
- `render.py`: one file, Python 3.6 or newer, standard library only. Reads every `task` issue, writes the graph, the outputs and the run summary.
- `.github/workflows/task-graph.yml`: this repo's graph. Checks out and runs `uses: ./` with no config on the issue events that can change the graph (opened, edited, deleted, transferred, closed, reopened, labeled, unlabeled), and, on the default branch only, on `workflow_dispatch` and on a push that changes `render.py`, `action.yml` or the workflow. `test-action.yml` beside it tests the action without writing to the repo: dry runs, plus one job against a stand-in API.
- `playground/build.py`: builds the settings playground page from the `OPTIONS` table in `render.py`. The `Playground` workflow, `.github/workflows/pages.yml`, runs it and publishes the page with GitHub Pages on a push to the default branch that changes `render.py`, `playground/` or the workflow, or on `workflow_dispatch` (default branch only), unless `playground/check.py` finds the page's JavaScript draws differently from `render.py`. Both need Python 3.8 or newer; the check also needs Node. Nothing generated is committed.
- `tests/`: the unit suite `render_tests.py`, the four check scripts and `run.sh`, which runs all six checks. Run one test from `tests/` with `python3 -B -m unittest render_tests.ClassName.test_name`. The Tests workflow, `tests.yml`, starts by itself on every pull request against main and on every push to main. Never start it by hand. On a pull request its first job, `merge-check`, must pass before any test job runs. `test-action.yml` runs on a push to the default branch that changes `render.py`, `action.yml`, its settings file or the workflow. `tests/README.md` lists what each check needs. Main changes only through a pull request. Builders push one commit as `agent/<name>`, open a pull request against main and never push to main. When its checks are green, the landing agent moves main forward to the pull request's one commit. Main never gets a merge commit.

## Status rules
Only issues labeled `task` are tasks.
| Status | Rule |
|---|---|
| Done | Closed for any reason except not planned or duplicate. A closed External blocker keeps its dashed border. Left out of the graph, with its arrows, while `show_done` is false |
| In progress | Open and labeled `in-progress` |
| Ready | Open, not `in-progress`, and every blocker is closed |
| Blocked | Open, not `in-progress`, and at least one blocker is open, even one the token cannot read |
| Hidden | Closed as not planned or duplicate. Dropped with its arrows |
| External | An open blocker without the `task` label, or in another repository. Drawn with a dashed border by default. Open blockers the token cannot read are one `Hidden blocker` box per task, with no link |

## Output
The graph is the Live dependency graph discussion in the Announcements category. The run finds it by category and by the marker `<!-- task-graph:generated -->` at the start of the body, and creates it if none exists. Never edit its body by hand. The next run overwrites it. With `discussion.history` on, a run that creates or updates it then adds a comment holding the body's Mermaid block, or the line standing in for it, then deletes such comments written by the `token` account past the newest `discussion.history_max` (null keeps all), turning the oldest into one note while `discussion.history_notice` is on.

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
Prints the body and writes nothing. The token needs read access to issues. Add `--config-file PATH` for a settings file, `--config JSON` for inline settings.
```
GITHUB_TOKEN=... GITHUB_REPOSITORY=owner/repo python3 render.py --dry-run
```

## Config
This repo has no config file. Defaults are the `OPTIONS` table in `render.py`. Sources, in order: defaults, the `config-file` JSON file, the `config` inline JSON. Each replaces only the keys it names (groups merge key by key, lists are replaced whole), so inline wins. `null` sets null, not the default. JSON only. A missing key, at any level, uses its default. Top-level keys: `theme`, `look`, `layout`, `direction`, `curve`, `font_family`, `font_size`, `show_status`, `show_done`, `show_numbers`, `show_repo`, `repo_max`, `repo_color`, `number_on_own_line`, `title_max`. Groups: `labels`, `discussion`, `styles.<status>` (box colors, status word color, shape, border, bold, italic for `done`, `in_progress`, `ready`, `blocked`, `external`), `arrows` and `page` (which status tables show and in what order, Done folded or open, counts, note, credit). Every key, its allowed values and default are one row of `OPTIONS` in `render.py`, and are listed in the README's Settings section. An unknown key or a bad value fails the run. The error names the key, the value, what is allowed and the source: the file path, or `config input`. `arrows.width` must be null while an arrow style is `thick`.

## Permissions
The action reads and writes with its one `token` input, default `github.token`. Writing the discussion needs a token with Discussions read and write. This repo's workflow declares only `contents: read`, for the checkout, makes a GitHub App token with Discussions write and Issues read from the `APP_CLIENT_ID` variable and the `APP_PRIVATE_KEY` secret, and passes it as `token`. Dry runs and unchanged runs work with the default.
