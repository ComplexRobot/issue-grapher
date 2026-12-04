# Tests

Tests for `render.py` and the settings playground. The playground's page is built by `playground/build.py` and published by the Playground workflow. The repo stores no page.

## Run everything

```
cd tests && sh run.sh
```

This runs all six checks. Each one runs even if an earlier one fails. The run ends with one summary line per check and exits 1 if any failed. It took 5 to 15 minutes on a 2-core machine.

## On GitHub: the Tests workflow

`.github/workflows/tests.yml` runs the same checks on `ubuntu-24.04` runners. It starts by itself on every pull request against `main` and on every push to `main`, so nobody starts it by hand. `workflow_dispatch` with the input `run_all` is still there.

On a pull request GitHub checks out its merge commit of the pull request into `main`, so the jobs test the merged result. The first job, `merge-check`, runs the merge checker, which replays the pull request's commits onto `main` and is red when a conflict is left. No other job starts until it is green. When it is red, every test job is skipped and `done` is red. While git itself finds a conflict, GitHub starts no run at all: resolve the conflict and push, and the run starts.

The job `changes` lists the files the change touches and starts only the jobs that read one of them. On a pull request that is the merge commit against `main`, its first parent. Otherwise it is the commit against its one parent, and a commit with two parents fails there. A run on `main` runs every job, also for a merge commit.

| Job | Runs when one of these changed |
|---|---|
| `merge-check` | On a pull request only, before every other job |
| `unit` | Always. The suite reads every tracked file |
| `unit-py36` | `render.py`, `tests/render_tests.py`, `tests/fixtures.py`, `tests/tools/requirements.txt` |
| `mermaid` | `render.py`, `tests/check_mermaid.py`, `tests/fixtures.py`, `tests/tools/package.json`, `tests/tools/package-lock.json`, `tests/tools/puppeteer.json` |
| `markdown` | `render.py`, `tests/check_markdown.py`, `tests/fixtures.py`, `tests/tools/package.json`, `tests/tools/package-lock.json`, `tests/tools/requirements.txt` |
| `playground` | `render.py`, `playground/build.py`, `playground/check.py`, `playground/check.js`, `tests/check_playground.py` |
| `clicks` | `render.py`, `playground/build.py`, `tests/check_clicks.py`, `tests/tools/package.json`, `tests/tools/package-lock.json` |
| `done` | Always. Red unless each job passed or was skipped because `changes` said so |

- The workflow itself and `.gitattributes` start every job. So does a run on `main`, a dispatch with `run_all`, and any path that no list in the `changes` step names, so a new file is never skipped unseen. Files only the suite reads, such as `README.md`, `AGENTS.md` and `docs/swatches/`, start `unit` alone.
- A unit test fails when a tracked file is on no list. When you add a file, add it to the list of each job that reads it, or to `UNIT_ONLY`, in the `changes` step and in `TestsWorkflowTests`.
- `unit-py36` runs the suite with `TG_PYTHON` set to a conda-forge Python 3.6. Both unit jobs get Python 3.5 and 2.7 as `TG_OLD_PYTHONS`. The unit jobs, `mermaid` and `markdown` fail when their log says `NOT RUN`.
- Pinned: Node 22.22.2, Python 3.14.9, the packages of `tools/`, micromamba by version and sha256, and each old Python by version and build. `tools/node_modules` and Chromium are cached by the hash of `tools/package-lock.json`, the old Pythons by their pins in the workflow. A run reads only caches saved on its own branch or on `main`.

## Run one test

```
cd tests && python3 -B -m unittest render_tests.ClassName.test_name
```

The whole unit suite is `python3 -B -m unittest -v render_tests`. Always name the module. No file here matches `test*.py`, so plain `python3 -m unittest` discovers nothing and reports `Ran 0 tests` with `NO TESTS RAN`. That is not a pass.

The name is on purpose. A local cleanup plugin on the maintainer's machine deletes any file named `test_*.py` that an agent names in a command. Do not rename the suite to that pattern.

## Which checkout: TG_REPO_DIR

Unset, every script tests the repo it sits in, the folder above `tests/`. To test another checkout, for example a git worktree with uncommitted changes:

```
TG_REPO_DIR=/path/to/worktree sh run.sh
```

