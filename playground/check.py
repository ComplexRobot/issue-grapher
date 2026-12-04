#!/usr/bin/env python3
"""Check that the playground page's JavaScript draws what render.py draws, over about 12,000 settings.
Run from anywhere: python3 playground/check.py [--keep]   (needs Node; --keep keeps the temp folder)
It emits the page's JavaScript into a temp folder, compares, and exits 1 on any difference.
"""
import atexit
import importlib.util
import itertools
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent   # build.py and check.js live here
KEEP = '--keep' in sys.argv[1:]
spec = importlib.util.spec_from_file_location('bp', str(HERE / 'build.py'))
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)
print(f'equivalence: render.py {bp.REPO_RENDER}')
# A fresh temp folder per run, removed on any exit unless --keep is given.
WORK = Path(tempfile.mkdtemp(prefix='tg-check-'))
if not KEEP:
    atexit.register(shutil.rmtree, WORK, True)
# The JavaScript is emitted from this render.py on every run, so a stale copy is never compared.
bp.build(WORK / 'page.html', emit_js=WORK / 'js')


def node(*args):
    """check.js over the temp folder's files; its JSON output. Node's stderr is not captured,
    so its own error shows if the JavaScript throws."""
    return json.loads(subprocess.run(['node', str(HERE / 'check.js'), str(WORK), *args],
                                     stdout=subprocess.PIPE, text=True, check=True).stdout)


r = bp.load_render()
SPEC = bp.build_spec(r)
rng = random.Random(20261202)
SETTINGS = list(r.settings())
NAMES = SPEC['colorNames']
WORDS = ['Arial', 'Helvetica', 'Georgia', 'Times New Roman', 'Fira Code', 'Noto Sans2', 'Recursive']


def rand_colour():
    k = rng.random()
    if k < .45:
        return rng.choice(NAMES)
    if k < .85:
        return '#' + ''.join(rng.choice('0123456789abcdefABCDEF') for _ in range(rng.choice([3, 4, 6, 8])))
    return ''.join(rng.choice('abcdefghijklmnopqrstuvwxyzXYZ') for _ in range(rng.randint(1, 9)))


def rand_font():
    parts = rng.sample(WORDS, rng.randint(1, 3))
    return rng.choice([', ', ',']).join(parts)


def rand_text():
    pool = 'abc XYZ-_ 09 \u00e9@#:`"\\$%<>&\u00a0\u2003\t\u200b'
    return rng.choice(['x', 'wip', 'In Progress', 'doing']) + ''.join(
        rng.choice(pool) for _ in range(rng.randint(0, 6)))


def rand_value(allowed):
    if isinstance(allowed, dict):
        return rng.choice(list(allowed))
    if isinstance(allowed, tuple) and callable(allowed[0]):
        a = bp.classify(r, '', allowed)
        if a['nullable'] and rng.random() < .3:
            return None
        if a['base'] == 'colour':
            return rand_colour()
        if a['base'] == 'font':
            return rand_font()
        if a['base'] == 'text':
            return rand_text()
        if a['base'] == 'names':
            return rng.sample(a['values'], rng.randint(0, len(a['values'])))
        return rng.randint(a['low'], a['high'] or 120)
    return rng.choice(list(allowed))


def put(raw, key, value):
    *groups, last = key.split('.')
    node = raw
    for g in groups:
        node = node.setdefault(g, {})
    node[last] = value


def valid_random():
    raw = {}
    for key, default, allowed, emit in SETTINGS:
        if rng.random() < .55:
            put(raw, key, rand_value(allowed))
    a = raw.get('arrows', {})
    if a.get('width') is not None and 'thick' in (a.get('style'), a.get('from_external')):
        a['width'] = None
    return raw


