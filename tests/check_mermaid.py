"""Render every fixture, extract its Mermaid block and check it with Mermaid 12.3.0.

Run: python3 check_mermaid.py [--keep]   (writes .mmd and .svg files to a fresh temporary
folder OUT, removed at the end unless --keep or TG_KEEP=1; exits 1 on any failure)
"""
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import fixtures as fx

sys.dont_write_bytecode = True
# The checkout under test: env TG_REPO_DIR (e.g. a git worktree), else the repo this file is in.
REPO_DIR = Path(os.environ.get('TG_REPO_DIR') or Path(__file__).resolve().parent.parent)
RENDER_PY = REPO_DIR / 'render.py'
# The Node packages of tools/package.json (mmdc 12.2.0 with Mermaid 12.3.0, puppeteer 25.19.0):
# the node_modules folder in env TG_MMDC_DIR, else in tests/tools after `npm ci` there. Chromium
# comes from puppeteer's cache, ~/.cache/puppeteer. Node and npx come from PATH.
TOOLS = Path(__file__).resolve().parent / 'tools'
MMDC = Path(os.environ.get('TG_MMDC_DIR') or TOOLS)
MMDC_BIN = MMDC / 'node_modules/.bin/mmdc'
PUPPETEER_JSON = TOOLS / 'puppeteer.json'
# Output: a fresh folder per run under TMPDIR, removed at the end unless --keep or TG_KEEP=1.
KEEP = '--keep' in sys.argv[1:] or os.environ.get('TG_KEEP') == '1'
OUT = Path(tempfile.mkdtemp(prefix='tg-mmd-'))
ENV = dict(os.environ)


def mmdc(path, *args):
    """Check one .mmd file with mmdc: it writes the .svg beside it, exits non-zero on a syntax error."""
    return subprocess.run([str(MMDC_BIN), '-q', '-p', str(PUPPETEER_JSON), '-i', str(path), '-o',
                           str(path.with_suffix('.svg')), *args], env=ENV, capture_output=True,
                          text=True, timeout=180)

spec = importlib.util.spec_from_file_location('task_graph_render', RENDER_PY)
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

# The link rule (always sent) as it must reach every SVG's style block.
LINK_RULES = ('#my-svg a,#my-svg a *{text-decoration:none!important;}',
              '#my-svg .nodeLabel,#my-svg .nodeLabel *{color:inherit!important;}')
# The default status-word colours (show_status on), as they must reach the SVG.
STATUS_RULES = tuple(f'#my-svg .{s} .nodeLabel strong{{color:{c}!important;}}'
                     for s, c in r.STATUS_COLORS.items())
CURVES = next(row[2] for row in r.OPTIONS if row[0] == 'curve')
# The italic hook's rule (another repo's name in a Markdown label), as it must reach the SVG.
# By default it has repo_color's darkgray, the colour of the word `external`.
REPO_RULE = ('#my-svg .nodeLabel em{font-style:inherit;white-space:nowrap;color:darkgray!important;}',)
# Other repos' names: same owner as fx.REPO (short name shown), other owners, one over repo_max,
# and names with every character GitHub allows in them.
REPOS = ('ComplexRobot/PalworldRandomizer', 'octocat/Hello-World',
         'octocat/A-Really-Long-Repository-Name', 'my.org-x/re_po.js-1', 'ComplexRobot/__x__',
         'complexrobot/-_.', 'WWW-MMM/W-W-W-W-W-W')
# GitHub's diagram frame colours each linked label (read from its stylesheet at c5dcad3; light
# mode's link colour here). The rule of c5dcad3, which let this colour through, as a control.
GITHUB_RULE = '.mermaid a, .mermaid a .nodeLabel {color: rgb(9, 105, 218) !important}'
LINK_BLUE = 'rgb(9, 105, 218)'
OLD_LINK_RULE = '.nodeLabel * {color: inherit !important}'
PUPPETEER = MMDC / 'node_modules/puppeteer'
# Prints [[node classes, title colour, colour of the node's label group], ...] for an SVG file
# shown inside a `.mermaid` element under GITHUB_RULE.
TITLES_JS = '''
const puppeteer = require(process.argv[1]);
const svg = require('fs').readFileSync(process.argv[2], 'utf8');
(async () => {
  const browser = await puppeteer.launch({args: ['--no-sandbox', '--disable-setuid-sandbox']});
  const page = await browser.newPage();
  await page.setContent('<style>' + process.argv[3] + '</style><div class="mermaid">' + svg + '</div>');
  console.log(JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('g.node')]
    .map(g => [g.getAttribute('class'), getComputedStyle(g.querySelector('.nodeLabel p')).color,
               getComputedStyle(g.querySelector('g.label')).color]))));
  await browser.close();
})();
'''