The checkout must be a real git clone with its history. Some tests read old commits with `git show` and list tracked files with `git ls-files`. Every script reads `TG_REPO_DIR`, and so does `playground/build.py`. Several checkouts can be checked at once, because every run writes to its own temporary folders under `TMPDIR`.

## What the checks need

- Python 3.7 or newer runs the suite and the checks. The playground build and its check need 3.8 or newer.
- Node 22 and npx on `PATH`.
- PyYAML. Without it the workflow tests skip and say `NOT RUN`. Install it with `python3 -m pip install -r tools/requirements.txt`, which also installs cmarkgfm.
- The Node packages of `tools/package.json`: mmdc 12.2.0 with Mermaid 12.3.0, puppeteer 25.19.0 and marked 18.4.0. Install them with `npm ci` in `tools/`. Puppeteer then downloads the Chromium it pins into `~/.cache/puppeteer`.

Overrides, all optional:

- `TG_MMDC_DIR`: a folder whose `node_modules` holds mmdc, Mermaid and puppeteer, instead of `tools/`. `check_mermaid.py` and `check_clicks.py` use it. `tools/puppeteer.json` is always the launch config.
- `TG_PYLIB`: a folder holding the cmarkgfm package, instead of `tools/pylib/`. `check_markdown.py` uses it. Without cmarkgfm it checks with marked only.
- `TG_PYTHON`: the Python that runs `render.py` in the suite's subprocess tests, for example a real 3.6. Unset, the suite's own Python.
- `TG_OLD_PYTHONS`: interpreters older than 3.6, paths split by `:`, for the tests of the action step's version check. Unset, those tests skip and say `NOT RUN`.
- `TG_BASH`: the bash that runs the action step's script. Unset, `/bin/bash`.
- `TG_EXTRA_PYTHONS`: more interpreters for the ASCII locale tests, paths split by `:`.
- `TG_KEEP=1`: keep the temporary folders of `check_mermaid.py` and `check_clicks.py`. Same as `--keep`.

marked comes from `tools/node_modules/.bin/marked`. When that is not installed, `check_markdown.py` runs `npx --yes marked@18.4.0`.

## The six checks

- `unit`: `render_tests.py`, with `fixtures.py`. Summary: `Ran N tests, OK`.
- `mermaid`: `check_mermaid.py` renders every fixture and checks each Mermaid block with Mermaid 12.3.0. Summary: `N/N Mermaid files passed`. Its `.mmd` and `.svg` files go to a new `tg-mmd-XXXX` folder, removed at the end.
- `markdown`: `check_markdown.py` renders the tables under the chart with marked and cmark-gfm. Summary: `N/N Markdown renders passed`.
- `playground`: `check_playground.py` builds the page twice with the checkout's `playground/build.py` into a temporary folder, as the Playground workflow does. Both builds must be the same bytes, non-empty and ASCII, and hold the root marker `tgp-preview`. The checkout must hold no built page. With `--published` it also compares the build with the published page, which is true once the workflow deployed that commit. Summary: `playground: OK, ...`.
- `equivalence`: the checkout's own `playground/check.py`, which the Playground workflow runs before it publishes. It compares the playground's JavaScript port with `render.py` over about 12,000 settings. It needs node on `PATH`. Summary: `equivalence: OK, 11986 compared, 0 differing, 54 hint variants reached`.
- `clicks`: `check_clicks.py` builds the page, serves it from 127.0.0.1 and clicks every box of the preview in headless Chromium. Each click must open its sample issue in a new tab with `window.opener` null, and the playground tab must stay. The same holds for the page's link to the repo, after a re-render, with the fit toggle on height, and in every look and layout. Nothing reaches the network: the page's Mermaid script comes from the installed Mermaid 12.3.0, and every other outside request is answered locally. On any exit it kills node and every Chromium it started, then removes Chromium's profile. Summary: `clicks: 10/10 box links opened in a new tab; 60/60 in 6 looks x layouts; 1/1 page links`.

## No bytecode

Run Python with `-B` and `PYTHONDONTWRITEBYTECODE=1`. `run.sh` sets both. A test fails if the checkout holds a `__pycache__` folder.

## Not in the action's download

`.gitattributes` marks `tests/` as `export-ignore`. Users of the action download the repo at their ref as an archive, and that archive leaves `tests/` out. A clone or `actions/checkout` still has it.