BAD = ['end', 'default', 'click', 'v', '#12', '#12345', '#1234567', 'red!', 'light gray', '', ' ',
       5, 2.5, 1e-07, 3e-05, -0.25, True, False, None, [1, 'a'], {'x': 1}, '\u00e9', 'a\u2028b',
       'x\x7f', '\t', 'Arial-Bold', "O'Neil", 'Arial,,X', 0, -1, 11, 41, 7, 10 ** 6,
       'thick', 'pill ', 'Neo', 'TB ', '\U0001F600', [], ['done'], ['done', 'done'], ['ready', 'x'],
       [['ready']], ['in_progress', 'ready', 'blocked', 'done']]

cases = []
# 1) defaults, and every single-setting variation
cases.append({})
for key, default, allowed, emit in SETTINGS:
    if isinstance(allowed, dict):
        values = list(allowed)
    elif isinstance(allowed, tuple) and callable(allowed[0]):
        a = bp.classify(r, '', allowed)
        if a['base'] == 'int':
            values = sorted({a['low'], a['low'] + 1, (a['high'] or 60), 13} | ({None} - {None} if not a['nullable'] else set()), key=str)
            values = [v for v in values if v is not None] + ([None] if a['nullable'] else [])
        elif a['base'] == 'colour':
            values = ['white', '#abc', '#abcd', '#a1b2c3', '#a1b2c3d4', 'rebeccapurple', 'Foo'] + ([None] if a['nullable'] else [])
        elif a['base'] == 'font':
            values = ['Arial', 'Comic Sans MS, Arial', 'A1,B2'] + ([None] if a['nullable'] else [])
        elif a['base'] == 'names':
            vs = a['values']
            values = [vs, vs[::-1], [], vs[:1], vs[1:3], vs + vs[:1], ['x'], vs[0], None, [1], [vs[0].upper()],
                      [[vs[0]]], [{'a': 1}], [True], [None]]
        else:
            values = ['wip', ' padded ', 'a@b #c']
    else:
        values = list(allowed)
    for v in values:
        raw = {}
        put(raw, key, v)
        cases.append(raw)
single = len(cases)
# title_max sweep, with numbers / status toggles
for t in range(1, 41):
    for ss in (True, False):
        for sn in (True, False):
            cases.append({'title_max': t, 'show_status': ss, 'show_numbers': sn,
                          'number_on_own_line': rng.random() < .5})
sweep = len(cases) - single
# 2) random valid configs
for _ in range(400):
    cases.append(valid_random())
rand_valid = 400
# 2b) show_done false: on random valid configs and with numbers, statuses and title lengths
for _ in range(150):
    raw = valid_random()
    raw['show_done'] = False
    cases.append(raw)
for t in (1, 5, 25, 60):
    for ss in (True, False):
        cases.append({'show_done': False, 'title_max': t, 'show_status': ss, 'show_numbers': True})
show_done_off = 150 + 8
# 3) invalid: one bad value on top of a random valid config, unknown keys, wrong groups
for _ in range(250):
    raw = valid_random()
    key = rng.choice(SETTINGS)[0]
    put(raw, key, rng.choice(BAD))
    cases.append(raw)
cases += [{'colour': 'x'}, {'styles': {'done': {'fil': 'red'}}}, {'styles': []}, {'arrows': None},
          {'styles': {'done': 5}}, {'zeta': 1, 'alpha': 2}, {'arrows': {'width': 3, 'style': 'thick'}},
          {'arrows': {'width': 3, 'from_external': 'thick'}}, {'labels': {'in_progress': 'WIP'}},
          {'constructor': 1}, {'toString': 'x'}]
json.dump(cases, open(WORK / 'cases.json', 'w'))
cases = json.load(open(WORK / 'cases.json'))   # same types as JS sees