def dense(count):
    pairs = [(j, i) for i in range(1, 34) for j in range(1, i)][:count]
    return [fx.issue(i, f'Task {i}', blockers=[fx.blocker(j, f'Task {j}') for j, k in pairs
                                                if k == i]) for i in range(1, 34)]


def every_status(**style):
    return {'styles': {s: dict(style) for s in r.STATUSES}}


def with_empty(items):
    """`items` plus an empty-titled task of each status and an empty-titled external blocker."""
    return items + [
        fx.issue(50, '', 'CLOSED', 'COMPLETED'), fx.issue(51, '', labels=('task', 'in-progress')),
        fx.issue(52, ''), fx.issue(53, '', blockers=[fx.blocker(54, '')])]


def cut(title, size):
    """A title as the chart should show it: at most `size` characters, ending in one `…` if cut."""
    if len(title) > size:
        title = re.sub(r'[\s\x00-\x1f\x7f]+$', '', title[:size - 1]) + '\u2026'
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', title)


def other_repos():
    """A task per hostile title, blocked by an issue of each repo in REPOS."""
    items = fx.all_hostile()
    items[0] = dict(items[0], blockedBy=items[0]['blockedBy'] + [
        fx.blocker(12340 + k, 'T', repo=repo) for k, repo in enumerate(REPOS)])
    return items


def hostile_repos():
    """A task blocked by one issue of another repo per hostile title of the three sets, an
    empty title and one with edge spaces, the repos taken from REPOS in turn."""
    titles = [*fx.HOSTILE.values(), *fx.MARKDOWN_HOSTILE.values(), *fx.STATUS_HOSTILE.values(),
              '', '  edge spaces  ']
    return [fx.issue(1, 'Waits', blockers=[fx.blocker(500 + k, t, repo=REPOS[k % len(REPOS)])
                                           for k, t in enumerate(titles)])]


