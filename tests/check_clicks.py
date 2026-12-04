"""Click every box of the settings playground's preview in a real browser: each click must open
that box's issue in a new tab (URL from the build script's sample data), leave the playground
tab where it is, and give the new tab no window.opener. The same for the page's own links that
leave it (the intro's link to the repo). One more click after a re-render (a setting changed),
one with the fit toggle on height, then every look x layout: its links keep target and rel, and
every box is clicked (classic and neo draw g.node boxes, handDrawn g.rough-node).

Run: python3 -B check_clicks.py [--keep] [--page FILE]   (exits 1 on any failure)
  The page is built fresh by <checkout>/playground/build.py into the run's temp folder, the
  checkout env TG_REPO_DIR (else the repo this file is in); --page FILE checks another copy (e.g. the
  published page, or an old commit's docs/index.html from git show). The sample data comes from
  the same <checkout>/playground/build.py (override: env TG_BUILD).
  It serves the page from 127.0.0.1 on a free port and drives headless Chromium through the
  puppeteer in tools/node_modules (override: env TG_MMDC_DIR). Nothing reaches the
  network: the page's Mermaid script is answered from that install's own Mermaid (the one
  check_mermaid.py uses) when the versions match, else fetched from the CDN; every other
  outside request is answered locally (pages with a stub, the rest refused).
  Files go to a fresh folder under TMPDIR (tg-clicks-XXXX), removed at the end unless --keep
  or TG_KEEP=1. node runs in its own session; Chromium (which puppeteer starts in a session of
  its own) gets its own profile folder (tg-clicks-profile-XXXX). On every exit (a pass, a
  failure, the TIMEOUT, an exception, Ctrl-C, SIGTERM, SIGHUP) every process group of node, its
  descendants and the processes using that profile is killed, then the profile is removed.
Last line, always one of:
  "clicks: 10/10 box links opened in a new tab; 60/60 in 6 looks x layouts; 1/1 page links"
  "clicks: FAIL, <the first failure>"   (all failures on "  FAIL, ..." lines above it)
"""
import functools
import http.server
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
# The checkout under test: env TG_REPO_DIR (e.g. a git worktree), else the repo this file is in.
REPO_DIR = Path(os.environ.get('TG_REPO_DIR') or Path(__file__).resolve().parent.parent)
PAGE = None                      # None: build the page fresh from the checkout's generator
BUILD = Path(os.environ.get('TG_BUILD') or REPO_DIR / 'playground/build.py')
# The Node packages of tools/package.json: env TG_MMDC_DIR, else tests/tools after `npm ci`.
MMDC = Path(os.environ.get('TG_MMDC_DIR') or HERE / 'tools')
MODULES = MMDC / 'node_modules'
KEEP = '--keep' in sys.argv[1:] or os.environ.get('TG_KEEP') == '1'
TIMEOUT = 150                    # seconds for the whole browser run (normally about 40)
if '--page' in sys.argv[1:]:
    PAGE = Path(sys.argv[sys.argv.index('--page') + 1])