# 4) size guards: the limits lowered (render.py's MAX_EDGES / MAX_DIAGRAM module globals here,
# the spec's maxEdges / maxDiagram in JS) on samples that make each hint step help or not.
def variant(name):
    issues = bp.sample_issues()
    def each(f):
        for i in issues:
            f(i)
            for b in i['blockedBy']:
                f(b)
    if name == 'no_done':           # nothing closed: set show_done to false cannot help
        each(lambda i: i.update(state='OPEN', stateReason=None))
    elif name == 'short_titles':    # one-character titles: lower title_max cannot help
        each(lambda i: i.update(title=i['title'][0]))
    elif name == 'done_unlinked':   # done tasks with no arrows: the edge hint has no done arrow
        for i in issues:
            i['blockedBy'] = [b for b in i['blockedBy'] if b['number'] not in bp.CLOSED]
    elif name == 'closed_ext_only':  # no done task, but closed external blockers (this repo and
        each(lambda i: i.update(state='OPEN', stateReason=None))  # another): show_done helps
        for i in issues:
            if i['number'] in (5, 7):
                i['blockedBy'] += [_rec(11, bp.REPO, 'CLOSED'), _rec(12, 'acme/Other', 'CLOSED')]
    elif name == 'cross':           # open blockers from other repos: show_repo and repo_max help
        for i in issues:
            if i['number'] in (5, 7):
                i['blockedBy'] += [_rec(13, 'some-other-owner/A-Very-Long-Repo-Name', 'OPEN'),
                                   _rec(14, 'ComplexRobot/Other-Repo.js', 'OPEN')]
    elif name == 'cross_one':       # a one-character repo name of this owner: repo_max cannot help
        for i in issues:
            if i['number'] == 7:
                i['blockedBy'] += [_rec(15, 'ComplexRobot/Y', 'OPEN')]
    elif name == 'quotes':          # titles of `"`: show_status off lengthens them (#quot;)
        each(lambda i: i.update(title='"' * 30))
    elif name == 'cross_quotes':    # other repos' boxes with titles of `"`, a Markdown label even
        for i in issues:            # with show_status off: show_status off shortens them, and
            if i['number'] in (5, 7):  # show_repo off (a plain label, #quot;) lengthens them
                i['blockedBy'] += [dict(_rec(20 + k, 'octocat/Up', 'OPEN'), title='"' * 30)
                                   for k in range(6)]
    return issues


_rec = lambda n, repo, st: {'number': n, 'title': f'Ext {n} {st}', 'state': st,
                            'url': f'https://github.com/{repo}/issues/{n}',
                            'stateReason': 'COMPLETED' if st == 'CLOSED' else None, 'repo': repo}
SAMPLES = {n: variant(n) for n in ('sample', 'no_done', 'short_titles', 'done_unlinked',
                                   'closed_ext_only', 'cross', 'cross_one', 'quotes',
                                   'cross_quotes')}
limit_cases = []
for name in SAMPLES:
    for done in (True, False):
        for t in (1, 2, 25):
            for ss in (True, False):
                for sn, sr, rm in itertools.product((True, False), (True, False), (20, 1)):
                    raw = {'show_done': done, 'title_max': t, 'show_status': ss, 'show_numbers': sn,
                           'show_repo': sr, 'repo_max': rm}
                    for e in (0, 2, 5, 10, 11):
                        limit_cases.append({'raw': raw, 'sample': name, 'maxEdges': e,
                                            'maxDiagram': r.MAX_DIAGRAM})
                    for d in (0, 200, 800, 1500, 2500):
                        limit_cases.append({'raw': raw, 'sample': name, 'maxEdges': r.MAX_EDGES,
                                            'maxDiagram': d})
json.dump({'samples': SAMPLES, 'cases': limit_cases}, open(WORK / 'limits.json', 'w'))
limits = json.load(open(WORK / 'limits.json'))


def limited(case):
    saved = r.MAX_EDGES, r.MAX_DIAGRAM, bp.sample_issues
    r.MAX_EDGES, r.MAX_DIAGRAM = case['maxEdges'], case['maxDiagram']
    bp.sample_issues = lambda: limits['samples'][case['sample']]
    try:
        return bp.mermaid_block(r, case['raw'])
    finally:
        r.MAX_EDGES, r.MAX_DIAGRAM, bp.sample_issues = saved