def cases():
    """(name, issues, config overrides, strings the SVG must contain)."""
    for step in fx.STEPS:
        yield f'sample-{step.replace(" ", "-")}', fx.sample(step), {}, LINK_RULES
    yield 'readme-sample', fx.readme_sample(), {}, LINK_RULES + STATUS_RULES + (
        '#my-svg{font-family:Recursive,Georgia,Arial;', 'edge-pattern-dotted', 'stroke-dasharray:5 5',
        'stroke:lightslategray')
    yield 'mixed', fx.mixed(), {}, LINK_RULES + STATUS_RULES
    yield 'legacy-mixed', fx.mixed(), fx.LEGACY, LINK_RULES + ('fill:lightgreen',)
    yield 'hostile', fx.all_hostile(), {}, ()
    yield 'hostile-long', fx.all_hostile(), {'title_max': 200, 'show_numbers': True}, ()
    yield 'hostile-no-numbers', fx.all_hostile(), {'title_max': 200, 'show_numbers': False}, ()
    yield 'hostile-own-line', fx.all_hostile(), {'title_max': 200, 'show_numbers': True,
                                                 'number_on_own_line': True}, ()
    yield 'hostile-no-numbers-own-line', fx.all_hostile(), {
        'title_max': 200, 'show_numbers': False, 'number_on_own_line': True}, ()
    # show_repo off, with numbers on and off, and on its own line with show_status off.
    yield 'hostile-no-repo', fx.all_hostile(), {'title_max': 200, 'show_repo': False,
                                                'show_numbers': True}, ()
    yield 'hostile-no-repo-no-numbers', fx.all_hostile(), {'title_max': 200, 'show_repo': False}, ()
    yield 'off-hostile-repo-own-line', fx.all_hostile(), {
        'title_max': 200, 'show_status': False, 'number_on_own_line': True}, REPO_RULE
    # Other repos: short name for the same owner, owner/name otherwise, cut to repo_max, in the
    # italic hook with show_status on and off; the box's own italic and bold settings still apply.
    for numbers in (False, True):
        for own in (False, True):
            tag = f'{"-numbers" * numbers}{"-own-line" * own}'
            raw = {'title_max': 200, 'show_numbers': numbers, 'number_on_own_line': own}
            yield f'hostile-repos{tag}', other_repos(), raw, REPO_RULE
            yield f'off-hostile-repos{tag}', other_repos(), {**raw, 'show_status': False}, REPO_RULE
            # Every hostile title on a box of another repo, in its Markdown label.
            yield (f'off-hostile-titles-repos{tag}', hostile_repos(), {**raw, 'show_status': False},
                   REPO_RULE)
    for style in ('italic', 'bold'):
        for on in (True, False):
            yield (f'hostile-repos-{style}-{"on" if on else "off"}', other_repos(), {
                'title_max': 200, 'show_numbers': True, 'styles': {'external': {style: on}}},
                REPO_RULE + ((f'font-{"style" if style == "italic" else "weight"}:{style}',)
                             if on else ()))
    # Another repo's blocker with an empty title, in each layout, with show_status on and off.
    empty = [fx.issue(1, 'Waits', blockers=[fx.blocker(6, '', repo=REPOS[0]),
                                            fx.blocker(7, 'Hi', repo=REPOS[1])])]
    for numbers, own in ((False, False), (True, False), (True, True)):
        for status in (True, False):
            raw = {'show_numbers': numbers, 'number_on_own_line': own, 'show_status': status}
            tag = f'{"-numbers" * numbers}{"-own-line" * own}{"" if status else "-off"}'
            yield f'hostile-repos-empty{tag}', empty, raw, REPO_RULE
    yield 'hostile-repos-max-1', other_repos(), {'title_max': 200, 'repo_max': 1,
                                                 'show_numbers': True}, REPO_RULE
    yield 'hostile-repos-max-60', other_repos(), {'title_max': 200, 'repo_max': 60}, REPO_RULE
    # show_status on (the default), in every shape, numbers on and off, titles in full.
    for shape in r.SHAPES:
        for numbers in (True, False):
            yield (f'shape-{shape}' + ('' if numbers else '-no-numbers'), fx.all_hostile(),
                   {'title_max': 200, 'show_numbers': numbers, **every_status(shape=shape)}, ())
    # Default settings: titles cut to 25 with an ellipsis, no numbers, and empty titles.
    for shape in r.SHAPES:
        yield f'hostile-cut-empty-{shape}', with_empty(fx.all_hostile()), every_status(
            shape=shape), ('\u2026',)
    yield 'hostile-empty-numbers', with_empty(fx.all_hostile()), {'show_numbers': True}, ()
    # show_status off: the plain quoted label of before, and no status-word rules.
    off = {'show_status': False, 'title_max': 200}
    yield 'off-hostile-long', fx.all_hostile(), {**off, 'show_numbers': True}, LINK_RULES
    yield 'off-hostile-no-numbers', fx.all_hostile(), off, ()
    yield 'off-hostile-own-line', fx.all_hostile(), {**off, 'show_numbers': True,
                                                     'number_on_own_line': True}, ()
    yield 'off-cut-empty-hexagon', with_empty(fx.all_hostile()), {
        'show_status': False, **every_status(shape='hexagon')}, ('\u2026',)
    # A status colour of null: no rule for that status, the word takes the text colour.
    yield 'status-colour-null', fx.mixed(), {'styles': {
        'done': {'status_color': None}, 'ready': {'status_color': '#ff00ff'}}}, (
        ' .ready .nodeLabel strong{color:rgb(255, 0, 255)!important;}',
        ' .blocked .nodeLabel strong{color:firebrick!important;}')
    # Box colours null (no classDef at all), and the palette of e93c830 set by hand.
    yield 'all-null', fx.mixed(), fx.ALL_NULL, LINK_RULES + STATUS_RULES
    yield 'e93-palette', fx.mixed(), fx.E93_COLOURS, LINK_RULES + STATUS_RULES + (
        'fill:darkolivegreen', 'stroke:cornflowerblue', 'color:mistyrose')
    yield 'dense-500-edges', dense(500), {}, ()
    yield 'forest-handDrawn-TB', fx.mixed(), {'theme': 'forest', 'look': 'handDrawn',
                                              'direction': 'TB'}, STATUS_RULES
    yield 'neo-RL', fx.mixed(), {'look': 'neo', 'direction': 'RL'}, ()
    yield 'BT', fx.mixed(), {'direction': 'BT'}, ()
    yield 'borders-thick-arrows', fx.mixed(), {
        **every_status(border_width=4, border_style='dashed', bold=True, italic=True),
        'arrows': {'color': '#ff8800', 'style': 'thick', 'from_external': 'solid'}}, (
        'stroke-width:4px', 'stroke-dasharray:5 5', 'font-weight:bold', 'font-style:italic',
        'edge-thickness-thick', 'stroke:#ff8800')
    yield 'dotted-arrows-width', fx.mixed(), {
        **every_status(border_style='solid'),
        'arrows': {'width': 3, 'style': 'dotted', 'from_external': 'solid'}}, (
        'stroke-width:3px', 'edge-pattern-dotted')
    yield 'external-thick', fx.mixed(), {'arrows': {'from_external': 'thick'}}, (
        'edge-thickness-thick',)
    for curve in CURVES:
        yield f'curve-{curve}', fx.sample('2.4 setup'), {'curve': curve}, ()
    yield 'fonts', fx.mixed(), {'font_family': 'DejaVu Serif, Liberation Serif',
                                'font_size': 18}, (
        'font-family:DejaVu Serif,Liberation Serif;', 'font-size:18px')
    # font_family null: the theme's font, arial for neo-dark and Recursive Variable for redux-dark.
    yield 'font-null', fx.mixed(), {'font_family': None, 'theme': 'neo-dark'}, (
        '#my-svg{font-family:arial,sans-serif;',)
    yield 'font-null-redux-dark', fx.mixed(), {'font_family': None, 'theme': 'redux-dark'}, (
        '#my-svg{font-family:"Recursive Variable",arial,sans-serif;',)
    yield 'font-set', fx.mixed(), {'font_family': 'Recursive Variable, Recursive, Arial'}, (
        'font-family:Recursive Variable,Recursive,Arial;',)
    for theme in r.THEMES:
        yield f'theme-{theme}', fx.sample('2.13 final'), {'theme': theme}, ()
    # show_done false: done tasks and their arrows left out, the rest drawn as before.
    yield 'hide-done-readme-sample', fx.readme_sample(), {'show_done': False}, LINK_RULES
    yield 'hide-done-mixed', fx.mixed(), {'show_done': False}, STATUS_RULES[1:]
    yield 'hide-done-final', fx.sample('2.13 final'), {'show_done': False, 'show_numbers': True}, ()
    yield 'hostile-hide-done', with_empty(fx.all_hostile()), {'show_done': False}, ()
    # A closed external blocker, here and in another repo: dashed, with done's word colour.
    closed = [fx.issue(1, 'Waits', blockers=[
        fx.blocker(40, 'Ext', 'CLOSED', 'COMPLETED'), fx.blocker(41, 'Open ext'),
        fx.blocker(42, 'Other', 'CLOSED', 'COMPLETED', repo=fx.OTHER)])]
    yield 'closed-external', closed, {'show_numbers': True}, (
        '#my-svg .closed .nodeLabel strong{color:mediumpurple!important;}', 'stroke-dasharray:5 5',
        *REPO_RULE)
    yield 'closed-external-off', closed, {'show_status': False}, ('stroke-dasharray:5 5',
                                                                  *REPO_RULE)
    yield 'closed-external-hide-done', closed, {'show_done': False}, ()
    # Open blockers the token cannot read: one dashed box per task, no number, no link.
    unread = [fx.issue(1, 'Done', 'CLOSED', 'COMPLETED'),
              dict(fx.issue(3, 'Waits', blockers=[fx.blocker(1, 'Done', 'CLOSED', 'COMPLETED')]),
                   unread=1),
              dict(fx.issue(4, 'Both', blockers=[fx.blocker(41, 'Open ext', repo=fx.OTHER)]),
                   unread=2),
              dict(fx.issue(5, 'Busy', labels=('task', 'in-progress')), unread=1),
              dict(fx.issue(6, 'Closed too', 'CLOSED', 'COMPLETED'), unread=1)]
    yield 'unread', unread, {'show_numbers': True}, (
        'Hidden blocker', '2 hidden blockers', 'stroke-dasharray:5 5')
    yield 'unread-off', unread, {'show_status': False}, ('Hidden blocker', '2 hidden blockers')
    yield 'unread-hide-done', unread, {'show_done': False}, ('Hidden blocker',)
    yield 'unread-own-line-hexagon', unread, {
        'show_numbers': True, 'number_on_own_line': True, 'title_max': 3,
        'styles': {'external': {'shape': 'hexagon'}}, 'arrows': {'from_external': 'thick'}}, (
        'Hidden blocker',)
    yield 'unread-handDrawn-elk', unread, {'look': 'handDrawn', 'layout': 'elk'}, ('Hidden blocker',)
    # repo_color set and null, with show_status on and off.
    yield 'repo-colour', closed, {'show_numbers': True, 'repo_color': '#ff00ff'}, (
        '#my-svg .nodeLabel em{font-style:inherit;white-space:nowrap;color:rgb(255, 0, 255)!important;}',)
    yield 'repo-colour-null', closed, {'repo_color': None}, (
        '#my-svg .nodeLabel em{font-style:inherit;white-space:nowrap;}',)
    yield 'repo-colour-off', closed, {'show_status': False, 'repo_color': 'red'}, (
        '#my-svg .nodeLabel em{font-style:inherit;white-space:nowrap;color:red!important;}',)
    yield 'repo-colour-null-off', closed, {'show_status': False, 'repo_color': None}, (
        '#my-svg .nodeLabel em{font-style:inherit;white-space:nowrap;}',)