# The browser side. argv: puppeteer dir, page URL, local Mermaid file or '', expected JSON.
# Prints one JSON object: {error} or {boxes, rerender, fith, looks, external}.
CLICKS_JS = r'''
const puppeteer = require(process.argv[2]);
const fs = require('fs');
const [,,, url, mermaidFile, expectedJson, profile] = process.argv;
const expected = JSON.parse(expectedJson);           // [[title, url], ...]
const sleep = ms => new Promise(r => setTimeout(r, ms));
// Every box of every look: classic and neo draw g.node, handDrawn draws g.rough-node; Mermaid
// wraps each one in its link.
const BOX = '#tgp-preview svg g.node, #tgp-preview svg g.rough-node';
const LINK = a => a ? (a.getAttribute('href') || a.getAttributeNS('http://www.w3.org/1999/xlink', 'href')) : null;
(async () => {
  const browser = await puppeteer.launch({ headless: true, userDataDir: profile,
    args: ['--no-sandbox', '--disable-setuid-sandbox'] });
  const out = { external: [] };
  try {
    // Browser-wide interception, so the new tabs' own first requests are caught as well.
    const bs = await browser.target().createCDPSession();
    bs.on('Fetch.requestPaused', async (ev) => {
      const u = ev.request.url, id = ev.requestId;
      try {
        if (u.startsWith('http://127.0.0.1:')) return await bs.send('Fetch.continueRequest', { requestId: id });
        out.external.push(u);
        if (/\/mermaid@[^/]+\/dist\/mermaid(\.min)?\.js$/.test(u)) {
          if (!mermaidFile) return await bs.send('Fetch.continueRequest', { requestId: id });
          return await bs.send('Fetch.fulfillRequest', { requestId: id, responseCode: 200,
            responseHeaders: [{ name: 'Content-Type', value: 'application/javascript' },
                              { name: 'Access-Control-Allow-Origin', value: '*' }],
            body: fs.readFileSync(mermaidFile).toString('base64') });
        }
        if (ev.resourceType === 'Document')
          return await bs.send('Fetch.fulfillRequest', { requestId: id, responseCode: 200,
            responseHeaders: [{ name: 'Content-Type', value: 'text/html' }],
            body: Buffer.from('<!doctype html><title>stub</title>stub').toString('base64') });
        await bs.send('Fetch.failRequest', { requestId: id, errorReason: 'BlockedByClient' });
      } catch (e) { /* the target closed meanwhile */ }
    });
    await bs.send('Fetch.enable', { patterns: [{ urlPattern: '*' }] });

    const page = await browser.newPage();
    await page.setViewport({ width: 1400, height: 1000 });          // before loading
    await page.evaluateOnNewDocument(() => {
      window.__tgClick = null;  // the link the last click event landed in, read both attributes
      document.addEventListener('click', (e) => {
        const a = e.target.closest && e.target.closest('a');
        window.__tgClick = a ? (a.getAttribute('href') ||
          a.getAttributeNS('http://www.w3.org/1999/xlink', 'href')) : '(not in a link)';
      }, true);
    });
    async function load() {
      await page.goto(url, { waitUntil: 'load', timeout: 30000 });
      const ok = await page.waitForFunction((BOX) => window.__tgp && (
        document.querySelector(BOX) || window.__tgp.S.drawError ||
        !document.getElementById('tgp-load').hidden), { timeout: 20000 }, BOX).then(() => true, () => false);
      await page.evaluate(() => { window.__tgAlive = 1; });
      return ok;
    }
    const ok = await load();
    const state = await page.evaluate((BOX) => ({ mermaid: !!window.mermaid,
      nodes: document.querySelectorAll(BOX).length,
      drawError: window.__tgp ? window.__tgp.S.drawError : 'no window.__tgp' }), BOX);
    if (!ok || !state.mermaid || !state.nodes) {
      out.error = !state.mermaid ? 'could not load Mermaid (' + (mermaidFile || 'from the CDN') + ')'
        : 'no preview drawn: ' + (state.drawError || 'timed out');
      return;
    }
    const seen = new Set(await browser.targets());
    const DEF = await page.evaluate(() => ({ look: window.__tgp.S.cfg.look, layout: window.__tgp.S.cfg.layout,
      show_numbers: window.__tgp.S.cfg.show_numbers }));
    out.default = DEF;
    let current = null;     // the settings changed from the defaults, put back after a reload

    // Click an element (through its handle: puppeteer scrolls it into view, measures its centre
    // and clicks there in one call), then look for a new tab. r.want is the expected URL.
    async function clickAndWatch(r, handle) {
      await page.evaluate(() => { window.__tgClick = null; });
      const fresh = browser.waitForTarget(t => t.type() === 'page' && !seen.has(t), { timeout: 2000 })
        .catch(() => null);
      await handle.click();
      const t = await fresh;
      r.stayed = page.url() === url && await page.evaluate(() => window.__tgAlive === 1).catch(() => false);
      r.clickedIn = r.stayed ? await page.evaluate(() => window.__tgClick) : '(the tab left the page)';
      if (!t) { r.got = null; }
      else {
        seen.add(t);
        r.got = t.url();
        const np = await t.page();
        await np.waitForFunction(() => document.readyState === 'complete', { timeout: 5000 }).catch(() => {});
        r.opener = await np.evaluate(() => window.opener === null ? 'null' : 'set').catch(e => 'error ' + e.message);
        await np.close();
      }
      if (!r.stayed) {
        await load();
        if (current) await redraw(current);
      }
      if (r.got !== r.want) r.fail = r.got ? 'opened ' + r.got : 'no new tab' +
        (r.stayed ? '' : ' (the playground tab itself went to the link)');
      else if (!r.stayed) r.fail = 'the playground tab left its page';
      else if (r.clickedIn !== r.want) r.fail = 'the click landed in ' + r.clickedIn;
      else if (r.opener !== 'null') r.fail = 'window.opener is ' + r.opener + ' in the new tab';
      return r;
    }
    // Click the box at index i, in whatever look is drawn now.
    async function clickBox(i, how) {
      const r = { how, i };
      const info = await page.evaluate((i, BOX) => {
        const g = document.querySelectorAll(BOX)[i];
        const a = g && g.closest('a');
        return g ? { label: g.textContent.replace(/\s+/g, ' ').trim(), cls: g.getAttribute('class').split(' ')[0],
          href: a ? (a.getAttribute('href') || a.getAttributeNS('http://www.w3.org/1999/xlink', 'href')) : null,
          target: a ? a.getAttribute('target') : null, rel: a ? a.getAttribute('rel') : null } : null;
      }, i, BOX);
      if (!info) { r.fail = 'no box ' + i; return r; }
      Object.assign(r, info);
      // A sample title in full, or cut by title_max to a prefix ending in '...'.
      const shows = t => info.label.includes(t) || [...t].some((_, k) =>
        k >= 8 && info.label.includes(t.slice(0, k).trimEnd() + '\u2026'));
      const hits = expected.filter(([t]) => shows(t));
      if (hits.length !== 1) { r.fail = 'label matches ' + hits.length + ' sample titles: ' + info.label; return r; }
      r.want = hits[0][1];
      const shape = await page.evaluateHandle((i, BOX) => {
        const g = document.querySelectorAll(BOX)[i];
        return g.querySelector('rect, polygon, path, circle, ellipse') || g;
      }, i, BOX);
      return clickAndWatch(r, shape.asElement());
    }
    // Change settings through the page's own state and wait for the new drawing.
    async function redraw(change) {
      current = change;
      return page.evaluate(async (change, BOX) => {
        const P = window.__tgp, before = document.querySelector('#tgp-preview svg').id;
        for (const [k, v] of Object.entries(change)) P.S.cfg[k] = v;
        P.render();
        for (let k = 0; k < 150; k++) {
          await new Promise(r => setTimeout(r, 50));
          const svg = document.querySelector('#tgp-preview svg');
          if (P.S.drawn === P.S.text && svg && svg.id !== before) break;
        }
        const svg = document.querySelector('#tgp-preview svg');
        const as = [...document.querySelectorAll('#tgp-preview a')];
        return { redrawn: !!svg && svg.id !== before, error: P.S.error || P.S.drawError,
          boxes: document.querySelectorAll(BOX).length,
          links: as.length, newTab: as.filter(a => a.getAttribute('target') === '_blank' &&
            /(^|\s)noopener(\s|$)/.test(a.getAttribute('rel') || '')).length };
      }, change, BOX);
    }
    async function clickAll(how) {
      const n = await page.evaluate((BOX) => document.querySelectorAll(BOX).length, BOX);
      const rs = [];
      // A failed click often sends the tab away and costs a reload: after two failures the
      // rest of this drawing is reported, not clicked, so a broken page still ends in time.
      for (let i = 0; i < n; i++)
        rs.push(rs.filter(r => r.fail).length >= 2 ? { how, i, fail: 'not clicked: two boxes failed before it' }
          : await clickBox(i, how));
      return rs;
    }

    // 1. The page's own links that leave it (everything outside the preview): each must
    //    carry target=_blank and rel=noopener, and a click must open it in a new tab.
    out.pageLinks = [];
    const outside = await page.evaluate(() => [...document.querySelectorAll('a')]
      .filter(a => !a.closest('#tgp-preview'))
      .map((a, k) => ({ k, href: a.getAttribute('href'), text: a.textContent.trim(),
        target: a.getAttribute('target'), rel: a.getAttribute('rel') })));
    for (const l of outside) {
      const r = { how: 'page link "' + l.text + '"', i: l.k, href: l.href, want: new URL(l.href, url).href,
        target: l.target, rel: l.rel };
      if (!/^https?:/.test(l.href) || r.want.startsWith(url.split('#')[0] + '#')) { r.skip = 'stays on the page'; out.pageLinks.push(r); continue; }
      if (l.target !== '_blank' || !/(^|\s)noopener(\s|$)/.test(l.rel || ''))
        r.attrs = 'target=' + l.target + ' rel=' + l.rel;
      const h = await page.evaluateHandle((k) => [...document.querySelectorAll('a')].filter(a => !a.closest('#tgp-preview'))[k], l.k);
      await clickAndWatch(r, h.asElement());
      if (!r.fail && r.attrs) r.fail = 'opened, but ' + r.attrs;
      out.pageLinks.push(r);
    }

    // 2. Every box in the default look.
    out.boxes = await clickAll('default');
    // 3. One click after a re-render, one with the fit toggle on height.
    out.rerender = await redraw({ show_numbers: !DEF.show_numbers });
    out.rerender.click = await clickBox(state.nodes - 1, 'after a re-render (show_numbers ' + !DEF.show_numbers + ')');
    await page.click('#tgp-fith');
    await sleep(300);
    out.fith = await clickBox(0, 'fit to height');
    await page.click('#tgp-fitw');
    // 4. Every look x layout: the links keep target and rel, and every box is clicked.
    out.looks = [];
    for (const look of ['classic', 'handDrawn', 'neo'])
      for (const layout of ['dagre', 'elk']) {
        const lk = { look, layout, ...(await redraw({ look, layout, show_numbers: true })) };
        lk.clicks = await clickAll(look + ' ' + layout);
        out.looks.push(lk);
      }
    await redraw(DEF);
  } catch (e) {
    out.error = 'browser: ' + String(e && e.message || e).split('\n')[0];
  } finally {
    console.log(JSON.stringify(out));
    await browser.close();
  }
})();
'''


