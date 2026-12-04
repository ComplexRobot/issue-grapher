#!/usr/bin/env python3
"""Build the settings playground: one static HTML page made from render.py's OPTIONS table.
Run from anywhere: python3 playground/build.py --out _site/index.html
The page is the same, byte for byte, on every run. Nothing it writes belongs in the repo.
--emit-js DIR also writes the page's JavaScript and data, to test them against render.py.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

# The repo to build from: the folder above playground/, or env TG_REPO_DIR (a worktree, say).
REPO_DIR = Path(os.environ.get('TG_REPO_DIR') or Path(__file__).resolve().parent.parent)
REPO_RENDER = REPO_DIR / 'render.py'
MERMAID_VERSION = '12.3.0'
MERMAID_URL = f'https://cdn.jsdelivr.net/npm/mermaid@{MERMAID_VERSION}/dist/mermaid.min.js'
REPO = 'ComplexRobot/issue-grapher'
MAX_BYTES = 200_000
# Layout values the CDN Mermaid cannot draw; filled in after a browser check (none so far).
UNAVAILABLE = {}

# The CSS color names (CSS Color 4, as in the color-name package) with their hex values. The
# page offers those render.py accepts as a color (reserved words are filtered out in build_spec).
COLOR_NAMES = '''
aliceblue #f0f8ff antiquewhite #faebd7 aqua #00ffff aquamarine #7fffd4 azure #f0ffff
beige #f5f5dc bisque #ffe4c4 black #000000 blanchedalmond #ffebcd blue #0000ff
blueviolet #8a2be2 brown #a52a2a burlywood #deb887 cadetblue #5f9ea0 chartreuse #7fff00
chocolate #d2691e coral #ff7f50 cornflowerblue #6495ed cornsilk #fff8dc crimson #dc143c
cyan #00ffff darkblue #00008b darkcyan #008b8b darkgoldenrod #b8860b darkgray #a9a9a9
darkgreen #006400 darkgrey #a9a9a9 darkkhaki #bdb76b darkmagenta #8b008b
darkolivegreen #556b2f darkorange #ff8c00 darkorchid #9932cc darkred #8b0000
darksalmon #e9967a darkseagreen #8fbc8f darkslateblue #483d8b darkslategray #2f4f4f
darkslategrey #2f4f4f darkturquoise #00ced1 darkviolet #9400d3 deeppink #ff1493
deepskyblue #00bfff dimgray #696969 dimgrey #696969 dodgerblue #1e90ff firebrick #b22222
floralwhite #fffaf0 forestgreen #228b22 fuchsia #ff00ff gainsboro #dcdcdc ghostwhite #f8f8ff
gold #ffd700 goldenrod #daa520 gray #808080 green #008000 greenyellow #adff2f grey #808080
honeydew #f0fff0 hotpink #ff69b4 indianred #cd5c5c indigo #4b0082 ivory #fffff0
khaki #f0e68c lavender #e6e6fa lavenderblush #fff0f5 lawngreen #7cfc00 lemonchiffon #fffacd
lightblue #add8e6 lightcoral #f08080 lightcyan #e0ffff lightgoldenrodyellow #fafad2
lightgray #d3d3d3 lightgreen #90ee90 lightgrey #d3d3d3 lightpink #ffb6c1 lightsalmon #ffa07a
lightseagreen #20b2aa lightskyblue #87cefa lightslategray #778899 lightslategrey #778899
lightsteelblue #b0c4de lightyellow #ffffe0 lime #00ff00 limegreen #32cd32 linen #faf0e6
magenta #ff00ff maroon #800000 mediumaquamarine #66cdaa mediumblue #0000cd
mediumorchid #ba55d3 mediumpurple #9370db mediumseagreen #3cb371 mediumslateblue #7b68ee
mediumspringgreen #00fa9a mediumturquoise #48d1cc mediumvioletred #c71585
midnightblue #191970 mintcream #f5fffa mistyrose #ffe4e1 moccasin #ffe4b5
navajowhite #ffdead navy #000080 oldlace #fdf5e6 olive #808000 olivedrab #6b8e23
orange #ffa500 orangered #ff4500 orchid #da70d6 palegoldenrod #eee8aa palegreen #98fb98
paleturquoise #afeeee palevioletred #db7093 papayawhip #ffefd5 peachpuff #ffdab9
peru #cd853f pink #ffc0cb plum #dda0dd powderblue #b0e0e6 purple #800080
rebeccapurple #663399 red #ff0000 rosybrown #bc8f8f royalblue #4169e1 saddlebrown #8b4513
salmon #fa8072 sandybrown #f4a460 seagreen #2e8b57 seashell #fff5ee sienna #a0522d
silver #c0c0c0 skyblue #87ceeb slateblue #6a5acd slategray #708090 slategrey #708090
snow #fffafa springgreen #00ff7f steelblue #4682b4 tan #d2b48c teal #008080 thistle #d8bfd8
tomato #ff6347 turquoise #40e0d0 violet #ee82ee wheat #f5deb3 white #ffffff
whitesmoke #f5f5f5 yellow #ffff00 yellowgreen #9acd32
'''


def load_render():
    """Import render.py from a temporary copy (never from the repo checkout)."""
    tmp = Path(tempfile.mkdtemp(prefix='tgp-render-'))
    copy = tmp / 'render_copy.py'
    shutil.copy(REPO_RENDER, copy)
    spec = importlib.util.spec_from_file_location('render_copy', copy)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shutil.rmtree(tmp, ignore_errors=True)
    return module


# ---------- sample data: the example repo's nine issues, plus one from another repo ----------

TITLES = {2: 'Write design doc', 3: 'Set up CI pipeline', 4: 'Build input parser',
          5: 'Build output exporter', 6: 'Add end-to-end tests', 7: 'Write user guide',
          8: 'Add plugin support', 9: 'Reserve package name on the registry',
          10: 'Release version 1.0'}
CLOSED = {2, 4}
IN_PROGRESS = {3}
TASKS = (2, 3, 4, 5, 6, 7, 8, 10)          # 9 has no task label: it is the external one
BLOCKED_BY = {4: [2], 5: [2], 8: [2], 6: [3, 4, 5], 7: [4, 5], 10: [6, 7, 9, 'owner/repo#12']}
# An open blocker from another repo of another owner (not in the example repo), so show_repo,
# repo_max and repo_color change a box here, and the box shows the full `owner/repo` name.
# Keyed by its reference in BLOCKED_BY. The repo is a placeholder, so its box links to this
# repo's README, a page that exists.
OTHER_REPO = 'owner/repo'
OTHER_URL = f'https://github.com/{REPO}#readme'
OTHER = {'owner/repo#12': {'number': 12, 'title': 'Publish the color tokens',
                          'url': OTHER_URL,
                          'state': 'OPEN', 'stateReason': None, 'repo': OTHER_REPO}}
SAMPLE_LABEL = 'in-progress'               # replaced by labels.in_progress (see issues_for)


def record(number):
    if number in OTHER:
        return dict(OTHER[number])
    closed = number in CLOSED
    return {'number': number, 'title': TITLES[number],
            'url': f'https://github.com/{REPO}/issues/{number}',
            'state': 'CLOSED' if closed else 'OPEN',
            'stateReason': 'COMPLETED' if closed else None, 'repo': REPO}


def sample_issues():
    return [{**record(n), 'labels': ['task'] + ([SAMPLE_LABEL] if n in IN_PROGRESS else []),
             'blockedBy': [record(b) for b in BLOCKED_BY.get(n, [])]} for n in TASKS]


def issues_for(config, issues):
    """The sample with its in-progress label renamed to labels.in_progress, so renaming the
    label keeps the picture (the JS port does the same)."""
    label = config['labels']['in_progress']
    return [{**i, 'labels': [label if x == SAMPLE_LABEL else x for x in i['labels']]}
            for i in issues]


def mermaid_block(r, raw):
    """What render.py writes between ```mermaid and ``` for `raw`, or 'ERROR: <message>'."""
    try:
        config = r.validate_config(raw)
        body = r.render(issues_for(config, sample_issues()), config)
    except r.Fail as error:
        return 'ERROR: ' + str(error)
    if '```mermaid\n' not in body:   # every task done with show_done false: no diagram
        return 'ERROR: ' + body.split('\n')[1]
    start = body.index('```mermaid\n') + len('```mermaid\n')
    return body[start:body.index('```', start)]


# ---------- the settings file text, in the repo's old config.json layout ----------

def config_lines(r):
    """Key groups of one `styles.<status>` object, one group per line: the color keys, then
    the rest (the layout of the repo's config.json)."""
    keys = [(k.split('.')[-1], allowed) for k, _, allowed, _ in r.OPTIONS if k.startswith('styles.')]
    colours = [k for k, a in keys if isinstance(a, tuple) and a[1].startswith(r.COLOUR[1])]
    return [colours, [k for k, _ in keys if k not in colours]]


def config_text(config, lines):
    """`config` as settings file text: plain values one per line, a group of plain values on one
    line, a group of groups with one line per key group in `lines`. The JS configText matches."""
    d = json.dumps

    def inline(obj, keys):
        return ', '.join(f'{d(k)}: {d(obj[k])}' for k in keys)

    out = ['{']
    items = list(config.items())
    for i, (key, value) in enumerate(items):
        comma = ',' if i < len(items) - 1 else ''
        if not isinstance(value, dict):
            out.append(f'  {d(key)}: {d(value)}{comma}')
        elif not any(isinstance(v, dict) for v in value.values()):
            out.append(f'  {d(key)}: {{ {inline(value, value)} }}{comma}')
        else:
            out.append(f'  {d(key)}: {{')
            subs = list(value.items())
            for j, (name, group) in enumerate(subs):
                out.append(f'    {d(name)}: {{')
                out += [f'      {inline(group, keys)}' + (',' if n < len(lines) - 1 else '')
                        for n, keys in enumerate(lines)]
                out.append('    }' + (',' if j < len(subs) - 1 else ''))
            out.append('  }' + comma)
    out.append('}')
    return '\n'.join(out) + '\n'


# ---------- spec derived from OPTIONS ----------

def classify(r, key, allowed):
    """The `allowed` cell of an OPTIONS row as JSON."""
    def text_of(choices):
        return ', '.join(c if isinstance(c, str) else json.dumps(c) for c in choices)

    if isinstance(allowed, dict):
        return {'type': 'map', 'pairs': [[k, v] for k, v in allowed.items()],
                'text': text_of(allowed)}
    if isinstance(allowed, tuple) and callable(allowed[0]):
        check, desc = allowed
        nullable = desc.endswith(', or null')
        base = desc[:-len(', or null')] if nullable else desc
        assert check(None) == nullable, key
        out = {'type': 'check', 'nullable': nullable, 'text': desc}
        if base == r.COLOUR[1]:
            out['base'] = 'colour'
        elif base == r.TEXT[1]:
            out['base'] = 'text'
        elif base == r.FONT[1]:
            out['base'] = 'font'
        elif m := re.fullmatch(r'a list of names from (.+), with no repeats', base):
            values = m[1].split(', ')
            out.update(base='names', values=values)
            # Probe the real check so the parsed names cannot drift from the code.
            assert check(values) and check([]) and not check(values + values[:1]), key
            assert not check(values[0]) and not check(['x']), key
        else:
            m = re.fullmatch(r'an integer from (\d+) to (\d+)|an integer of (\d+) or more', base)
            assert m, f'unknown check for {key}: {desc}'
            low = int(m[1] or m[3])
            high = int(m[2]) if m[2] else None
            out.update(base='int', low=low, high=high)
            # Probe the real check so the parsed bounds cannot drift from the code.
            assert check(low) and not check(low - 1) and not check(True), key
            assert (check(high) and not check(high + 1)) if high else check(10 ** 9), key
        return out
    assert isinstance(allowed, tuple), key
    return {'type': 'choice', 'values': list(allowed), 'text': text_of(allowed)}


# Setting groups left out of the settings panel. The page previews the diagram only, and the
# `page` group (the tables, note and credit under the graph) changes nothing in it. The group
# stays in the spec, so the copied and downloaded settings file is still the full file, `page`
# included at its defaults. Any other group, such as a new diagram setting, gets a panel row.
NOT_IN_PANEL = ('page.',)
# A short note under a setting's control, for settings that touch only some sample boxes.
REPO_HINT = 'Only changes boxes for issues from other repos: here owner/repo#12.'
HINTS = {'show_repo': REPO_HINT, 'repo_max': REPO_HINT, 'repo_color': REPO_HINT,
         'discussion.history': 'Changes nothing in the chart: it adds comments to the discussion.',
         'discussion.history_max': 'Changes nothing in the chart: with discussion.history on, it '
                                   'deletes older log comments.',
         'discussion.history_notice': 'Changes nothing in the chart: with discussion.history on, '
                                      'it leaves a note atop the log comments.'}
# What null means, beside the box that sets it, for a nullable setting that is not a theme value.
NULL_WORDS = {'discussion.history_max': 'keep all'}


def section_of(key):
    if key in ('theme', 'look', 'layout', 'direction', 'curve', 'show_done'):
        return 'General'
    if key.startswith('styles.'):
        return 'styles.' + key.split('.')[1]
    if key.startswith('arrows.'):
        return 'Arrows'
    return 'Text and labels'


def colour_table(r):
    """{name: '#rrggbb'} for every CSS color name render.py accepts as a color."""
    words = COLOR_NAMES.split()
    table = dict(zip(words[::2], words[1::2]))
    assert len(table) == 148 and all(re.fullmatch('#[0-9a-f]{6}', h) for h in table.values())
    return {name: hexa for name, hexa in table.items() if r.COLOUR[0](name)}


def build_spec(r):
    options = []
    for key, default, allowed, emit in r.OPTIONS:
        per_status = isinstance(default, dict)
        options.append({'key': key, 'emit': emit,
                        'default': {'perStatus': default} if per_status else {'value': default},
                        'allowed': classify(r, key, allowed)})
    settings = [key for key, *_ in r.settings()]
    pyspace = ''.join(chr(c) for c in range(0x110000) if re.match(r'\s', chr(c)))
    colours = colour_table(r)
    sections = {}
    panel = [key for key in settings if not key.startswith(NOT_IN_PANEL)]
    for key in panel:
        sections.setdefault(section_of(key), []).append(key)
    spec = {
        'statuses': list(r.STATUSES), 'shapes': r.SHAPES, 'arrows': r.ARROWS,
        'linkCss': r.LINK_CSS, 'repoCss': r.REPO_CSS, 'ellipsis': r.ELLIPSIS, 'reserved': list(r.RESERVED_COLOURS),
        'colorRe': r.COLOR_RE.pattern, 'fontRe': r.FONT_RE.pattern, 'pyspace': pyspace,
        'maxEdges': r.MAX_EDGES, 'maxDiagram': r.MAX_DIAGRAM, 'tooBig': r.TOO_BIG,
        'boxSteps': r.BOX_STEPS,
        'hiddenReasons': list(r.HIDDEN_REASONS),
        'options': options, 'settings': settings, 'sections': sections,
        'colorNames': list(colours), 'colorHex': colours, 'unavailable': UNAVAILABLE,
        'sampleLabel': SAMPLE_LABEL, 'defaults': r.DEFAULTS, 'configLines': config_lines(r),
        'hints': HINTS, 'nullWords': NULL_WORDS,
    }
    # The derived defaults must be render.py's own DEFAULTS, key for key.
    assert spec['defaults'] == r.DEFAULTS
    assert sum(len(v) for v in sections.values()) == len(panel) < len(settings)
    assert set(HINTS) <= set(panel), HINTS
    assert all(o['allowed'].get('nullable') for o in options if o['key'] in NULL_WORDS), NULL_WORDS
    lines = spec['configLines']
    assert sorted(sum(lines, [])) == sorted(r.DEFAULTS['styles'][r.STATUSES[0]]), lines
    return spec


# ---------- the JavaScript port of render.py's diagram code ----------

GENERATOR_JS = r"""
function tgpMakeGenerator(SPEC) {
  'use strict';
  class Fail extends Error {}
  const STATUSES = SPEC.statuses;
  const OPTIONS = SPEC.options;
  const cls = (s) => s.replace(/[\\\]\-^]/g, (c) => '\\' + c);
  const SPACE = cls(SPEC.pyspace);
  const COLOR_RE = new RegExp('^(?:' + SPEC.colorRe + ')$');
  const FONT_RE = new RegExp('^(?:' + SPEC.fontRe + ')$');
  const TRAIL_RE = new RegExp('[' + SPACE + '\\x00-\\x1f\\x7f]+$');
  const STRIP_RE = new RegExp('^[' + SPACE + ']+|[' + SPACE + ']+$', 'g');

  // Python ordering of str (code points), tuples and json.dumps.
  function cmpStr(a, b) {
    const x = Array.from(a), y = Array.from(b);
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      const d = x[i].codePointAt(0) - y[i].codePointAt(0);
      if (d) return d;
    }
    return x.length - y.length;
  }
  function cmp(a, b) {
    if (Array.isArray(a)) {
      for (let i = 0; i < Math.min(a.length, b.length); i++) {
        const d = cmp(a[i], b[i]);
        if (d) return d;
      }
      return a.length - b.length;
    }
    if (typeof a === 'string') return cmpStr(a, b);
    return Number(a) - Number(b);
  }
  function pyFloat(x) {
    const [mant, e] = x.toExponential().split('e');
    const exp = Number(e);
    if (exp < -4 || exp >= 16) return mant + 'e' + (exp < 0 ? '-' : '+') + String(Math.abs(exp)).padStart(2, '0');
    return String(x);
  }
  function dumps(v) {
    if (v === null || v === undefined) return 'null';
    if (v === true) return 'true';
    if (v === false) return 'false';
    if (typeof v === 'number') {
      if (!isFinite(v)) return v > 0 ? 'Infinity' : v < 0 ? '-Infinity' : 'NaN';
      return Number.isInteger(v) ? String(v) : pyFloat(v);
    }
    if (typeof v === 'string') {
      return JSON.stringify(v).replace(/[\u007f-\uffff]/g,
        (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
    }
    if (Array.isArray(v)) return '[' + v.map(dumps).join(', ') + ']';
    return '{' + Object.keys(v).map((k) => dumps(k) + ': ' + dumps(v[k])).join(', ') + '}';
  }
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const isDict = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
  const pyLen = (s) => Array.from(s).length;

  function bad(key, value, allowed) {
    throw new Fail('config input: bad value ' + dumps(value) + ' for "' + key + '"; allowed: ' + allowed);
  }

  // ---- checks: one per kind of `allowed` cell ----
  const isInt = (v) => typeof v === 'number' && Number.isInteger(v);
  function checkOf(allowed) {
    let base;
    if (allowed.base === 'colour') {
      base = (v) => typeof v === 'string' && COLOR_RE.test(v) && !SPEC.reserved.includes(v);
    } else if (allowed.base === 'text') {
      base = (v) => typeof v === 'string' && v.replace(STRIP_RE, '') !== '';
    } else if (allowed.base === 'font') {
      base = (v) => typeof v === 'string' && FONT_RE.test(v);
    } else if (allowed.base === 'names') {
      base = (v) => Array.isArray(v) && v.every((n) => allowed.values.includes(n)) && new Set(v).size === v.length;
    } else {
      const { low, high } = allowed;
      base = (v) => isInt(v) && low <= v && v <= (high || v);
    }
    return allowed.nullable ? (v) => v === null || base(v) : base;
  }
  const sameChoice = (v, c) => typeof v === typeof c && v === c;
  const choicesOf = (a) => (a.type === 'map' ? a.pairs.map((p) => p[0]) : a.values);
  const ROWS = OPTIONS.map((o) => ({ ...o, check: o.allowed.type === 'check' ? checkOf(o.allowed) : null }));

  function settings() {
    const out = [];
    ROWS.forEach((row, index) => {
      for (const st of row.key.includes('*') ? STATUSES : ['']) {
        const d = row.default;
        const value = 'perStatus' in d ? d.perStatus[st] : d.value;
        out.push({ key: row.key.split('*').join(st), def: value, row: index });
      }
    });
    return out;
  }
  const SETTINGS = settings();
  const ROW_OF = Object.fromEntries(SETTINGS.map((s) => [s.key, ROWS[s.row]]));

  function lookup(config, key) {
    for (const part of key.split('.')) config = config[part];
    return config;
  }
  function nest(pairs) {
    const out = {};
    for (const [key, value] of pairs) {
      const groups = key.split('.');
      const name = groups.pop();
      let node = out;
      for (const g of groups) {
        if (!has(node, g)) node[g] = {};
        node = node[g];
      }
      node[name] = value;
    }
    return out;
  }
  const DEFAULTS = nest(SETTINGS.map((s) => [s.key, s.def]));

  function merge(defaults, raw, prefix) {
    if (!isDict(raw)) bad(prefix.replace(/\.+$/, '') || '(top level)', raw, 'a JSON object');
    const unknown = Object.keys(raw).filter((k) => !has(defaults, k)).sort(cmpStr);
    if (unknown.length) {
      throw new Fail('config input: unknown key "' + prefix + unknown[0] + '"; allowed keys: ' +
                     Object.keys(defaults).join(', '));
    }
    const out = {};
    for (const [key, d] of Object.entries(defaults)) {
      out[key] = isDict(d) ? merge(d, has(raw, key) ? raw[key] : {}, prefix + key + '.')
                           : (has(raw, key) ? raw[key] : d);
    }
    return out;
  }

  // The error for one setting's value, or null when render.py accepts it.
  function checkSetting(key, value) {
    const row = ROW_OF[key];
    const a = row.allowed;
    if (a.type === 'check') return row.check(value) ? null : failText(key, value, a.text);
    return choicesOf(a).some((c) => sameChoice(value, c)) ? null : failText(key, value, a.text);
  }
  function failText(key, value, text) {
    try { bad(key, value, text); } catch (e) { return e.message; }
  }

  function validateConfig(raw) {
    const config = merge(DEFAULTS, raw, '');
    for (const s of SETTINGS) {
      const value = lookup(config, s.key);
      const msg = checkSetting(s.key, value);
      if (msg) throw new Fail(msg);
    }
    const arrows = config.arrows;
    if (arrows.width !== null && (arrows.style === 'thick' || arrows.from_external === 'thick')) {
      // render.py's wording for settings from one source, the config input.
      throw new Fail('config input: "arrows.width" is ' + dumps(arrows.width) + ', but a thick ' +
                     'arrow is chosen (arrows.style or arrows.from_external); a set width makes ' +
                     'thick arrows that width too, so set "arrows.width" to null or choose ' +
                     'another arrow style');
    }
    return config;
  }

  // ---- render ----
  const plain = (t) => t.replace(/[\x00-\x1f\x7f]+/g, ' ').split('@').join('@\u200b');
  function shorten(title, size) {
    const cps = Array.from(title);
    if (cps.length <= size) return title;
    return cps.slice(0, Math.max(size - 1, 0)).join('').replace(TRAIL_RE, '') + SPEC.ellipsis;
  }
  function mermaidText(text) {
    let t = plain(text).split('#').join('#35;');
    for (const [a, b] of [['&', '#38;'], ['"', '#quot;'], ['<', '#lt;'], ['>', '#gt;'], ['`', '#96;'],
                          ['\\', '#92;'], ['%', '#37;'], ['$', '#36;'], [':', '#58;']]) {
      t = t.split(a).join(b);
    }
    return t;
  }
  function markdownLabelText(text) {
    const t = plain(text).replace(/[!-\/:-@\[-`{-~]/g, (c) => '#' + c.charCodeAt(0) + ';');
    return t.replace(/^ +| +$/g, (m) => '#32;'.repeat(m.length));
  }
  const isHidden = (item) => item.state === 'CLOSED' && SPEC.hiddenReasons.includes(item.stateReason);
  function statusOf(issue, label) {
    if (issue.state === 'CLOSED') return isHidden(issue) ? 'hidden' : 'done';
    if (issue.labels.map((l) => l.toLowerCase()).includes(label.toLowerCase())) return 'in_progress';
    if (issue.blockedBy.some((b) => b.state === 'OPEN')) return 'blocked';
    return 'ready';
  }
  function nodeKey(item, repo) {
    const other = item.repo.toLowerCase() !== repo.toLowerCase();
    return [other, other ? item.repo.toLowerCase() : '', item.number];
  }
  function nodeId(key, st, others) {
    const [other, otherRepo, num] = key;
    if (other) return 'x' + (others.indexOf(otherRepo) + 1) + '_' + num;
    return (st === 'external' ? 'x' : 'i') + num;
  }
  function format(template, value) {
    return template.replace(/\{\{|\}\}|\{\}/g, (m) => (m === '{{' ? '{' : m === '}}' ? '}' : String(value)));
  }
  function emitted(config, place, st = '') {
    const out = [];
    for (const row of ROWS) {
      const emit = row.emit || '';
      const i = emit.indexOf(' ');
      const where = i < 0 ? emit : emit.slice(0, i);
      const template = i < 0 ? '' : emit.slice(i + 1);
      if (where !== place) continue;
      let value = lookup(config, row.key.split('*').join(st));
      if (row.allowed.type === 'map') value = row.allowed.pairs.find((p) => sameChoice(value, p[0]))[1];
      if (value !== null && value !== '') out.push(format(template.split('*').join(st), value));
    }
    return out;
  }
  function* yamlLines(tree, indent) {
    for (const [name, value] of Object.entries(tree)) {
      if (isDict(value)) {
        yield indent + name + ':';
        yield* yamlLines(value, indent + '  ');
      } else {
        yield indent + name + ': ' + value;
      }
    }
  }
  function frontMatter(config, repoNames = false, closedExternal = false) {
    const tree = nest(emitted(config, 'front').map((t) => {
      const i = t.indexOf(': ');
      return [t.slice(0, i), t.slice(i + 2)];
    }));
    const rules = STATUSES.flatMap((st) => emitted(config, 'theme', st));
    // A closed external blocker's word (class `closed`) in done's colour, the title's when null.
    if (closedExternal) {
      rules.push('.closed .nodeLabel strong {color: ' + (config.styles.done.status_color || 'inherit') +
                 ' !important}');
    }
    // repo_color, when set, colours the REPO_CSS hook (`!important` to beat linkCss).
    const repoCss = config.repo_color ? SPEC.repoCss.slice(0, -1) + '; color: ' + config.repo_color +
      ' !important}' : SPEC.repoCss;
    const css = [SPEC.linkCss].concat(repoNames ? [repoCss] : [], config.show_status ? rules : []).join(' ');
    return ['---', 'config:', ...yamlLines(tree, '  '), '  themeCSS: "' + css + '"', '---', ''].join('\n');
  }
  function diagramText(nodes, edges, repo, config) {
    const keys = [...nodes.keys()].sort((a, b) => cmp(JSON.parse(a), JSON.parse(b)));
    const others = [...new Set(keys.map((k) => JSON.parse(k)).filter((k) => k[0]).map((k) => k[1]))].sort(cmpStr);
    const ids = new Map(keys.map((k) => [k, nodeId(JSON.parse(k), nodes.get(k)[1], others)]));
    const styles = config.styles, arrows = config.arrows;
    const lines = ['flowchart ' + config.direction];
    // A closed external blocker keeps the external box, with the word `done`.
    const closed = keys.filter((k) => nodes.get(k)[1] === 'external' && nodes.get(k)[0].state === 'CLOSED')
      .map((k) => ids.get(k));
    for (const key of keys) {
      const [item, st] = nodes.get(key);
      const word = item.state === 'CLOSED' ? 'done' : st;
      // Another repo's name with show_repo (no owner when it is this repo's owner), cut to
      // repo_max, on its own first line; `#n` with show_numbers joins it there when
      // number_on_own_line, else goes before the title.
      let name = '';
      if (nodeKey(item, repo)[0] && config.show_repo) {
        const cut = item.repo.indexOf('/');
        const owner = cut < 0 ? item.repo : item.repo.slice(0, cut);
        const same = owner.toLowerCase() === repo.split('/')[0].toLowerCase();
        name = shorten(same ? (cut < 0 ? '' : item.repo.slice(cut + 1)) : item.repo, config.repo_max);
      }
      // A Markdown label with show_status, or for the REPO_CSS hook on a box with a name.
      const markdown = config.show_status || Boolean(name);
      const escape = markdown ? markdownLabelText : mermaidText;
      let label = escape(shorten(item.title, config.title_max));
      name = escape(name);
      let num = config.show_numbers ? '#' + item.number : '';
      num = markdown ? escape(num) : num;
      const ownLine = config.number_on_own_line;
      if (name && ownLine) [name, num] = [name + num, ''];
      if (num) label = num + (ownLine ? '\n' : ' ') + label;
      if (name) label = '*' + name + '*\n' + label;  // the REPO_CSS hook
      if (config.show_status) {
        // A Markdown string (in backticks) with the status word in bold on the last line.
        label = '`' + (label || '#32;') + '\n**' + word.split('_').join('-') + '**`';
      } else if (markdown) {
        label = '`' + label + '`';
      }
      label = label || ' ';
      const shape = SPEC.shapes[styles[st].shape];
      const half = Math.floor(shape.length / 2);
      lines.push('  ' + ids.get(key) + shape.slice(0, half) + '"' + label + '"' + shape.slice(half));
    }
    const sortedEdges = [...edges].map((e) => JSON.parse(e)).sort(cmp);
    for (const [blocked, blocker] of sortedEdges) {
      const bk = JSON.stringify(blocker), dk = JSON.stringify(blocked);
      const arrow = SPEC.arrows[arrows[nodes.get(bk)[1] === 'external' ? 'from_external' : 'style']];
      lines.push('  ' + ids.get(bk) + ' ' + arrow + ' ' + ids.get(dk));
    }
    const link = emitted(config, 'link');
    if (edges.size && link.length) lines.push('  linkStyle default ' + link.join(','));
    for (const key of keys) lines.push('  click ' + ids.get(key) + ' "' + nodes.get(key)[0].url + '"');
    for (const name of STATUSES) {
      const css = emitted(config, 'css', name);
      if (css.length) lines.push('  classDef ' + name + ' ' + css.join(','));
    }
    for (const name of STATUSES) {
      const members = keys.filter((k) => nodes.get(k)[1] === name).map((k) => ids.get(k));
      if (members.length) lines.push('  class ' + members.join(',') + ' ' + name);
    }
    if (closed.length && config.show_status) lines.push('  class ' + closed.join(',') + ' closed');
    return lines.join('\n') + '\n';
  }
  // front_matter + diagram_text, as render() puts them between ```mermaid and ```.
  function mermaidBlock(issues, config) {
    const status = new Map(issues.map((i) => [i.number, statusOf(i, config.labels.in_progress)]));
    const tasks = issues.filter((i) => status.get(i.number) !== 'hidden');
    if (!tasks.length) throw new Fail('no task issues');
    const repo = issues[0].repo;
    // The tasks in the diagram: without show_done, done ones are dropped like hidden ones.
    const drawn = tasks.filter((i) => config.show_done || status.get(i.number) !== 'done');
    const drawnNumbers = new Set(drawn.map((i) => i.number));
    const nodes = new Map(), edges = new Set();
    for (const task of drawn) {
      const tk = JSON.stringify(nodeKey(task, repo));
      nodes.set(tk, [task, status.get(task.number)]);
      for (const blocker of task.blockedBy) {
        const key = nodeKey(blocker, repo);
        const internal = !key[0] && status.has(blocker.number);
        // Without show_done, a closed external blocker is left out like a done task.
        if ((internal && !drawnNumbers.has(blocker.number)) || isHidden(blocker) ||
            (blocker.state === 'CLOSED' && !config.show_done)) continue;
        if (!internal) nodes.set(JSON.stringify(key), [blocker, 'external']);
        edges.add(JSON.stringify([JSON.parse(tk), key]));
      }
    }
    // The settings that can still shrink the output, for the size guards' hints (as render.py):
    // show_done while a closed box (a done task or a closed external blocker) is drawn.
    const closedBox = [...nodes.values()].some(([item]) => item.state === 'CLOSED');
    const done = config.show_done && closedBox ? ['set show_done to false'] : [];
    const titles = config.title_max > 1 && [...nodes.values()].some(([item]) => pyLen(item.title) > 1)
      ? ['lower title_max'] : [];
    // Each setting that shortens the text in every box, when its change shortens this diagram.
    const boxes = () => SPEC.boxSteps.filter(([, change]) => nodes.size && pyLen(diagramText(
      nodes, edges, repo, { ...config, ...change })) < pyLen(diagramText(nodes, edges, repo, config)))
      .map(([step]) => step);
    if (edges.size > SPEC.maxEdges) {
      const doneEdge = [...edges].some((e) => JSON.parse(e).some((k) => nodes.get(JSON.stringify(k))[0].state === 'CLOSED'));
      throw new Fail('graph has ' + edges.size + ' edges, over the limit of ' + SPEC.maxEdges + '. ' +
                     (doneEdge ? 'Setting show_done to false leaves out closed issues and their arrows.' : SPEC.tooBig));
    }
    // render.py writes a line instead of the diagram; the page has no diagram to show.
    if (!nodes.size) throw new Fail('Every task is done.');
    const diagram = diagramText(nodes, edges, repo, config);
    if (pyLen(diagram) > SPEC.maxDiagram) {
      throw new Fail('diagram has ' + pyLen(diagram) + ' characters, over the limit of ' + SPEC.maxDiagram +
                     '. ' + hint(done.concat(titles, boxes())));
    }
    const repoNames = config.show_repo && [...nodes.keys()].some((k) => JSON.parse(k)[0]);
    const closedExternal = [...nodes.values()].some(([item, st]) => st === 'external' && item.state === 'CLOSED');
    return frontMatter(config, repoNames, closedExternal) + diagram;
  }
  // render.py's hint: 'To shorten it, a, b or c.' from the steps that can still help, else TOO_BIG.
  function hint(steps) {
    if (!steps.length) return SPEC.tooBig;
    return 'To shorten it, ' + [steps.slice(0, -1).join(', '), steps[steps.length - 1]].filter(Boolean).join(' or ') + '.';
  }
  // The sample with its in-progress label renamed to labels.in_progress (as playground/build.py).
  function issuesFor(config, sample) {
    const label = config.labels.in_progress;
    return sample.map((i) => ({ ...i, labels: i.labels.map((x) => (x === SPEC.sampleLabel ? label : x)) }));
  }
  // What the playground shows: the Mermaid block, or 'ERROR: <message>' as render.py prints it.
  function run(raw, sample) {
    try {
      const config = validateConfig(raw);
      return mermaidBlock(issuesFor(config, sample), config);
    } catch (e) {
      if (e instanceof Fail) return 'ERROR: ' + e.message;
      throw e;
    }
  }
  // Only the settings that differ from their defaults, groups kept nested (JSON text decides,
  // so a list equal to its default is no change): what the action's `config` input needs.
  function changedConfig(config) {
    return nest(SETTINGS.filter((s) => dumps(lookup(config, s.key)) !== dumps(s.def))
                        .map((s) => [s.key, lookup(config, s.key)]));
  }
  // `changes` (from changedConfig) as lines to paste under `with:` in the workflow step:
  // `config: |` indented by `pad` spaces, then the JSON two spaces deeper. A group of plain
  // values is one line, a group of groups one line per group. Empty text when nothing changed.
  function workflowText(changes, pad) {
    if (!Object.keys(changes).length) return '';
    const p = ' '.repeat(pad);
    const json = (v, ind) => {
      if (!isDict(v)) return dumps(v);
      const keys = Object.keys(v);
      if (!Object.values(v).some(isDict)) return '{ ' + keys.map((k) => dumps(k) + ': ' + dumps(v[k])).join(', ') + ' }';
      return '{\n' + keys.map((k) => ind + '  ' + dumps(k) + ': ' + json(v[k], ind + '  ')).join(',\n') + '\n' + ind + '}';
    };
    const lines = [p + 'config: |'];
    const top = Object.keys(changes);
    lines.push(p + '  {');
    top.forEach((k, i) => lines.push(p + '    ' + dumps(k) + ': ' + json(changes[k], p + '    ') + (i < top.length - 1 ? ',' : '')));
    lines.push(p + '  }');
    return lines.join('\n') + '\n';
  }
  // The settings file text in the repo's old config.json layout, as playground/build.py's config_text.
  function configText(config) {
    const inline = (o, keys) => keys.map((k) => dumps(k) + ': ' + dumps(o[k])).join(', ');
    const lines = SPEC.configLines;
    const out = ['{'];
    const items = Object.keys(config);
    items.forEach((key, i) => {
      const value = config[key], comma = i < items.length - 1 ? ',' : '';
      if (!isDict(value)) out.push('  ' + dumps(key) + ': ' + dumps(value) + comma);
      else if (!Object.values(value).some(isDict)) out.push('  ' + dumps(key) + ': { ' + inline(value, Object.keys(value)) + ' }' + comma);
      else {
        out.push('  ' + dumps(key) + ': {');
        const subs = Object.keys(value);
        subs.forEach((name, j) => {
          out.push('    ' + dumps(name) + ': {');
          lines.forEach((keys, n) => out.push('      ' + inline(value[name], keys) + (n < lines.length - 1 ? ',' : '')));
          out.push('    }' + (j < subs.length - 1 ? ',' : ''));
        });
        out.push('  }' + comma);
      }
    });
    out.push('}');
    return out.join('\n') + '\n';
  }
  return { Fail, SETTINGS, DEFAULTS, ROW_OF, validateConfig, checkSetting, mermaidBlock, issuesFor, run, dumps, lookup, configText,
           changedConfig, workflowText };
}
"""


# ---------- the page ----------

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>issue-grapher settings playground</title>
<link rel="icon" href="data:,">
<style>
:root{color-scheme:light dark;--page:#ffffff;--foreground:#1f2328;--muted-foreground:#59636e;--accent:#0969da;--border:#d1d9e0;--card:#f6f8fa;--field:#ffffff}
@media (prefers-color-scheme:dark){:root{--page:#0d1117;--foreground:#f0f6fc;--muted-foreground:#9198a1;--accent:#4493f8;--border:#3d444d;--card:#151b23;--field:#0d1117}}
html{background:var(--page)}
body{margin:0;background:var(--page);color:var(--foreground);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;font-size:14px;line-height:1.5}
a{color:var(--accent)}
code{font:12.5px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--card);border:1px solid var(--border);border-radius:4px;padding:0 4px}
.tgp{max-width:1280px;margin:0 auto;padding:20px 16px 40px;font-size:13px;line-height:1.4}
.tgp *{box-sizing:border-box}
.tgp, .tgp *{scrollbar-color:color-mix(in srgb, var(--foreground) 25%, transparent) transparent;scrollbar-width:thin}
.tgp-head h1{font-size:22px;margin:0 0 6px;font-weight:600}
.tgp-intro{font-size:14px;margin:0 0 4px;max-width:70em}
.tgp-note{color:var(--muted-foreground);font-size:12.5px;margin:6px 0 14px}
.tgp-load{border:1px solid var(--foreground);border-radius:6px;padding:6px 10px;margin:0 0 12px;font-weight:600}
.tgp-grid{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}
.tgp-panel{order:2;border:1px solid var(--border);border-radius:8px;background:var(--card);max-height:75vh;overflow:auto}
.tgp-view{order:1;min-width:0}
@media (min-width:780px){
  .tgp-grid{grid-template-columns:minmax(300px,390px) minmax(0,1fr)}
  .tgp-panel{order:1;position:sticky;top:12px;align-self:start;max-height:calc(100vh - 24px)}
  .tgp-view{order:2;position:sticky;top:12px;align-self:start}
}
.tgp-bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:8px 10px;border-bottom:1px solid var(--border);position:sticky;top:0;background:var(--card);z-index:2}
.tgp-bar .grow{flex:1;font-weight:600}
.tgp button{font:inherit;color:var(--foreground);background:var(--field);border:1px solid var(--border);border-radius:6px;padding:3px 9px;cursor:pointer}
.tgp button:hover:not(:disabled){border-color:var(--accent)}
.tgp button:disabled{opacity:.45;cursor:default}
.tgp button.on{border-color:var(--accent);color:var(--accent)}
.tgp details.sec{border-bottom:1px solid var(--border)}
.tgp details.sec>summary{cursor:pointer;padding:7px 10px;font-weight:600;list-style:none;display:flex;gap:8px;align-items:center}
.tgp details.sec>summary::-webkit-details-marker{display:none}
.tgp details.sec>summary::before{content:'\25B8';color:var(--muted-foreground);font-size:11px}
.tgp details.sec[open]>summary::before{content:'\25BE'}
.tgp .cnt{font-weight:400;font-size:11px;color:var(--accent)}
.tgp .row{padding:5px 10px 7px 12px;border-left:3px solid transparent}
.tgp .row.changed{border-left-color:var(--accent);background:color-mix(in srgb, var(--foreground) 6%, transparent)}
.tgp .lab{display:flex;gap:6px;align-items:center;margin-bottom:3px}
.tgp .lab .k{font:12px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.tgp .lab .v{font:11px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--muted-foreground);margin-left:auto;max-width:48%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tgp .row.changed .lab .v{color:var(--accent)}
.tgp .rst{padding:0 6px;font-size:11px;line-height:16px}
.tgp .ctl{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.tgp select,.tgp input[type=text],.tgp input[type=number]{font:inherit;color:var(--foreground);background:var(--field);border:1px solid var(--border);border-radius:5px;padding:3px 6px;min-width:0}
.tgp select option,.tgp select optgroup{background-color:var(--field);color:var(--foreground)}
.tgp select{flex:1}
.tgp input[type=text]{flex:1}
.tgp select.names{flex:1 1 150px}
.tgp input.hexv{flex:1 1 100px;width:100px;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px}
.tgp input[type=number]{width:80px}
.tgp input[type=color]{width:34px;height:26px;padding:1px 2px;border:1px solid var(--border);border-radius:5px;background:var(--field);cursor:pointer;flex:none}
.tgp input.invalid{border-color:var(--foreground);border-style:dashed}
.tgp label.chk{display:inline-flex;gap:5px;align-items:center;color:var(--muted-foreground);font-size:12px;cursor:pointer}
.tgp .sw{width:18px;height:18px;border-radius:4px;border:1px solid var(--border);flex:none}
.tgp .sw.unknown{background:repeating-linear-gradient(45deg, color-mix(in srgb, var(--foreground) 30%, transparent) 0 3px, transparent 3px 6px)}
.tgp .err{font-size:11.5px;margin-top:3px;font-weight:600}
.tgp .hint{font-size:11.5px;color:var(--muted-foreground);margin-top:2px}
.tgp-stage{border:1px solid var(--border);border-radius:8px;overflow:hidden}
.tgp-stagebar{display:flex;flex-wrap:wrap;gap:6px;align-items:center;padding:6px 8px;border-bottom:1px solid var(--border);background:var(--card)}
.tgp-stagebar .grow{flex:1}
.tgp-stagebar .ms{font:11px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--muted-foreground)}
/* The graph area never scrolls: Fit width draws the diagram at the area's width and lets the
   area grow as tall as it needs; Fit height draws it inside a fixed area height, centered and
   never wider than the area. The top padding keeps the corner toggle off the diagram. */
.tgp-area{position:relative}
.mermaid.tgp-preview{padding:36px 12px 12px;overflow:hidden;min-height:120px}
.tgp-preview svg{display:block}
.tgp-preview.fitw svg{width:100%!important;height:auto!important;max-width:none!important}
.tgp-preview.fith{height:62vh}
.tgp-preview.fith svg{width:100%!important;height:100%!important;max-width:none!important}
.tgp-fitbar{position:absolute;top:6px;right:6px;z-index:1;display:flex}
.tgp .tgp-fitbar button{padding:1px 8px;font-size:11.5px;border-radius:6px 0 0 6px}
.tgp .tgp-fitbar button+button{border-radius:0 6px 6px 0;margin-left:-1px}
.tgp .tgp-fitbar button.on{background:color-mix(in srgb, var(--accent) 18%, var(--field));position:relative}
.mermaid a, .mermaid a .nodeLabel {color: var(--fgColor-accent)!important}
.tgp-msg{padding:6px 2px;font-size:12px;min-height:26px}
.tgp-msg.bad{font-weight:600}
.tgp-msg.bad::before{content:'\26A0  '}
.tgp-msg.ok{color:var(--muted-foreground)}
.tgp-out{margin-top:4px;display:flex;flex-direction:column;gap:6px}
.tgp-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.tgp-actions .said{font-size:12px;color:var(--muted-foreground)}
.tgp-out details{border:1px solid var(--border);border-radius:8px;background:var(--card)}
.tgp-out summary{cursor:pointer;padding:6px 10px;font-weight:600}
.tgp-out pre{margin:0;padding:8px 10px;max-height:260px;overflow:auto;font:11.5px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;border-top:1px solid var(--border);white-space:pre}
.tgp-form{border:1px solid var(--border);border-radius:8px;padding:8px 10px;display:flex;flex-direction:column;gap:6px;min-width:0}
.tgp-form .tgp-ft{font-weight:600;font-size:13px}
.tgp-form .tgp-how{margin:0;font-size:12px;color:var(--muted-foreground)}
.tgp-form pre.tgp-code{border:1px solid var(--border);border-radius:6px;background:var(--card)}
.tgp-form details{background:var(--page)}
.tgp ul.diff{margin:0;padding:8px 10px 8px 26px;border-top:1px solid var(--border);font:11.5px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;max-height:220px;overflow:auto}
.tgp ul.diff .was{color:var(--muted-foreground);text-decoration:line-through}
</style></head>
<body>
<main class="tgp" id="tgp">
  <div class="tgp-head"><h1>issue-grapher settings playground</h1></div>
  <p class="tgp-intro"><a href="https://github.com/__REPO__" target="_blank" rel="noopener noreferrer">issue-grapher</a> draws a repo's task issues as a dependency chart; this page shows what each setting does, on ten sample issues.</p>
  <p class="tgp-intro">When the chart looks right, copy the settings you changed into your workflow's <code>config</code> input, or keep all of them in a JSON file of your repo named by the action's <code>config-file</code> input. Both forms are below the chart.</p>
  <p class="tgp-note">The preview uses Mermaid __MERMAID_VERSION__ and the fonts on this device; GitHub's own renderer can differ slightly.</p>
  <p class="tgp-load" id="tgp-load" hidden>The chart library (Mermaid) could not be loaded from cdn.jsdelivr.net, so there is no preview. The settings, the workflow lines, the settings file and the Mermaid source still work.</p>
  <div class="tgp-grid">
    <section class="tgp-view" id="tgp-view">
      <div class="tgp-stage">
        <div class="tgp-stagebar">
          <button type="button" id="tgp-dark">GitHub dark page</button>
          <button type="button" id="tgp-light">GitHub light page</button>
          <span class="grow"></span><span class="ms" id="tgp-ms"></span>
        </div>
        <div class="tgp-area" id="tgp-area">
          <div class="tgp-fitbar" role="group" aria-label="Diagram size">
            <button type="button" id="tgp-fitw" title="The diagram fills the width; the area grows as tall as it needs">Fit width</button><button type="button" id="tgp-fith" title="The diagram fits a fixed height, centered">Fit height</button>
          </div>
          <div class="mermaid tgp-preview" id="tgp-preview"></div>
        </div>
      </div>
      <div class="tgp-msg" id="tgp-msg" role="status"></div>
      <div class="tgp-out">
        <div class="tgp-form" id="tgp-wfform">
          <div class="tgp-actions">
            <span class="tgp-ft">For your workflow</span>
            <button type="button" id="tgp-copywf">Copy these lines</button>
            <span class="said" id="tgp-saidwf" role="status"></span>
          </div>
          <p class="tgp-how" id="tgp-wfhow">Only the settings you changed. Paste these lines into the <code>with:</code> block of the action's step in your workflow, right below the <code>token:</code> line. If the step already has <code>config:</code> lines, like the README's example, replace them with these. They are indented to fit the example workflow in the README.</p>
          <pre class="tgp-code" id="tgp-wf"></pre>
          <p class="tgp-how" id="tgp-wfnone" hidden>Nothing to add: every setting is at its default, so your workflow needs no <code>config</code> input.</p>
        </div>
        <div class="tgp-form" id="tgp-fileform">
          <div class="tgp-actions">
            <span class="tgp-ft">As a settings file</span>
            <button type="button" id="tgp-copy">Copy the file</button>
            <button type="button" id="tgp-download">Download the file</button>
            <span class="said" id="tgp-said" role="status"></span>
          </div>
          <p class="tgp-how">All settings, changed or not. Save them as a JSON file anywhere in your repo, and name that file in the action's <code>config-file</code> input, for example <code>config-file: .github/graph.json</code>. If the step already has a <code>config-file:</code> line, change its path instead of adding a second one. Settings in <code>config</code>, if you use both, apply on top of the file.</p>
          <details id="tgp-cfgbox"><summary>The settings file</summary><pre id="tgp-cfg"></pre></details>
        </div>
        <details id="tgp-diffbox"><summary>Changed settings (<span id="tgp-ndiff">0</span>)</summary><ul class="diff" id="tgp-diff"></ul></details>
        <details id="tgp-srcbox"><summary>Mermaid source</summary><pre id="tgp-src"></pre></details>
      </div>
    </section>
    <section class="tgp-panel" id="tgp-panel" aria-label="Settings">
      <div class="tgp-bar"><span class="grow">Settings <span class="cnt" id="tgp-nchg"></span></span><button type="button" id="tgp-resetall">Reset all</button></div>
      <div id="tgp-sections"></div>
    </section>
  </div>
</main>
<script type="application/json" id="tgp-spec">__SPEC__</script>
<script type="application/json" id="tgp-sample">__SAMPLE__</script>
<script src="__MERMAID_URL__" onerror="window.__tgpNoMermaid=true;document.getElementById('tgp-load').hidden=false"></script>
<script>
(function () {
'use strict';
__GENERATOR__
const SPEC = JSON.parse(document.getElementById('tgp-spec').textContent);
const SAMPLE = JSON.parse(document.getElementById('tgp-sample').textContent);
const G = tgpMakeGenerator(SPEC);
const M = window.mermaid;
const $ = (id) => document.getElementById(id);
const clone = (o) => JSON.parse(JSON.stringify(o));
const PAGES = { dark: { bg: 'rgb(13,17,23)', accent: 'rgb(68,147,248)' },
                light: { bg: 'rgb(255,255,255)', accent: 'rgb(9,105,218)' } };
const HEX = SPEC.colorHex;
const prefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;

// The one state object; everything on screen is painted from it.
const S = { cfg: clone(G.DEFAULTS), page: prefersDark ? 'dark' : 'light', fit: 'width', remembered: {},
            text: null, error: '', drawn: null, drawError: '', ms: null, said: '', saidAt: 'tgp-said' };
// Where the workflow lines go: `with:` sits 8 spaces deep in the README's example workflow, so
// `config: |` is 10 spaces deep and its JSON 12.
const WORKFLOW_PAD = 10;

function getv(key) { return G.lookup(S.cfg, key); }
function setv(key, value) {
  const parts = key.split('.');
  const last = parts.pop();
  let node = S.cfg;
  for (const p of parts) node = node[p];
  node[last] = value;
}
const DEF = Object.fromEntries(G.SETTINGS.map((s) => [s.key, s.def]));
// By JSON text, so a list value (page.tables) equal to its default is not a change.
const changed = (key) => G.dumps(getv(key)) !== G.dumps(DEF[key]);
function diffs() { return G.SETTINGS.filter((s) => changed(s.key)).map((s) => s.key); }
function configText() { return G.configText(S.cfg); }
function workflowText() { return G.workflowText(G.changedConfig(S.cfg), WORKFLOW_PAD); }
function seed(a) {
  if (a.base === 'colour') return 'steelblue';
  if (a.base === 'font') return 'Arial';
  if (a.base === 'int') return a.high && a.high >= 16 ? 16 : Math.min(a.high || 2, Math.max(a.low, 2));
  return 'text';
}
// A color value as the picker's #rrggbb, or null when it has none (null, or not a color).
function hexOf(v) {
  if (typeof v !== 'string') return null;
  if (Object.prototype.hasOwnProperty.call(HEX, v.toLowerCase())) return HEX[v.toLowerCase()];
  const m = /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.exec(v);
  if (!m) return null;
  let h = m[1].toLowerCase();
  if (h.length <= 4) h = h.slice(0, 3).split('').map((x) => x + x).join('');
  return '#' + h.slice(0, 6);
}
function sectionTitle(name) {
  return name.startsWith('styles.') ? 'Status: ' + name.slice(7).replace('_', '-') + '  (styles.' + name.slice(7) + ')' : name;
}

// ---------- controls (built once, painted from S by paint()) ----------
const CONTROLS = [];
const SECTIONS = [];
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function buildPanel() {
  const host = $('tgp-sections');
  let first = true;
  for (const [name, keys] of Object.entries(SPEC.sections)) {
    const det = el('details', 'sec');
    if (first) det.open = true;
    first = false;
    const sum = el('summary');
    sum.appendChild(el('span', '', sectionTitle(name)));
    const cnt = el('span', 'cnt');
    sum.appendChild(cnt);
    det.appendChild(sum);
    SECTIONS.push({ keys, cnt });
    for (const key of keys) det.appendChild(buildRow(key));
    host.appendChild(det);
  }
}
// The 'theme decides' box of a nullable setting. The other controls stay enabled: using any of
// them sets a value, which unticks it.
function themeBox(c, ctl) {
  const l = el('label', 'chk');
  c.theme = el('input'); c.theme.type = 'checkbox';
  l.appendChild(c.theme); l.appendChild(document.createTextNode(' ' + nullWord(c.key)));
  c.theme.addEventListener('change', () => {
    if (c.theme.checked) { S.remembered[c.key] = getv(c.key); setv(c.key, null); }
    else { const r = S.remembered[c.key]; setv(c.key, r !== undefined && r !== null ? r : seed(c.a)); }
    render();
  });
  ctl.appendChild(l);
}
function nullWord(key) { return SPEC.nullWords[key] || 'theme decides'; }
function buildRow(key) {
  const row = G.ROW_OF[key];
  const a = row.allowed;
  const c = { key, a, row: el('div', 'row') };
  c.row.dataset.key = key;
  const lab = el('div', 'lab');
  const short = key.startsWith('styles.') ? key.split('.').slice(2).join('.') : key;
  lab.appendChild(el('span', 'k', short));
  c.val = el('span', 'v');
  lab.appendChild(c.val);
  c.reset = el('button', 'rst', '\u21BA');
  c.reset.type = 'button';
  c.reset.title = 'Reset ' + key + ' to ' + G.dumps(DEF[key]);
  c.reset.setAttribute('aria-label', c.reset.title);
  c.reset.addEventListener('click', () => { setv(key, DEF[key]); delete S.remembered[key]; render(); });
  lab.appendChild(c.reset);
  c.row.appendChild(lab);
  const ctl = el('div', 'ctl');
  const choices = a.type === 'map' ? a.pairs.map((p) => p[0]) : a.type === 'choice' ? a.values : null;
  if (choices && choices.every((v) => typeof v === 'boolean')) {
    c.kind = 'bool';
    const l = el('label', 'chk');
    c.input = el('input'); c.input.type = 'checkbox';
    c.input.setAttribute('aria-label', key);
    l.appendChild(c.input); l.appendChild(document.createTextNode(' true'));
    c.input.addEventListener('change', () => { setv(key, c.input.checked); render(); });
    ctl.appendChild(l);
  } else if (choices) {
    c.kind = 'select';
    c.input = el('select');
    c.input.setAttribute('aria-label', key);
    const gone = SPEC.unavailable[key] || [];
    for (const v of choices) {
      if (gone.includes(v)) continue;
      const o = el('option', '', v); o.value = v; c.input.appendChild(o);
    }
    c.input.addEventListener('change', () => { setv(key, c.input.value); render(); });
    ctl.appendChild(c.input);
    if (gone.length) c.row.appendChild(el('div', 'hint', 'Left out: ' + gone.join(', ') + ' (not drawable by this Mermaid).'));
  } else if (a.base === 'colour') {
    // A color: a swatch, a dropdown of CSS color names, a color picker for any RGB value, and
    // the value as text (editable, for hex codes such as #1f2937).
    c.kind = 'colour';
    c.sw = el('span', 'sw');
    ctl.appendChild(c.sw);
    c.names = el('select', 'names');
    c.names.setAttribute('aria-label', key + ': color name');
    c.blank = el('option', '', ''); c.blank.value = ''; c.names.appendChild(c.blank);
    for (const n of SPEC.colorNames) { const o = el('option', '', n); o.value = n; c.names.appendChild(o); }
    c.names.addEventListener('change', () => { if (c.names.value) { setv(key, c.names.value); render(); } });
    ctl.appendChild(c.names);
    c.pick = el('input'); c.pick.type = 'color'; c.pick.value = '#808080';
    c.pick.setAttribute('aria-label', key + ': any color');
    c.pick.title = 'Pick any color (saved as a hex code)';
    c.pick.addEventListener('input', () => { setv(key, c.pick.value.toLowerCase()); render(); });
    ctl.appendChild(c.pick);
    c.input = el('input', 'hexv'); c.input.type = 'text'; c.input.spellcheck = false;
    c.input.setAttribute('aria-label', key + ': value');
    c.input.addEventListener('input', () => { setv(key, c.input.value); render(); });
    c.input.addEventListener('blur', () => render());
    ctl.appendChild(c.input);
    if (a.nullable) themeBox(c, ctl);
  } else {
    c.kind = a.base;
    c.input = el('input');
    c.input.type = a.base === 'int' ? 'number' : 'text';
    c.input.spellcheck = false;
    c.input.setAttribute('aria-label', key);
    if (a.base === 'int') { c.input.min = a.low; if (a.high) c.input.max = a.high; c.input.step = 1; }
    c.input.addEventListener('input', () => {
      let v = c.input.value;
      if (a.base === 'int') v = v.trim() === '' || !isFinite(Number(v)) ? v : Number(v);
      setv(key, v);
      render();
    });
    c.input.addEventListener('blur', () => render());
    ctl.appendChild(c.input);
    if (a.nullable) themeBox(c, ctl);
  }
  c.row.appendChild(ctl);
  if (SPEC.hints[key]) c.row.appendChild(el('div', 'hint', SPEC.hints[key]));
  c.err = el('div', 'err');
  c.row.appendChild(c.err);
  CONTROLS.push(c);
  return c.row;
}
function paintControl(c) {
  const v = getv(c.key);
  c.val.textContent = G.dumps(v);
  c.val.title = G.dumps(v);
  const isChanged = changed(c.key);
  c.row.classList.toggle('changed', isChanged);
  c.reset.style.visibility = isChanged ? 'visible' : 'hidden';
  const msg = G.checkSetting(c.key, v);
  c.err.textContent = msg || '';
  c.err.style.display = msg ? '' : 'none';
  if (c.kind === 'bool') { c.input.checked = v === true; return; }
  if (c.kind === 'select') { c.input.value = v; return; }
  const isNull = v === null;
  if (c.theme) c.theme.checked = isNull;
  if (document.activeElement !== c.input) c.input.value = isNull ? '' : String(v);
  c.input.placeholder = isNull ? nullWord(c.key) : '';
  c.input.classList.toggle('invalid', !!msg);
  if (c.kind !== 'colour') return;
  const name = typeof v === 'string' && SPEC.colorNames.includes(v.toLowerCase()) ? v.toLowerCase() : '';
  c.blank.textContent = isNull ? '(theme decides)' : name ? '(choose a name)' : '(custom color)';
  c.names.value = name;
  const hex = hexOf(isNull ? S.remembered[c.key] : v);
  if (hex && c.pick.value.toLowerCase() !== hex) c.pick.value = hex;
  const ok = !isNull && !msg && CSS.supports('color', v);
  c.sw.style.background = ok ? v : '';
  c.sw.classList.toggle('unknown', !isNull && !ok);
  c.sw.title = isNull ? 'theme decides' : msg ? 'invalid' : ok ? v : 'render.py accepts this word, but it is not a CSS color: browsers ignore it';
}

// ---------- the single render function ----------
let timer = null;
let seq = 0;
function render() {
  CONTROLS.forEach(paintControl);
  const ds = diffs();
  for (const s of SECTIONS) {
    const n = s.keys.filter(changed).length;
    s.cnt.textContent = n ? n + ' changed' : '';
  }
  $('tgp-nchg').textContent = ds.length ? '\u00B7 ' + ds.length + ' changed' : '';
  const out = G.run(S.cfg, SAMPLE);
  if (out.startsWith('ERROR: ')) { S.error = out.slice(7); }
  else { S.error = ''; S.text = out; }
  const p = PAGES[S.page];
  const pv = $('tgp-preview');
  pv.style.background = p.bg;
  pv.style.setProperty('--fgColor-accent', p.accent);
  pv.classList.toggle('fitw', S.fit === 'width');
  pv.classList.toggle('fith', S.fit === 'height');
  for (const [id, fit] of [['tgp-fitw', 'width'], ['tgp-fith', 'height']]) {
    $(id).classList.toggle('on', S.fit === fit);
    $(id).setAttribute('aria-pressed', String(S.fit === fit));
  }
  for (const name of ['dark', 'light']) {
    $('tgp-' + name).classList.toggle('on', S.page === name);
    $('tgp-' + name).setAttribute('aria-pressed', String(S.page === name));
  }
  $('tgp-cfg').textContent = configText();
  const wf = workflowText();
  $('tgp-wf').textContent = wf;
  $('tgp-wf').hidden = !wf;
  $('tgp-wfhow').hidden = !wf;
  $('tgp-wfnone').hidden = !!wf;
  $('tgp-src').textContent = S.text || '';
  $('tgp-ndiff').textContent = ds.length;
  const ul = $('tgp-diff');
  ul.textContent = '';
  for (const k of ds) {
    const li = el('li');
    li.appendChild(document.createTextNode(k + ': '));
    li.appendChild(el('span', 'was', G.dumps(DEF[k])));
    li.appendChild(document.createTextNode(' \u2192 ' + G.dumps(getv(k))));
    ul.appendChild(li);
  }
  if (!ds.length) ul.appendChild(el('li', '', 'Nothing differs from the defaults.'));
  for (const id of ['tgp-copy', 'tgp-download', 'tgp-copywf']) {
    $(id).disabled = !!S.error || (id === 'tgp-copywf' && !wf);
    $(id).title = S.error ? 'Fix the error first: render.py would reject these settings' : '';
  }
  for (const id of ['tgp-said', 'tgp-saidwf']) $(id).textContent = id === S.saidAt ? S.said : '';
  paintMsg();
  if (!S.error && S.text !== S.drawn && M) {
    clearTimeout(timer);
    timer = setTimeout(() => draw(S.text), 150);
  }
}
function paintMsg() {
  const m = $('tgp-msg');
  const err = S.error || S.drawError;
  m.className = 'tgp-msg ' + (err ? 'bad' : 'ok');
  m.textContent = err ? err + ' (showing the last good chart)' :
    !M ? 'No preview: Mermaid did not load.' : S.drawn ? 'The chart matches the settings.' : 'Drawing...';
  $('tgp-ms').textContent = S.ms === null ? '' : 'drawn in ' + Math.round(S.ms) + ' ms';
}
// The page's one other outside link, the intro's link to the repo, has the same target and rel
// in the HTML above.
// The boxes are links, as on GitHub: each opens its issue in a new tab, so this page and the
// settings being tried stay open. Mermaid draws them as SVG <a xlink:href>, which honor target
// and rel; noopener keeps the opened page from reaching this one through window.opener.
function linksInNewTab(root) {
  for (const a of root.querySelectorAll('a')) {
    a.setAttribute('target', '_blank');
    a.setAttribute('rel', 'noopener noreferrer');
  }
}
async function draw(text) {
  const my = ++seq;
  const id = 'tgp-svg-' + my;
  const t0 = performance.now();
  try {
    const res = await M.render(id, text);
    if (my !== seq) return;
    $('tgp-preview').innerHTML = res.svg;
    linksInNewTab($('tgp-preview'));
    S.drawn = text; S.drawError = ''; S.ms = performance.now() - t0;
  } catch (e) {
    if (my !== seq) return;
    S.drawError = 'Mermaid: ' + String((e && e.message) || e).split('\n')[0];
    S.drawn = text;
  } finally {
    for (const x of [id, 'd' + id, 'i' + id]) {
      const n = document.getElementById(x);
      if (n && !$('tgp-preview').contains(n)) n.remove();
    }
  }
  paintMsg();
}

// ---------- the two forms out: workflow lines, settings file ----------
function say(text, at) {
  S.said = text; S.saidAt = at || 'tgp-said';
  for (const id of ['tgp-said', 'tgp-saidwf']) $(id).textContent = id === S.saidAt ? text : '';
}
async function copyText(text, pre, at, done) {
  try {
    await navigator.clipboard.writeText(text);
    say(done, at);
  } catch (e) {
    // No clipboard access (an old browser, or not allowed): select the text for Ctrl+C.
    if (pre === 'tgp-cfg') $('tgp-cfgbox').open = true;
    const range = document.createRange();
    range.selectNodeContents($(pre));
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e2) { ok = false; }
    say(ok ? done : 'The clipboard is not available here: the text is selected below, press Ctrl+C (Cmd+C on a Mac).', at);
  }
}
function copyConfig() { return copyText(configText(), 'tgp-cfg', 'tgp-said', 'Copied the settings file.'); }
function copyWorkflow() { return copyText(workflowText(), 'tgp-wf', 'tgp-saidwf', 'Copied the lines for your workflow.'); }
function downloadConfig() {
  const blob = new Blob([configText()], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = el('a');
  a.href = url;
  a.download = 'task-graph.json';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  say('Downloaded the settings file as task-graph.json.');
}

// ---------- wiring ----------
function wire() {
  $('tgp-dark').addEventListener('click', () => { S.page = 'dark'; render(); });
  $('tgp-light').addEventListener('click', () => { S.page = 'light'; render(); });
  $('tgp-fitw').addEventListener('click', () => { S.fit = 'width'; render(); });
  $('tgp-fith').addEventListener('click', () => { S.fit = 'height'; render(); });
  $('tgp-resetall').addEventListener('click', () => {
    S.cfg = clone(G.DEFAULTS); S.remembered = {}; S.said = ''; S.saidAt = 'tgp-said'; render();
  });
  $('tgp-copy').addEventListener('click', copyConfig);
  $('tgp-copywf').addEventListener('click', copyWorkflow);
  $('tgp-download').addEventListener('click', downloadConfig);
}

if (M) M.initialize({ startOnLoad: false });
else $('tgp-load').hidden = false;
buildPanel();
wire();
window.__tgp = { S, G, render, configText, workflowText, diffs };
render();
})();
</script>
</body></html>
"""


def build(out, emit_js=None):
    """Write the page to `out` and return its text."""
    r = load_render()
    spec = build_spec(r)
    sample = sample_issues()
    lines = spec['configLines']
    # The repo keeps no config file: the page's full config text comes from the OPTIONS
    # defaults, and must read back as those defaults, key for key and in order.
    text = config_text(r.DEFAULTS, lines)
    assert json.dumps(json.loads(text)) == json.dumps(r.DEFAULTS), 'config_text is not DEFAULTS'

    def as_json(obj):
        return json.dumps(obj, ensure_ascii=True, sort_keys=False).replace('</', '<\\/')

    html = PAGE
    for token, value in (('__SPEC__', as_json(spec)), ('__SAMPLE__', as_json(sample)),
                         ('__MERMAID_URL__', MERMAID_URL), ('__MERMAID_VERSION__', MERMAID_VERSION),
                         ('__REPO__', REPO)):
        html = html.replace(token, value)
    html = html.replace('__GENERATOR__', GENERATOR_JS.strip('\n'))   # last: no token inside it
    assert html.isascii(), 'the page must be pure ASCII'
    assert '__' not in re.sub(r'__tgp\w*', '', html), 'an unreplaced token'
    assert html.count('<script src=') == 1 and html.count('https://cdn') == 1
    size = len(html.encode('ascii'))
    assert size < MAX_BYTES, size
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(html.encode('ascii'))
    if emit_js:
        d = Path(emit_js)
        d.mkdir(parents=True, exist_ok=True)
        (d / 'generator.js').write_text(GENERATOR_JS + '\nmodule.exports = tgpMakeGenerator;\n')
        (d / 'spec.json').write_text(json.dumps(spec))
        (d / 'sample.json').write_text(json.dumps(sample))
    return html


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', metavar='PATH', required=True, help='where to write the page')
    parser.add_argument('--emit-js', metavar='DIR')
    args = parser.parse_args()
    page = build(args.out, args.emit_js)
    print(f'wrote {args.out} ({len(page)} bytes), mermaid {MERMAID_VERSION}')