def svg_nodes(svg):
    """{node id: label HTML} for each node in an SVG written by mmdc."""
    return dict(re.findall(r'<g class="(?:rough-)?node [^"]*" id="my-svg-flowchart-(\w+?)-\d+".*?'
                           r'<span[^>]*class="nodeLabel[^"]*"[^>]*>(.*?)</span></div>', svg, re.S))


def shown_text(label):
    """Visible text of a label's HTML; a line break or a new paragraph becomes \\n."""
    text = re.sub(r'<br\s*/?>|</p>\s*<p>', '\n', label)
    return html.unescape(re.sub(r'<[^>]+>', '', text)).replace('\u200b', '')


def check(name, issues, overrides, expect):
    config = r.validate_config(overrides)
    body = r.render(issues, config)
    block = body.split('```mermaid\n', 1)[1].split('```', 1)[0]
    path = OUT / f'{name}.mmd'
    path.write_text(block)
    run = mmdc(path)
    problems = [] if run.returncode == 0 else [f'mmdc exit {run.returncode}: '
                                               f'{(run.stderr or run.stdout).strip()[:300]}']
    if not problems:
        svg = path.with_suffix('.svg').read_text()
        expected = len(re.findall(r'^  \w+[\[({]', block, re.M))
        nodes = svg_nodes(svg)
        if len(nodes) != expected:
            problems.append(f'{len(nodes)} node labels in SVG, expected {expected}')
        if 'Syntax error' in svg:
            problems.append('SVG is an error diagram')
        problems += [f'a link on {n}' for n in re.findall(r'^  click (h\d+) ', block, re.M)]
        if not config['show_done'] and re.search(r'^  class \S+ done$', block, re.M):
            problems.append('a done box with show_done off')
        problems += [f'{want!r} not in SVG' for want in expect if want not in svg]
        if config['show_status']:
            problems += status_words(nodes, block, config, issues)
            problems += [f'a rule for {s} in SVG, whose status_color is null' for s in r.STATUSES
                         if config['styles'][s]['status_color'] is None
                         and f' .{s} .nodeLabel strong' in svg]
        else:
            if 'strong' in svg:
                problems.append('a <strong> with show_status off')
            problems += repo_italics(nodes, config, issues)
        if name.startswith(('hostile', 'shape-', 'off-')):
            problems += hostile_text(nodes, config, issues, block)
    print(f'{"OK  " if not problems else "FAIL"} {name}.mmd', *problems, sep='\n     ')
    return not problems