def load_build():
    spec = importlib.util.spec_from_file_location('playground_build', BUILD)
    bp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bp)
    return bp


def expected_links(bp):
    """[(title, url)] of every box in the sample: the tasks and their blockers, once each."""
    links = {}
    for issue in bp.sample_issues():
        for i in [issue, *issue['blockedBy']]:
            links[i['url']] = i['title']
    return sorted((t, u) for u, t in links.items())


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Stop(Exception):
    """SIGTERM (or SIGHUP) asks the check to stop: it cleans up like on Ctrl-C."""


def on_signal(signum, frame):
    raise Stop(signal.Signals(signum).name)


def ours(node_pid, profile):
    """pid -> pgid of node, its descendants, and every process naming our Chromium profile."""
    procs = {}
    for d in os.listdir('/proc'):
        if not d.isdigit():
            continue
        try:
            stat = Path('/proc', d, 'stat').read_text()
            cmd = Path('/proc', d, 'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', 'replace')
        except OSError:
            continue
        fields = stat[stat.rindex(')') + 2:].split()      # after "pid (comm) ": state ppid pgrp
        procs[int(d)] = (int(fields[1]), int(fields[2]), cmd)
    found = {node_pid} if node_pid in procs else set()
    found |= {pid for pid, (_, _, cmd) in procs.items() if profile and str(profile) in cmd}
    grew = True
    while grew:
        kids = {pid for pid, (ppid, _, _) in procs.items() if ppid in found} - found
        found |= kids
        grew = bool(kids)
    return {pid: procs[pid][1] for pid in found}