py = [bp.mermaid_block(r, c) for c in cases]
py_limits = [limited(c) for c in limits['cases']]
js_all = node()
js, js_limits = js_all[:len(cases)], js_all[len(cases):]
assert len(js_limits) == len(py_limits)
limit_diff = [i for i, (a, b) in enumerate(zip(py_limits, js_limits)) if a != b]
hits = {}
for o in py_limits:
    if 'over the limit of' in o:
        guard = 'edges' if ' edges, ' in o else 'diagram'
        tail = o.split('. ', 1)[1]
        hits[guard, tail] = hits.get((guard, tail), 0) + 1
for (guard, tail), n in sorted(hits.items()):
    print(f'size guard {guard}: {n} x {tail!r}')
# Each guard under each combination of hint steps must stay reached, or drift could hide: 2 edge
# messages, and 48 diagram ones (each subset of the 6 steps, lower repo_max only with show_repo),
# plus 4 from cross_quotes with show_status off: lower repo_max without show_repo.
print(f'message variants reached={len(hits)}')
assert {g for g, _ in hits} == {'edges', 'diagram'} and len(hits) == 2 + 48 + 4, hits
assert sum('lower repo_max' in t and 'show_repo' not in t for _, t in hits) == 4, hits
# Each step of the diagram hint must be both offered and, in some diagram error, left out.
diagram_tails = [tail for g, tail in hits if g == 'diagram']
for step in ['set show_done to false', 'lower title_max'] + [s for s, _ in r.BOX_STEPS]:
    offered = sum(step in tail for tail in diagram_tails)
    assert 0 < offered < len(diagram_tails), (step, offered)
# show_status on but not offered: titles of `"` grow without it (the quotes sample).
assert any(c['raw']['show_status'] and c['sample'] == 'quotes' and 'diagram has' in o
           and 'show_status' not in o for c, o in zip(limits['cases'], py_limits))
# Other repos' boxes with titles of `"` (cross_quotes): show_status off offered, as it shortens
# them; with show_status off, show_repo off not offered, as it lengthens them, while repo_max is.
assert any(c['raw']['show_status'] and c['raw']['show_repo'] and c['sample'] == 'cross_quotes'
           and 'diagram has' in o and 'set show_status to false' in o
           for c, o in zip(limits['cases'], py_limits))
assert any(not c['raw']['show_status'] and c['raw']['show_repo'] and c['sample'] == 'cross_quotes'
           and 'diagram has' in o and 'lower repo_max' in o and 'show_repo' not in o
           for c, o in zip(limits['cases'], py_limits))
print(f'size-guard cases={len(py_limits)} guard_hits={sum(hits.values())} differing={len(limit_diff)}')
# Only closed external blockers are closed in closed_ext_only: show_done must still be offered.
ext_only = [o for c, o in zip(limits['cases'], py_limits) if c['sample'] == 'closed_ext_only']
ext_hint = (sum('set show_done to false' in o for o in ext_only),
            sum('leaves out closed issues' in o for o in ext_only))
print(f'closed_ext_only: show_done offered in {ext_hint[0]} diagram and {ext_hint[1]} edge guards')
assert all(ext_hint), ext_hint
for i in limit_diff[:5]:
    print('CASE', json.dumps(limits['cases'][i]))
    print('PY', repr(py_limits[i])[-300:])
    print('JS', repr(js_limits[i])[-300:])
diff = [i for i, (a, b) in enumerate(zip(py, js)) if a != b]
errs = sum(o.startswith('ERROR') for o in py)
distinct = len(set(py))
print(f'cases={len(cases)} single={single} sweep={sweep} random_valid={rand_valid} '
      f'errors_expected={errs} distinct_outputs={distinct} compared={len(js)} differing={len(diff)}')
