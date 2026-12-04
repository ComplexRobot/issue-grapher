"""Build the settings playground with the checkout's own generator, playground/build.py, twice
into a temporary folder, as the repo's Playground workflow does, and check the page: both builds
are byte for byte the same, non-empty, pure ASCII and hold the page's root marker (tgp-preview).
The repo stores no page any more; the workflow publishes the build with GitHub Pages.

Run: python3 -B check_playground.py [--published]   (exits 1 on a failure; env TG_REPO_DIR
     picks the checkout, else the repo this file is in)
  --published  also fetch the published page (PUBLISHED_URL, override env TG_PAGES_URL) and
               require it to equal the build: true once the workflow deployed this commit.
"""
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
# The checkout under test: env TG_REPO_DIR (e.g. a git worktree), else the repo this file is in.
REPO_DIR = Path(os.environ.get('TG_REPO_DIR') or Path(__file__).resolve().parent.parent)
BUILD = REPO_DIR / 'playground/build.py'
MARKER = b'tgp-preview'
PUBLISHED_URL = os.environ.get('TG_PAGES_URL') or 'https://complexrobot.github.io/issue-grapher/'


def fail(message):
    print(f'playground: FAIL, {message}')
    sys.exit(1)


if not BUILD.is_file():
    fail(f'no generator at {BUILD}')
if (REPO_DIR / 'docs/index.html').exists():
    fail(f'{REPO_DIR / "docs/index.html"} exists: the repo must not store the page')
env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', TG_REPO_DIR=str(REPO_DIR))
pages = []
with tempfile.TemporaryDirectory(prefix='tgp-check-') as tmp:
    for name in ('a', 'b'):
        out = Path(tmp, name, 'index.html')
        run = subprocess.run([sys.executable, '-B', str(BUILD), '--out', str(out)], env=env,
                             cwd=tmp, capture_output=True, text=True)
        if run.returncode != 0:
            fail(f'{BUILD} exited {run.returncode}: {run.stderr.strip()[-300:]}')
        pages.append(out.read_bytes() if out.exists() else b'')
page = pages[0]
if not page:
    fail('the build wrote an empty page, or none')
if pages[1] != page:
    fail('two builds differ: the build is not deterministic')
if not page.isascii():
    fail('the page is not pure ASCII')
if MARKER not in page:
    fail(f'the page lacks the root marker {MARKER.decode()}')
if list(REPO_DIR.rglob('__pycache__')):
    fail(f'a __pycache__ folder is in {REPO_DIR}')
note = ''
if '--published' in sys.argv[1:]:
    with urllib.request.urlopen(PUBLISHED_URL, timeout=30) as resp:
        live = resp.read()
    if live != page:
        fail(f'the published page {PUBLISHED_URL} ({len(live)} bytes) differs from the build '
             f'({len(page)} bytes)')
    note = f', equal to the published page {PUBLISHED_URL}'
print(f'playground: OK, {BUILD} builds the same page twice ({len(page)} bytes){note}')