def status_words(nodes, block, config, issues):
    """Exactly one <strong> per node, holding its status word, and no other formatting but, on
    a box that shows another repo's name, one <em> holding that name, and the number when it is
    on its own line."""
    status = {node: name for ids, name in re.findall(r'^  class (\S+) (\w+)$', block, re.M)
              for node in ids.split(',')}
    shown = expected_labels(config, issues)
    problems = []
    for node, label in nodes.items():
        word = status[node].replace('closed', 'done').replace('_', '-')  # a closed external
        strong = re.findall(r'<strong>(.*?)</strong>', label, re.S)
        tags = set(re.findall(r'</?([a-z]+)', label)) - {'p', 'br', 'strong', 'em'}
        if strong != [word] or label.count('<strong') != 1 or tags:
            problems.append(f'{node}: <strong> {strong}, other tags {sorted(tags)}, want {word!r}')
        repo, number, _ = shown[node]
        joined = config['show_numbers'] and config['number_on_own_line']
        want = [repo + (number if joined else '')] if repo else []
        em = [html.unescape(text).replace('\u200b', '') for text in
              re.findall(r'<em>(.*?)</em>', label, re.S)]
        if em != want or label.count('<em') != len(want):
            problems.append(f'{node}: <em> {em}, want {want}')
    return problems