print(f'total compared={len(js_all)} differing={len(diff) + len(limit_diff)}')
valid_rand_errs = sum(o.startswith('ERROR') for o in py[single + sweep:single + sweep + rand_valid])
print('random-valid that render.py rejected:', valid_rand_errs)
off = [i for i, c in enumerate(cases) if isinstance(c, dict) and c.get('show_done') is False]
print(f'show_done false cases={len(off)} (added block {show_done_off}) differing={len(set(off) & set(diff))} '
      f'errors={sum(py[i].startswith("ERROR") for i in off)} '
      f'without_done_boxes={sum(not py[i].startswith("ERROR") and "i2(" not in py[i] and "i4(" not in py[i] for i in off)}')
for i in diff[:5]:
    print('CASE', json.dumps(cases[i])[:300])
    print('PY', repr(py[i])[:600])
    print('JS', repr(js[i])[:600])

# 5) The same cases on a sample with closed external blockers (this repo and another repo).
SAMPLE2 = bp.sample_issues()
for i in SAMPLE2:
    if i['number'] == 7:
        i['blockedBy'] += [_rec(11, bp.REPO, 'CLOSED'), _rec(12, 'acme/Other', 'CLOSED')]
    if i['number'] == 5:
        i['blockedBy'] += [_rec(11, bp.REPO, 'CLOSED'), _rec(13, 'acme/Other', 'OPEN')]
json.dump(SAMPLE2, open(WORK / 'sample2.json', 'w'))


def block2(raw):
    try:
        config = r.validate_config(raw)
        body = r.render(bp.issues_for(config, SAMPLE2), config)
    except r.Fail as error:
        return 'ERROR: ' + str(error)
    if '```mermaid\n' not in body:
        return 'ERROR: ' + body.split('\n')[1]
    return body.split('```mermaid\n', 1)[1].split('```', 1)[0]


py2 = [block2(c) for c in cases]
js2 = node(str(WORK / 'sample2.json'))
diff2 = [i for i, (a, b) in enumerate(zip(py2, js2)) if a != b]
# No backslash inside an f-string expression: Python 3.8 to 3.11 reject it.
closed_class = sum(' closed\n' in o for o in py2)
closed_and_repo = sum(' closed\n' in o and '*acme#47;Other' in o for o in py2)
print(f'closed-external sample: compared={len(js2)} differing={len(diff2)} '
      f'with_closed_class={closed_class} '
      f'with_closed_and_repo={closed_and_repo} '
      f'errors={sum(o.startswith("ERROR") for o in py2)} distinct={len(set(py2))}')
for i in diff2[:3]:
    print('CASE2', json.dumps(cases[i])[:300]); print('PY2', repr(py2[i])[:800]); print('JS2', repr(js2[i])[:800])

# 6) show_repo: the sample plus blockers from other repos, in every show_repo/show_numbers
# combination, with number_on_own_line, show_status, title_max and show_done varied, plus random
# valid configs.
CROSS = bp.sample_issues()
for item in CROSS:
    if item['number'] == 10:
        item['blockedBy'].append({**bp.record(9), 'number': 77, 'title': 'Upstream fix',
                                  'repo': 'ComplexRobot/Other-Repo.js', 'state': 'OPEN',
                                  'url': 'https://github.com/ComplexRobot/Other-Repo.js/issues/77'})
    if item['number'] == 6:
        item['blockedBy'].append({**bp.record(9), 'number': 6, 'title': 'Odd name `x` #1',
                                  'repo': 'my.org-x/re_po.js-1', 'state': 'OPEN',
                                  'url': 'https://github.com/my.org-x/re_po.js-1/issues/6'})
    if item['number'] == 7:
        for k, name in enumerate(('octocat/Hello-World', 'octocat/A-Really-Long-Repository-Name',
                                  'ComplexRobot/PalworldRandomizer', 'complexrobot/__x__',
                                  'ComplexRobotX/near', 'WWW-MMM/W-W-W-W-W-W-W-W-W-W')):
            item['blockedBy'].append({**bp.record(9), 'number': 600 + k, 'title': f'Cross {k}',
                                      'repo': name, 'state': 'OPEN',
                                      'url': f'https://github.com/{name}/issues/{600 + k}'})