def kill_tree(proc, profile):
    """Kill node and all of Chromium. Puppeteer starts Chromium detached, in a session of its
    own, so node's process group alone would miss it: kill every process group found among
    node's descendants and the processes using our profile folder, until none is left."""
    if proc is None:
        return
    for _ in range(50):
        found = ours(proc.pid, profile)
        found.pop(os.getpid(), None)
        if not found:
            break
        for pgid in set(found.values()) - {os.getpgrp()}:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        for pid in found:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            proc.wait(timeout=0.1)          # reap node; Chromium's processes go to init
        except subprocess.TimeoutExpired:
            pass
        time.sleep(0.1)


def run_browser(expected, mermaid_file, out_dir, profile):
    """Serve the page, run CLICKS_JS, return its JSON result. Raises on a timeout."""
    server = proc = None
    try:
        shutil.copyfile(PAGE, out_dir / 'index.html')
        (out_dir / 'clicks.js').write_text(CLICKS_JS)
        server = http.server.ThreadingHTTPServer(
            ('127.0.0.1', 0), functools.partial(Quiet, directory=str(out_dir)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{server.server_address[1]}/index.html'
        env = dict(os.environ)  # node from PATH
        # Its own session, so the terminal's Ctrl-C reaches only Python, which then kills node
        # and all of Chromium (kill_tree) before it removes the profile.
        proc = subprocess.Popen(['node', str(out_dir / 'clicks.js'), str(MODULES / 'puppeteer'), url,
                                 mermaid_file, json.dumps(expected), str(profile)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env,
                                start_new_session=True)
        try:
            stdout, stderr = proc.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            raise Stop(f'timed out after {TIMEOUT} s') from None
        line = stdout.strip().splitlines()[-1] if stdout.strip() else ''
        try:
            return json.loads(line)
        except ValueError:
            raise Stop(f'the browser script printed no result (exit {proc.returncode}): '
                       f'{stderr.strip()[-300:]}') from None
    finally:
        kill_tree(proc, profile)       # also when node exited but left a Chromium behind
        if server:
            server.shutdown()
            server.server_close()


def report(res, expected, page_urls):
    """Print the per-click lines; return (fails, summary of what passed)."""
    fails = []
    boxes = res['boxes']
    for r in boxes:
        state = 'ok' if 'fail' not in r else 'FAIL, ' + r['fail']
        print(f'  box {r["i"]} ({r.get("cls")}): {r.get("want") or r.get("href")} -> {r.get("got")}: {state}')
    opened = sum('fail' not in r for r in boxes)
    clicked = {r.get('want') for r in boxes if 'fail' not in r}
    if len(boxes) != len(expected) or opened != len(boxes):
        fails.append(f'{opened}/{len(expected)} box links opened in a new tab '
                     f'({len(boxes)} boxes drawn)')
    elif clicked != {u for _, u in expected}:
        fails.append('the boxes opened ' + ', '.join(sorted(clicked)) + ', not the sample links')
    for name, r in (('after a re-render', res['rerender']['click']), ('fit to height', res['fith'])):
        print(f'  {r["how"]}: box {r["i"]} -> {r.get("got")}: {r.get("fail", "ok")}')
        if 'fail' in r:
            fails.append(f'{name}: {r["fail"]}')
    if not res['rerender']['redrawn']:
        fails.append('changing show_numbers did not redraw the preview')
    look_ok = look_all = 0
    for lk in res['looks']:
        name = f'look {lk["look"]} layout {lk["layout"]}'
        ok = [r for r in lk['clicks'] if 'fail' not in r]
        look_ok += len(ok)
        look_all += len(expected)
        kinds = sorted({r['cls'] for r in lk['clicks'] if r.get('cls')})
        print(f'  {name}, show_numbers on: {lk["boxes"]} boxes ({", ".join(map(str, kinds))}), '
              f'{lk["newTab"]}/{lk["links"]} links with target and rel, {len(ok)}/{len(expected)} '
              f'clicks opened their issue in a new tab'
              f'{", error " + lk["error"] if lk["error"] else ""}{"" if lk["redrawn"] else ", NOT redrawn"}')
        if not lk['redrawn'] or lk['error']:
            fails.append(f'{name}: not redrawn{", " + lk["error"] if lk["error"] else ""}')
        if lk['links'] != len(expected) or lk['newTab'] != lk['links']:
            fails.append(f'{name}: {lk["newTab"]}/{lk["links"]} links open a new tab')
        if lk['boxes'] != len(expected):
            fails.append(f'{name}: {lk["boxes"]} boxes found, {len(expected)} expected')
        for r in lk['clicks']:
            if 'fail' in r and 'cls' in r:
                fails.append(f'{name}, box {r["i"]} ({r.get("want") or r.get("href")}): {r["fail"]}')
        skipped = sum('cls' not in r for r in lk['clicks'])
        if skipped:
            fails.append(f'{name}: {skipped} boxes not clicked, after two failed')
        if {r.get('want') for r in ok} != {u for _, u in expected} and len(ok) == len(expected):
            fails.append(f'{name}: the boxes opened other links than the sample\'s')
    pl = res['pageLinks']
    for r in pl:
        print(f'  {r["how"]} -> {r.get("got", r.get("skip"))}: target={r["target"]} rel={r["rel"]}: '
              f'{r.get("fail", "ok")}')
    gone = [r for r in pl if not r.get('skip')]
    if [r['want'] for r in gone] != page_urls:
        fails.append(f'the page\'s outside links are {[r["want"] for r in gone]}, expected {page_urls}')
    for r in gone:
        if 'fail' in r:
            fails.append(f'{r["how"]} ({r["want"]}): {r["fail"]}')
    pl_ok = sum('fail' not in r for r in gone)
    # The browser asks for the new tabs' favicons by itself, and sends no #fragment.
    allowed = {u.split('#')[0] for _, u in expected} | {u.split('#')[0] for u in page_urls}
    other = sorted({u for u in res['external'] if 'mermaid@' not in u and
                    not u.endswith('/favicon.ico')} - allowed)
    if other:
        fails.append('requests outside the sample links: ' + ', '.join(other[:5]))
    summary = (f'{opened}/{len(expected)} box links opened in a new tab; {look_ok}/{look_all} in '
               f'{len(res["looks"])} looks x layouts; {pl_ok}/{len(gone)} page links')
    return fails, summary


def main():
    t0 = time.monotonic()
    out_dir = profile = None
    try:
        global PAGE
        if PAGE is not None and not PAGE.exists():
            return f'no page at {PAGE}'
        if not BUILD.exists():
            return f'no generator at {BUILD}'
        bp = load_build()
        out_dir = Path(tempfile.mkdtemp(prefix='tg-clicks-'))
        if PAGE is None:
            PAGE = out_dir / 'built.html'
            bp.build(PAGE)
        expected = expected_links(bp)
        page_urls = [f'https://github.com/{bp.REPO}']          # the intro's link to the repo
        html = PAGE.read_text(encoding='utf-8')
        pinned = re.search(r'/mermaid@([0-9.]+)/dist/mermaid(?:\.min)?\.js', html)
        local = MODULES / 'mermaid/dist/mermaid.min.js'
        have = json.loads((MODULES / 'mermaid/package.json').read_text())['version'] if local.exists() else None
        mermaid_file = str(local) if pinned and have == pinned.group(1) else ''
        # Chromium's profile: our own folder, removed on every exit path (also with --keep).
        profile = Path(tempfile.mkdtemp(prefix='tg-clicks-profile-'))
        res = run_browser(expected, mermaid_file, out_dir, profile)
        print(f'page {PAGE}, Mermaid {"from " + mermaid_file if mermaid_file else "from the CDN"}, '
              f'default look {res.get("default")}, {time.monotonic() - t0:.1f} s')
        if res.get('error'):
            return res['error']
        fails, summary = report(res, expected, page_urls)
        for f in fails:
            print(f'  FAIL, {f}')
        if fails:
            return f'{fails[0]}' + (f' (and {len(fails) - 1} more, above)' if len(fails) > 1 else '')
        print(f'clicks: {summary}')
        return None
    except KeyboardInterrupt:
        return 'interrupted (Ctrl-C)'
    except Stop as e:
        return str(e) if 'SIG' not in str(e) else f'stopped by {e}'
    except Exception as e:  # noqa: BLE001 - any failure still ends with one summary line
        return f'{type(e).__name__}: {e}'
    finally:
        if profile:
            shutil.rmtree(profile, ignore_errors=True)
        if out_dir:
            if KEEP:
                print(f'kept {out_dir}')
            else:
                shutil.rmtree(out_dir, ignore_errors=True)


def run():
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, on_signal)
    try:
        why = main()
    except BaseException as e:  # a second Ctrl-C or signal during the cleanup itself
        why = f'stopped during cleanup: {type(e).__name__}'
    if why is None:
        return 0
    print(f'clicks: FAIL, {why}', flush=True)
    return 1


if __name__ == '__main__':
    sys.exit(run())