def repo_italics(nodes, config, issues):
    """show_status off: a box that shows another repo's name has one <em> holding that name,
    and the number when it is on its own line, and no other formatting; every other box has no
    formatting at all."""
    shown = expected_labels(config, issues)
    problems = []
    for node, label in nodes.items():
        repo, number, _ = shown[node]
        joined = config['show_numbers'] and config['number_on_own_line']
        want = [repo + (number if joined else '')] if repo else []
        em = [html.unescape(text).replace('\u200b', '') for text in
              re.findall(r'<em>(.*?)</em>', label, re.S)]
        tags = set(re.findall(r'</?([a-z]+)', label)) - {'p', 'br', 'em'}
        if em != want or label.count('<em') != len(want) or tags:
            problems.append(f'{node}: <em> {em}, other tags {sorted(tags)}, want {want}')
    return problems


def expected_labels(config, issues):
    """{node id: (repo name as shown or '', '#n', title)}: another repo's name without the owner
    when it is fx.REPO's owner, cut to repo_max, and only with show_repo."""
    items = {f'i{i["number"]}': ('', f'#{i["number"]}', i['title']) for i in issues}
    blockers = [b for i in issues for b in i['blockedBy']]
    others = sorted({b['repo'].lower() for b in blockers if b['repo'].lower() != fx.REPO.lower()})
    owner = fx.REPO.split('/')[0].lower()
    for b in blockers:
        other = b['repo'].lower() != fx.REPO.lower()
        node = f'x{others.index(b["repo"].lower()) + 1}_{b["number"]}' if other else f'x{b["number"]}'
        name = ''
        if other and config['show_repo']:
            mine = b['repo'].split('/')[0].lower() == owner
            name = cut(b['repo'].split('/', 1)[1] if mine else b['repo'], config['repo_max'])
        items.setdefault(node, (name, f'#{b["number"]}', b['title']))
    # A task's open blockers that the token cannot read: one box, no repo name, no number.
    items.update({f'h{i["number"]}': ('', '', r.unread_text(i['unread'])) for i in issues
                  if i.get('unread')})
    return items


def hostile_text(nodes, config, issues, block):
    """Every title must appear in the SVG exactly as typed (controls become spaces), after its
    number when show_numbers is on, with its status word on the next line when show_status is
    on. Another repo's name, as expected_labels gives it, when show_repo is on, is on its own
    first line, with the number when number_on_own_line is on.
    An empty title shows as one space. With show_status off, as before this option, Mermaid drops
    a plain label's trailing spaces, and an empty title shows as nothing. A box with another
    repo's name keeps its Markdown label then, so its title keeps its edge spaces; with an empty
    title, the space after the number and an empty last line show as nothing."""
    gap = '\n' if config['number_on_own_line'] else ' '
    status = {node: name for ids, name in re.findall(r'^  class (\S+) (\w+)$', block, re.M)
              for node in ids.split(',')}
    items = expected_labels(config, issues)
    problems = []
    for node, label in nodes.items():
        repo, number, title = items[node]
        number = number if config['show_numbers'] else ''
        if repo and config['number_on_own_line']:
            repo, number = repo + number, ''
        title = cut(title, config['title_max'])
        bare = not title
        plain = not config['show_status'] and not repo  # a box with a name: a Markdown label
        if plain:
            title = title.rstrip(' ')
        elif not number:
            title = title or ' '
        want = number + gap + title if number else title
        if plain or (bare and not config['show_status']):
            want = want.rstrip(' ')
        if repo:  # an empty line under the name (empty title, no number there) shows as nothing
            want = repo + ('\n' + want if want.strip() else '')
        if config['show_status']:
            want += '\n' + status[node].replace('_', '-')
        got = shown_text(label)
        if got != want:
            problems.append(f'{node}: shows {got!r}, want {want!r}')
    return problems


