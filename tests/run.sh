#!/bin/sh
# All six checks of render.py and the playground, against one checkout:
#   1. unit suite (python3 -m unittest render_tests), 2. Mermaid 12.3.0 syntax check of every fixture,
#   3. GitHub-flavoured Markdown check of the tables under the chart, 4. the checkout's
#   playground/build.py builds the same page twice, 5. equivalence of the playground's
#   JavaScript port with render.py (the checkout's playground/check.py), 6. a click on every
#      box of a freshly built page's preview in every look x layout, and on the page's own
#      outside link, opens its link in a new tab.
# The checkout is env TG_REPO_DIR (e.g. a git worktree); unset means the repo this file is in.
# Node, npx and python3 come from PATH. See README.md for the tools each check needs.
# Every check runs even if an earlier one fails; the closing block repeats each summary line,
# and the exit status is 1 when any check failed.
cd "$(dirname "$0")" || exit 1
export PYTHONDONTWRITEBYTECODE=1
if [ -n "$TG_REPO_DIR" ] && [ ! -d "$TG_REPO_DIR" ]; then
    echo "run.sh: TG_REPO_DIR=$TG_REPO_DIR is not a folder" >&2
    exit 2
fi
repo=${TG_REPO_DIR:-$(cd .. && pwd)}
echo "run.sh: checkout $repo${TG_REPO_DIR:+ (TG_REPO_DIR)}"
logs=$(mktemp -d "${TMPDIR:-/tmp}/tg-run-XXXXXX") || exit 1
failed=''

# check NAME PATTERN COMMAND...: run COMMAND, keep its output, record its summary line (the
# last output line matching PATTERN, all matches joined by ", " for the unit suite).
check() {
    name=$1 pattern=$2
    shift 2
    { "$@" 2>&1; echo $? > "$logs/$name.rc"; } | tee "$logs/$name.log"
    if [ "$name" = unit ]; then
        line=$(grep -E "$pattern" "$logs/$name.log" | sed 's/ in [0-9.]*s$//' | tail -n 2 | paste -sd, - | sed 's/,/, /')
    else
        line=$(grep -E "$pattern" "$logs/$name.log" | tail -n 1)
        line=${line#"$name: "}
    fi
    if [ "$(cat "$logs/$name.rc")" != 0 ]; then
        failed="$failed $name"
        line="FAILED (exit $(cat "$logs/$name.rc")) ${line:-(no summary line)}"
    fi
    echo "$name: $line" >> "$logs/summary"
}

check unit '^(Ran [0-9]+ tests|OK|FAILED)' python3 -B -m unittest -v render_tests
check mermaid 'Mermaid files' python3 -B check_mermaid.py
check markdown 'Markdown renders' python3 -B check_markdown.py
check playground '^playground: ' python3 -B check_playground.py
check equivalence '^equivalence: (OK|FAIL)' \
    python3 -B "$repo/playground/check.py"
check clicks '^clicks: ' python3 -B check_clicks.py

echo
echo "== summary (checkout $repo) =="
cat "$logs/summary"
rm -rf "$logs"
if [ -n "$failed" ]; then
    echo "run.sh: FAILED:$failed"
    exit 1
fi
echo "run.sh: all 6 checks passed"