xcases = [{'show_repo': sr, 'show_numbers': sn, 'number_on_own_line': ol, 'show_status': ss,
           'title_max': t, 'show_done': sd, 'repo_max': rm}
          for sr in (True, False) for sn in (False, True) for ol in (False, True)
          for ss in (True, False) for t in (1, 25, 200) for sd in (True, False) for rm in (1, 12, 20, 60)]
xcases += [{'show_numbers': sn, 'show_status': ss, 'styles': {'external': {style: on}}}
           for sn in (False, True) for ss in (True, False) for style in ('italic', 'bold') for on in (True, False)]
xcases += [{'show_numbers': sn, 'show_status': ss, 'number_on_own_line': ol, 'repo_color': rc}
           for sn in (False, True) for ss in (True, False) for ol in (False, True)
           for rc in ('darkgray', None, 'lime', '#ff00ff', 'RebeccaPurple')]
xcombos = len(xcases)
xcases += [valid_random() for _ in range(200)]
json.dump({'cases': xcases, 'sample': CROSS}, open(WORK / 'xcases.json', 'w'))
xin = json.load(open(WORK / 'xcases.json'))


def cross_block(raw):
    old = bp.sample_issues
    bp.sample_issues = lambda: xin['sample']
    try:
        return bp.mermaid_block(r, raw)
    finally:
        bp.sample_issues = old


xpy = [cross_block(c) for c in xin['cases']]
xjs = node('x')
xdiff = [i for i, (a, b) in enumerate(zip(xpy, xjs)) if a != b]
x_hook = sum('*Hello#45;World' in o or '*octocat#47;Hello' in o for o in xpy)
x_short = sum('Palworld' in o.split('click')[0] and 'ComplexRobot/Palworld' not in o.split('click')[0]
              and 'ComplexRobot#47;Palworld' not in o.split('click')[0] for o in xpy)
x_cut = sum('Re\u2026' in o or 'Long#45;R\u2026' in o or '\u2026#35;' in o or '\u2026*' in o
            for o in xpy)
x_label = sum('Other-Repo.js#' in o or 'Other-Repo.js ' in o or 'Other-Repo.js\\n' in o
              or 'Other#45;Repo' in o for o in xpy)
print(f'cross-repo cases={len(xin["cases"])} combos={xcombos} compared={len(xjs)} '
      f'differing={len(xdiff)} errors={sum(o.startswith("ERROR") for o in xpy)} '
      f'with_hook={x_hook} same_owner_short={x_short} cut={x_cut} with_repo_label={x_label}')
for i in xdiff[:3]:
    print('XCASE', json.dumps(xin['cases'][i])[:300]); print('PY', repr(xpy[i])[:400]); print('JS', repr(xjs[i])[:400])
assert len(js2) == len(py2) and len(xjs) == len(xpy)
compared = len(js_all) + len(js2) + len(xjs)
differing = len(diff) + len(limit_diff) + len(diff2) + len(xdiff)
# The config errors compared name their source as the playground does: `config input`.
kinds = {k: sum(o.startswith('ERROR: config input: ' + k) for o in py + py2 + xpy)
         for k in ('bad value ', 'unknown key ', '"arrows.width" is ')}
print('config input errors compared: ' + ', '.join(f'{k.strip()}={n}' for k, n in kinds.items()))
assert all(kinds.values()), kinds
assert not any(o.startswith('ERROR: config.json') for o in py + py2 + xpy)
print(f'ALL compared={compared} differing={differing}')
json.dump({'py': py, 'diff': diff, 'py_limits': py_limits, 'limit_diff': limit_diff,
           'diff2': diff2, 'xdiff': xdiff}, open(WORK / 'result.json', 'w'))
if KEEP:
    print(f'work folder kept: {WORK}')
failed = differing or not compared
print(f'equivalence: {"FAIL" if failed else "OK"}, {compared} compared, {differing} differing, '
      f'{len(hits)} hint variants reached')
sys.exit(1 if failed else 0)