def check_link_colour():
    """In GitHub's diagram frame, a linked title takes the theme's node text colour when `text`
    is unset and the configured colour when set, never the link colour; with the rule of
    c5dcad3 the same titles turn link-blue, so the check can see the bug."""
    cases = [('link-colour-default', {}, None), ('link-colour-text', {'styles': {
        'done': {'text': 'yellow'}, 'external': {'text': '#00ffff'}}}, None),
        ('link-colour-old-rule', {}, LINK_BLUE)]
    want_text = {'done': 'rgb(255, 255, 0)', 'external': 'rgb(0, 255, 255)'}
    problems = []
    for name, overrides, forced in cases:
        block = r.render(fx.readme_sample(), r.validate_config(overrides))
        block = block.split('```mermaid\n', 1)[1].split('```', 1)[0]
        if forced:
            new_rule = '.nodeLabel, ' + OLD_LINK_RULE
            if block.count(new_rule) != 1:
                problems.append(f'{name}: link rule not found once')
                continue
            block = block.replace(new_rule, OLD_LINK_RULE)
        path = OUT / f'{name}.mmd'
        path.write_text(block)
        run = mmdc(path, '--no-font-embed')
        if run.returncode:
            problems.append(f'{name}: mmdc exit {run.returncode}')
            continue
        run = subprocess.run(['node', '-e', TITLES_JS, str(PUPPETEER), str(path.with_suffix('.svg')),
                              GITHUB_RULE], env=ENV, capture_output=True, text=True, timeout=180)
        nodes = json.loads(run.stdout) if run.returncode == 0 else []
        if len(nodes) != 5:
            problems.append(f'{name}: {len(nodes)} nodes read, want 5 ({run.stderr.strip()[:200]})')
        for classes, title, theme in nodes:
            status = classes.split()[-1]
            want = forced or (want_text.get(status) if overrides else None) or theme
            if title != want or (not forced and title == LINK_BLUE):
                problems.append(f'{name}: {status} title {title}, want {want}')
    print(f'{"OK  " if not problems else "FAIL"} link colour in GitHub\'s frame', *problems,
          sep='\n     ')
    return not problems


def check_repo_colour():
    """In GitHub's frame, another repo's name (open and closed boxes), and its number when
    number_on_own_line puts it on the name's line, take repo_color, by default the gray of the
    word `external`, with show_status on and off, and nothing else does; a number on the title's line keeps the title's
    colour; null leaves the title's colour. Without `!important` the link rule wins, so the
    check can see it."""
    items = [fx.issue(1, 'Waits', blockers=[fx.blocker(42, 'Other', 'CLOSED', 'COMPLETED',
                                                       repo=fx.OTHER),
                                            fx.blocker(43, 'Open other', repo=fx.OTHER)])]
    js = TITLES_JS.replace(".map(g => [g.getAttribute('class'), getComputedStyle(g.querySelector('.nodeLabel p')).color,",
                           ".map(g => [g.getAttribute('class'), [...g.querySelectorAll('.nodeLabel em, .nodeLabel p, .nodeLabel strong')].map(e => e.tagName + ' ' + getComputedStyle(e).color),")
    lime, gray = 'rgb(0, 255, 0)', 'rgb(169, 169, 169)'
    problems = []
    for name, raw, important, want in (
            ('repo-colour-default-frame', {}, True, gray),
            ('repo-colour-set-frame', {'repo_color': 'lime'}, True, lime),
            ('repo-colour-own-line-frame', {'repo_color': 'lime', 'number_on_own_line': True},
             True, lime),
            ('repo-colour-no-important', {'repo_color': 'lime'}, False, None),
            ('repo-colour-null-frame', {'repo_color': None}, True, None),
            ('repo-colour-off-frame', {'show_status': False}, True, gray),
            ('repo-colour-off-set-frame', {'show_status': False, 'repo_color': 'lime'}, True, lime),
            ('repo-colour-off-null-frame', {'show_status': False, 'repo_color': None}, True, None)):
        block = r.render(items, r.validate_config({'show_numbers': True, **raw}))
        block = block.split('```mermaid\n', 1)[1].split('```', 1)[0]
        if not important:
            block = block.replace('; color: lime !important}', '; color: lime}')
        path = OUT / f'{name}.mmd'
        path.write_text(block)
        run = mmdc(path, '--no-font-embed')
        if run.returncode:
            problems.append(f'{name}: mmdc exit {run.returncode}')
            continue
        run = subprocess.run(['node', '-e', js, str(PUPPETEER), str(path.with_suffix('.svg')),
                              GITHUB_RULE], env=ENV, capture_output=True, text=True, timeout=180)
        nodes = json.loads(run.stdout) if run.returncode == 0 else []
        print('    ', name, nodes)
        ems = [c[3:] for _, cs, _ in nodes for c in cs if c.startswith('EM ')]
        titles = {c[2:] for _, cs, _ in nodes for c in cs if c.startswith('P ')}
        words = {cls.split()[-1]: c[7:] for cls, cs, _ in nodes for c in cs
                 if c.startswith('STRONG ')}
        if len(ems) != 2 or len(titles) != 1 or LINK_BLUE in ems + list(titles):
            problems.append(f'{name}: <em> {ems}, titles {titles}')
            continue
        if set(ems) != {want or next(iter(titles))}:
            problems.append(f'{name}: <em> {ems}, want {want or titles}')
        if want and want in titles:
            problems.append(f'{name}: a title is {want}')
        if not raw and words.get('external') != gray:  # the open box's word, the name's match
            problems.append(f'{name}: external word {words.get("external")}, want {gray}')
    print(f'{"OK  " if not problems else "FAIL"} repo_color in GitHub\'s frame', *problems,
          sep='\n     ')
    return not problems


def check_colours(batch, names):
    """Render one chart per CSS colour name, used as every fill, border, text and arrow colour,
    as one Markdown file of Mermaid blocks that mmdc renders in a single run."""
    blocks = []
    for name in names:
        config = r.validate_config({**every_status(fill=name, border=name, text=name),
                                    'arrows': {'color': name}})
        body = r.render(fx.readme_sample(), config)
        blocks.append('```mermaid\n' + body.split('```mermaid\n', 1)[1].split('```', 1)[0] + '```\n')
    path = OUT / f'css-colours-{batch}.md'
    path.write_text('\n'.join(blocks))
    for old in OUT.glob(f'css-colours-{batch}-out*'):
        old.unlink()
    run = subprocess.run([str(MMDC_BIN), '-q', '-p',
                          str(PUPPETEER_JSON), '-i', str(path), '-o',
                          str(OUT / f'css-colours-{batch}-out.md')], env=ENV, capture_output=True,
                         text=True, timeout=600)
    problems = [] if run.returncode == 0 else [f'mmdc exit {run.returncode}: '
                                               f'{(run.stderr or run.stdout).strip()[:300]}']
    for index, name in enumerate(names, 1):
        svg_path = OUT / f'css-colours-{batch}-out-{index}.svg'
        svg = svg_path.read_text() if svg_path.exists() else ''
        if not svg or 'Syntax error' in svg:
            problems.append(f'{name}: no SVG' if not svg else f'{name}: error diagram')
        elif not all(f'{css}:{name}' in svg for css in ('fill', 'stroke', 'color')):
            problems.append(f'{name}: fill, stroke or color not in SVG')
    print(f'{"OK  " if not problems else "FAIL"} {path.name} ({len(names)} charts)', *problems,
          sep='\n     ')
    return not problems


def main():
    try:
        results = [check(*case) for case in cases()]
        results.append(check_link_colour())
        results.append(check_repo_colour())
        names = fx.CSS_COLOURS
        results += [check_colours(n + 1, names[i:i + 37])
                    for n, i in enumerate(range(0, len(names), 37))]
    finally:
        if KEEP:
            print(f'kept output folder {OUT}')
        else:
            shutil.rmtree(OUT, ignore_errors=True)
    print(f'{sum(results)}/{len(results)} Mermaid files passed on Mermaid 12.3.0')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
