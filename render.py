#!/usr/bin/env python3
"""Draw the repo's task issues as a Mermaid graph in one generated discussion."""
import argparse
import html
import http.client
import io
import json
import os
import posixpath
import re
import sys
import urllib.error
import urllib.request

MARKER = '<!-- task-graph:generated -->'
INLINE = 'config input'  # the inline settings' name in errors and in the printed `config:` line
EMPTY_BODY = MARKER + '\nNo task issues yet'
MAX_DIAGRAM = 50000
MAX_EDGES = 500
MAX_BODY = 65536
HIDDEN_REASONS = ('NOT_PLANNED', 'DUPLICATE')
BYTES_ENV = os.supports_bytes_environ  # POSIX: the environment and arguments arrive as bytes
HOME_URL = 'https://github.com/ComplexRobot/issue-grapher'  # the tool's own repo, from any install
# A size guard's hint when no setting can shrink the output any more.
TOO_BIG = ('The graph is too big for one post; reduce the task list, for example by closing or '
           'unlabeling tasks.')
# The settings that shorten the text in every box, as (hint step, change): a size guard offers
# each whose change shortens the current diagram.
BOX_STEPS = (('set show_repo to false', {'show_repo': False}), ('lower repo_max', {'repo_max': 1}),
             ('set show_numbers to false', {'show_numbers': False}),
             ('set show_status to false', {'show_status': False}))

# Default status word colour per status: CSS names close to GitHub's colours for issue states,
# picked by eye on the neo-dark theme's box (#2a2020).
STATUS_COLORS = {'done': 'mediumpurple', 'in_progress': 'goldenrod', 'ready': 'forestgreen',
                 'blocked': 'firebrick', 'external': 'darkgray'}
STATUSES = tuple(STATUS_COLORS)
# The tables under the graph, in their default order, with their headings.
TABLES = {'in_progress': 'In progress', 'ready': 'Ready', 'blocked': 'Blocked', 'done': 'Done'}
THEMES = ('default', 'base', 'dark', 'forest', 'neutral', 'neo', 'neo-dark',
          'redux', 'redux-dark', 'redux-color', 'redux-dark-color')
# Shape name -> Mermaid brackets; the label goes in the middle.
SHAPES = {'rectangle': '[]', 'rounded': '()', 'pill': '([])', 'hexagon': '{{}}',
          'slanted': '[//]', 'cylinder': '[()]', 'framed': '[[]]'}
ARROWS = {'solid': '-->', 'dotted': '-.->', 'thick': '==>'}
COLOR_RE = re.compile(r'#(?:[0-9A-Fa-f]{3,4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})|[A-Za-z]+')
# Mermaid words that break the diagram as a colour (the last three only as an arrow colour).
RESERVED_COLOURS = ('end', 'default', 'graph', 'subgraph', 'class', 'classDef', 'linkStyle',
                    'interpolate', 'flowchart', 'v', 'call', 'href', 'click')
ELLIPSIS = '\u2026'
# Font names of plain words: Mermaid drops a font list with a hyphen or a single quote.
FONT_RE = re.compile(r'[A-Za-z][A-Za-z0-9]*(?: [A-Za-z][A-Za-z0-9]*)*(?:, ?[A-Za-z][A-Za-z0-9]*'
                     r'(?: [A-Za-z][A-Za-z0-9]*)*)*')
# Always sent: GitHub draws each box as a link and colours the link's label; ask for no underline,
# and for the label to keep its box's text colour (the theme's, or the status's `text`).
LINK_CSS = ('a, a * {text-decoration: none !important} '
            '.nodeLabel, .nodeLabel * {color: inherit !important}')
# Sent while a box shows another repo's name, always in a Markdown label, where that name (and
# its number with number_on_own_line) is in italics (`<em>`, which no escaped title can make):
# keep it on one line, upright unless the box's own `italic` style makes the whole label italic.
# A set `repo_color` adds its colour, `!important` to beat LINK_CSS.
REPO_CSS = '.nodeLabel em {font-style: inherit; white-space: nowrap}'


def number(low, high=None):
    """Check for a whole number from `low` up to `high` (no upper limit when None)."""
    text = f'an integer from {low} to {high}' if high else f'an integer of {low} or more'
    return (lambda v: type(v) is int and low <= v <= (high or v)), text


def or_null(check):
    """The same check, also accepting null (meaning: not set)."""
    return (lambda v: v is None or check[0](v)), check[1] + ', or null'


def names(choices):
    """Check for a list of names from `choices`, each at most once."""
    choices = tuple(choices)  # `in` on a tuple compares; on a dict it hashes, failing on a list
    return ((lambda v: type(v) is list and all(n in choices for n in v) and len(set(v)) == len(v)),
            f'a list of names from {", ".join(choices)}, with no repeats')


COLOUR = (lambda v: isinstance(v, str) and bool(COLOR_RE.fullmatch(v))
          and v not in RESERVED_COLOURS, 'a hex color such as #1f2937 or a CSS color name')
# A lone surrogate: half a character (a JSON `\udcff`, or bytes that are not UTF-8 in the
# environment), which no UTF-8 output can hold.
BROKEN = re.compile('[\ud800-\udfff]')
TEXT = (lambda v: isinstance(v, str) and bool(v.strip()) and not BROKEN.search(v),
        'a non-empty string')
FONT = (lambda v: isinstance(v, str) and bool(FONT_RE.fullmatch(v)),
        'font names such as Arial, Helvetica: letters, digits and spaces, split by commas')

# Every setting, in the order of a full config file: (key, default, allowed, emit).
# `*` is each status; its default is one value for all or a {status: value} dict.
# `allowed` is a tuple of choices, a {choice: Mermaid text} dict, or a (check, description) pair.
# `emit` is 'front <yaml path>: <text>' (front matter), 'css <text>' (the status's classDef),
# 'link <text>' (the arrows' linkStyle) or 'theme <rule>' (themeCSS, with show_status only);
# `{}` takes the value or its Mermaid text, `*` the status, and null or empty text adds nothing.
# Rows without `emit` are read where they are used.
OPTIONS = (
    ('theme', 'redux-dark', THEMES, 'front theme: {}'),
    ('look', 'neo', ('classic', 'handDrawn', 'neo'), 'front look: {}'),
    ('layout', 'dagre', ('dagre', 'elk'), 'front layout: {}'),
    ('direction', 'TB', ('LR', 'RL', 'TB', 'BT'), None),
    ('curve', 'basis', ('basis', 'linear', 'step', 'stepAfter', 'monotoneX'),
     'front flowchart.curve: {}'),
    ('font_family', 'Recursive, Georgia, Arial', or_null(FONT), 'front themeVariables.fontFamily: "{}"'),
    ('font_size', None, or_null(number(8, 40)), 'front themeVariables.fontSize: {}px'),
    ('show_status', True, (False, True), None),
    ('show_done', True, (False, True), None),
    ('show_numbers', False, (False, True), None),
    ('show_repo', True, (False, True), None),
    ('repo_max', 20, number(1), None),
    ('repo_color', STATUS_COLORS['external'], or_null(COLOUR), None),
    ('number_on_own_line', False, (False, True), None),
    ('title_max', 25, number(1), None),
    ('labels.task', 'task', TEXT, None),
    ('labels.in_progress', 'in-progress', TEXT, None),
    ('discussion.category', 'Announcements', TEXT, None),
    ('discussion.title', 'Live dependency graph', TEXT, None),
    ('discussion.history', False, (False, True), None),
    ('discussion.history_max', 50, or_null(number(1)), None),
    ('discussion.history_notice', True, (False, True), None),
    ('styles.*.fill', None, or_null(COLOUR), 'css fill:{}'),
    ('styles.*.border', 'lightslategray', or_null(COLOUR), 'css stroke:{}'),
    ('styles.*.text', None, or_null(COLOUR), 'css color:{}'),
    # `.node.<status>` would miss the handDrawn look, whose boxes have class rough-node.
    ('styles.*.status_color', STATUS_COLORS, or_null(COLOUR),
     'theme .* .nodeLabel strong {{color: {} !important}}'),
    ('styles.*.shape', 'rounded', SHAPES, None),
    ('styles.*.border_width', None, or_null(number(1, 10)), 'css stroke-width:{}px'),
    ('styles.*.border_style', {**dict.fromkeys(STATUSES, 'solid'), 'external': 'dashed'},
     {'solid': '', 'dashed': 'stroke-dasharray:5 5'}, 'css {}'),
    ('styles.*.bold', False, {False: '', True: 'font-weight:bold'}, 'css {}'),
    ('styles.*.italic', False, {False: '', True: 'font-style:italic'}, 'css {}'),
    ('arrows.color', 'lightslategray', or_null(COLOUR), 'link stroke:{}'),
    ('arrows.width', None, or_null(number(1, 10)), 'link stroke-width:{}px'),
    ('arrows.style', 'solid', ARROWS, None),
    ('arrows.from_external', 'dotted', ARROWS, None),
    ('page.tables', list(TABLES), names(TABLES), None),
    ('page.done_collapsed', True, (False, True), None),
    ('page.show_counts', True, (False, True), None),
    ('page.show_note', True, (False, True), None),
    ('page.show_credit', True, (False, True), None),
)


def settings():
    """Each OPTIONS row with `*` replaced by every status in turn."""
    for key, default, allowed, emit in OPTIONS:
        for status in STATUSES if '*' in key else ('',):
            value = default[status] if isinstance(default, dict) else default
            yield key.replace('*', status), value, allowed, emit


def lookup(config, key):
    """The value at a dotted key such as 'styles.done.fill'."""
    for part in key.split('.'):
        config = config[part]
    return config


def nest(pairs):
    """{'a.b': 1} style (key, value) pairs as nested dicts, in order."""
    out = {}
    for key, value in pairs:
        *groups, name = key.split('.')
        node = out
        for group in groups:
            node = node.setdefault(group, {})
        node[name] = value
    return out


DEFAULTS = nest((key, default) for key, default, _, _ in settings())

ISSUES_QUERY = '''
query($owner: String!, $name: String!, $label: String!, $after: String) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    issues(first: 100, after: $after, labels: [$label], states: [OPEN, CLOSED],
           orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        id number title url state stateReason
        labels(first: 100) { nodes { name } }
        issueDependenciesSummary { blockedBy }
        blockedBy(first: 50) {
          pageInfo { hasNextPage endCursor }
          nodes { number title url state stateReason repository { nameWithOwner } }
        }
      }
    }
  }
}
'''
# GitHub leaves out a blocker the token cannot read (in a private repo it has no access to), but
# the summary's blockedBy counts every open blocker. A server without the summary field (an older
# GitHub Enterprise Server) gets the query again without it, and no blocker counts as unread.
NO_SUMMARY = "Field 'issueDependenciesSummary' doesn't exist"
ISSUES_QUERY_NO_SUMMARY = ISSUES_QUERY.replace('        issueDependenciesSummary { blockedBy }\n', '')
BLOCKED_BY_QUERY = '''
query($id: ID!, $after: String) {
  node(id: $id) {
    ... on Issue {
      blockedBy(first: 50, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { number title url state stateReason repository { nameWithOwner } }
      }
    }
  }
}
'''
CATEGORIES_QUERY = '''
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id
    hasDiscussionsEnabled
    discussionCategories(first: 100) { nodes { id name } }
  }
}
'''
DISCUSSIONS_QUERY = '''
query($owner: String!, $name: String!, $categoryId: ID!, $after: String) {
  repository(owner: $owner, name: $name) {
    discussions(first: 100, after: $after, categoryId: $categoryId,
                orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes { id number closed title body }
    }
  }
}
'''
CREATE_MUTATION = '''
mutation($repositoryId: ID!, $categoryId: ID!, $title: String!, $body: String!) {
  createDiscussion(input: {repositoryId: $repositoryId, categoryId: $categoryId,
                           title: $title, body: $body}) {
    discussion { number }
  }
}
'''
# With discussion.history on: the new discussion's id too, for its first comment.
CREATE_WITH_ID = CREATE_MUTATION.replace('{ number }', '{ id number }')
COMMENT_MUTATION = '''
mutation($discussionId: ID!, $body: String!) {
  addDiscussionComment(input: {discussionId: $discussionId, body: $body}) {
    comment { id url }
  }
}
'''
# Each discussion.history comment starts with HISTORY_MARKER, then HISTORY_LINE; the comment's
# own time dates it. Over discussion.history_max the older ones are deleted, but with
# discussion.history_notice the oldest of them becomes the one notice instead (the NOTICE_MARKER
# line, then NOTICE). Only comments with a marker at the very start that the token's account
# wrote (viewerDidAuthor) count or are touched.
HISTORY_MARKER = '<!-- task-graph:history -->'
HISTORY_LINE = 'The graph at this point:'
NOTICE_MARKER = '<!-- task-graph:history-notice -->'
NOTICE = 'Older graph snapshots are deleted automatically. Only the newest {} kept, to keep this page short.'
COMMENTS_QUERY = '''
query($id: ID!, $after: String) {
  node(id: $id) {
    ... on Discussion {
      comments(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes { id body createdAt deletedAt viewerDidAuthor }
      }
    }
  }
}
'''
DELETE_COMMENT_MUTATION = '''
mutation($id: ID!) {
  deleteDiscussionComment(input: {id: $id}) { clientMutationId }
}
'''
EDIT_COMMENT_MUTATION = '''
mutation($commentId: ID!, $body: String!) {
  updateDiscussionComment(input: {commentId: $commentId, body: $body}) { clientMutationId }
}
'''
FILE_QUERY = '''
query($owner: String!, $name: String!, $expression: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $expression) { ... on Blob { text } }
  }
}
'''
UPDATE_MUTATION = '''
mutation($discussionId: ID!, $title: String!, $body: String!) {
  updateDiscussion(input: {discussionId: $discussionId, title: $title, body: $body}) {
    discussion { number }
  }
}
'''


def as_text(value):
    """An environment value or argument as the UTF-8 text GitHub sends, whatever the locale (a C
    locale makes Python read it as ASCII); bytes that are not UTF-8 stay lone surrogates. Where
    the environment is not bytes (Windows) it is text already, and stays as it is."""
    return os.fsencode(value).decode('utf-8', 'surrogateescape') if BYTES_ENV else value


def as_path(text):
    """`as_text` undone: a path in that text as the name the system uses."""
    return os.fsdecode(text.encode('utf-8', 'surrogateescape')) if BYTES_ENV else text


class Fail(Exception):
    """An expected failure; main() prints its message as one line."""


# ---------- config ----------

def load_config(file=None, inline=None, environ=None):
    """The settings: the OPTIONS defaults, then the JSON file named `file`, then the inline JSON
    `inline` (empty or blank: none). Return them with the `config:` line's list of sources."""
    layers, notes, file = [], [], (file or '').strip()
    if file:
        text, note = read_file(file, environ or {})
        layers.append((file, parse(text, file)))
        notes.append(note)
    if (inline or '').strip():
        layers.append((INLINE, parse(inline, INLINE)))
        notes.append('')
    config = validate_config(*layers)
    return config, ['defaults'] + [f'{source} ({count(size(raw), "setting")}{note})'
                                   for (source, raw), note in zip(layers, notes)]


def parse(text, source):
    """The JSON value in `text`, from `source` (a file path or INLINE)."""
    if not text.strip():
        raise Fail(f'{source} is not valid JSON: it is empty')
    try:
        return json.loads(text)
    except ValueError as error:
        raise Fail(f'{source} is not valid JSON: {error}') from None
    except RecursionError:
        raise Fail(f'{source} is JSON nested too deeply to read') from None


def size(raw):
    """How many settings a source names: groups count field by field, a list counts once."""
    return sum(size(v) if isinstance(v, dict) else 1 for v in raw.values())


def read_file(name, environ):
    """Config file `name` as (text, note): from the workspace (GITHUB_WORKSPACE, else the current
    folder) when it is there, else through the API at GITHUB_SHA (else the default branch). On
    every system `\\` is a separator, and a path absolute in POSIX or Windows form, or climbing
    out of the workspace, is read only from disk, never fetched."""
    if '\0' in name:
        shown = name.replace('\0', '\\0')
        raise Fail(f'config file {shown} cannot be read: its path has a NUL character')
    path = posixpath.normpath(name.replace('\\', '/'))
    absolute = path.startswith('/') or re.match(r'[A-Za-z]:', path)
    try:
        folder = environ.get('GITHUB_WORKSPACE') or as_text(os.getcwd())
    except OSError as error:
        raise Fail(f'config file {name} cannot be read: there is no current folder') from None
    local = as_path(os.path.join(folder, path))
    try:
        with open(local, 'rb') as file:
            data = file.read()
    except (FileNotFoundError, NotADirectoryError):
        data = None
    except OSError as error:
        reason = 'it is a folder' if os.path.isdir(local) else error.strerror or error
        raise Fail(f'config file {name} cannot be read: {reason}') from None
    if data is not None:
        try:
            return re.sub('^\ufeff', '', data.decode('utf-8')), ''
        except UnicodeDecodeError as error:
            raise Fail(f'{name} is not valid UTF-8: {error.reason} at byte {error.start}') from None
    if absolute or path.split('/')[0] == '..':
        raise Fail(f'config file {name} not found{"" if absolute else " in " + folder}, and only '
                   'a path inside the repo can be fetched')
    ref = (environ.get('GITHUB_SHA') or '').strip() or 'HEAD'
    try:
        api = Api(environ)
        repo = api.repository('config file query', FILE_QUERY, expression=f'{ref}:{path}')
    except Fail as error:
        raise Fail(f'config file {name} not found in {folder}, and fetching it failed: '
                   f'{error}') from None
    blob, where = repo.get('object') if isinstance(repo, dict) else None, f'{api.owner}/{api.name}'
    if not isinstance(blob, dict):
        raise Fail(f'config file {name} not found in {folder} or in {where} at {ref}')
    if not isinstance(blob.get('text'), str):
        raise Fail(f'config file {name} not found in {folder}, and in {where} at {ref} it is ' + (
            'not a file' if 'text' not in blob else 'binary or too large to fetch'))
    return blob['text'].lstrip('\ufeff'), f', fetched at {ref[:7]}'


def validate_config(*layers):
    """Merge each layer over DEFAULTS in turn, field by field (a list is replaced whole), and
    reject unknown keys and bad values, naming the source. A layer is a (source, raw) pair, or
    a bare raw value from the config input."""
    config, setters = DEFAULTS, {}  # setters: arrows key -> (index, source) of its last layer
    for index, layer in enumerate(layers):
        source, raw = layer if isinstance(layer, tuple) else (INLINE, layer)
        config = merge(config, raw, '', source)
        for key, _, allowed, _ in settings():
            value = lookup(config, key)
            if isinstance(allowed, tuple) and callable(allowed[0]):
                if not allowed[0](value):
                    bad(key, value, allowed[1], source)
            elif not any(type(value) is type(choice) and value == choice for choice in allowed):
                bad(key, value, ', '.join(c if isinstance(c, str) else json.dumps(c)
                                          for c in allowed), source)
        setters.update(dict.fromkeys(raw.get('arrows', {}), (index, source)))
    # Checked on the merged settings: the width and the thick style may come from two sources;
    # the error names the later one. No default is thick, so a thick key has a setter.
    arrows = config['arrows']
    if arrows['width'] is not None and 'thick' in (arrows['style'], arrows['from_external']):
        later = max(setters[k] for k in ('width', 'style', 'from_external')
                    if k == 'width' or arrows[k] == 'thick')[1]
        raise Fail(f'{later}: "arrows.width" is {json.dumps(arrows["width"])}, but a thick '
                   'arrow is chosen (arrows.style or arrows.from_external); a set width makes '
                   'thick arrows that width too, so set "arrows.width" to null or choose '
                   'another arrow style')
    return config


def merge(defaults, raw, prefix, source):
    """Return `defaults` overlaid with `raw`, keeping each key `raw` leaves out."""
    if not isinstance(raw, dict):
        bad(prefix.rstrip('.') or '(top level)', raw, 'a JSON object', source)
    unknown = sorted(set(raw) - set(defaults))
    if unknown:
        raise Fail(f'{source}: unknown key "{prefix}{unknown[0]}"; '
                   f'allowed keys: {", ".join(defaults)}')
    return {key: merge(default, raw.get(key, {}), f'{prefix}{key}.', source)
            if isinstance(default, dict) else raw.get(key, default)
            for key, default in defaults.items()}


def bad(key, value, allowed, source):
    """Raise a config error naming the source, the key, the bad value and what is allowed."""
    raise Fail(f'{source}: bad value {json.dumps(value)} for "{key}"; allowed: {allowed}')


# ---------- render ----------

def plain(text):
    """Control characters as spaces, and a zero-width space after every @ so no one is mentioned."""
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', text).replace('@', '@\u200b')


def shorten(title, size):
    """`title` if it fits in `size` characters, else cut to fit with a closing `…`."""
    if len(title) <= size:
        return title
    return re.sub(r'[\s\x00-\x1f\x7f]+$', '', title[:size - 1]) + ELLIPSIS


def mermaid_text(text):
    """Escape a title for a quoted Mermaid label; `$` stops KaTeX math."""
    text = plain(text).replace('#', '#35;')
    text = text.replace('&', '#38;')
    text = text.replace('"', '#quot;')
    text = text.replace('<', '#lt;').replace('>', '#gt;')
    text = text.replace('`', '#96;')
    text = text.replace('\\', '#92;')
    text = text.replace('%', '#37;')
    text = text.replace('$', '#36;')
    return text.replace(':', '#58;')


def markdown_label_text(text):
    """Escape text for a Markdown-string label: every ASCII punctuation character as `#code;`,
    which Mermaid decodes after the Markdown, so nothing starts a list, bold, icon or math.
    Edge spaces become `#32;`, as the Markdown would drop them."""
    text = re.sub(r'[!-/:-@\[-`{-~]', lambda m: f'#{ord(m[0])};', plain(text))
    return re.sub(r'^ +| +$', lambda m: '#32;' * len(m[0]), text)


def markdown_text(text):
    """Escape a title as plain Markdown text, also inside a table cell. A zero-width space
    after `#`, `:` and `www` stops issue references, links and emoji codes."""
    text = re.sub(r'([\\`*_\[\]|~$])', r'\\\1', plain(text)).replace('#', '#\u200b')
    text = re.sub(r'(?i)(www)(?=\.)', '\\1\u200b', text.replace(':', ':\u200b'))
    return html.escape(text, quote=False)


def is_hidden(item):
    """Closed as not planned or duplicate."""
    return item['state'] == 'CLOSED' and item.get('stateReason') in HIDDEN_REASONS


def status_of(issue, in_progress_label):
    """Status of a task issue: hidden, done, in_progress, blocked or ready."""
    if issue['state'] == 'CLOSED':
        return 'hidden' if is_hidden(issue) else 'done'
    if in_progress_label.lower() in (label.lower() for label in issue['labels']):
        return 'in_progress'
    if issue.get('unread') or any(b['state'] == 'OPEN' for b in issue['blockedBy']):
        return 'blocked'
    return 'ready'


def node_key(item, repo):
    """Sort and identity key: same-repo items first, then by repo and number."""
    other = item['repo'].lower() != repo.lower()
    return (other, item['repo'].lower() if other else '', item['number'])


def node_id(key, status, others):
    """Mermaid id: i<n> for a task, x<n> for an external issue of this repo,
    x<k>_<n> for issue n of the k-th other repo in `others`, h<n> for task n's unread blockers."""
    other, other_repo, number = key
    if other:
        return f'x{others.index(other_repo) + 1}_{number}'
    if other_repo == UNREAD:
        return f'h{number}'
    return f'x{number}' if status == 'external' else f'i{number}'


# A task's open blockers that the token cannot read: one box per task, keyed (False, UNREAD, n)
# so it sorts after this repo's issues, with no number, repo name or link.
UNREAD = 'unread'


def unread_text(n):
    """The unread blockers' box text."""
    return 'Hidden blocker' if n == 1 else f'{n} hidden blockers'


def unread_warning(number, n):
    """The warning for task `number` with `n` open blockers the token cannot read."""
    return (f'#{number} has {count(n, "blocker")} this token cannot read. ' + (
        "It is drawn as a hidden blocker. To show it, give the token read access to that "
        "repository's issues." if n == 1 else
        f"They are drawn as one box, {n} hidden blockers. To show them, give the token read "
        "access to those repositories' issues."))


def prefix(item, repo):
    """'#n' for the repo itself, 'owner/repo#n' for another repo."""
    other = node_key(item, repo)[0]
    return f'{item["repo"]}#{item["number"]}' if other else f'#{item["number"]}'


def render(issues, config, counts=None):
    """Return the discussion body for the task issues in `issues`; fill `counts`, when given,
    with the number of boxes and arrows drawn and, with discussion.history on, 'comment': the
    error for a history comment over MAX_BODY, else None."""
    status = {i['number']: status_of(i, config['labels']['in_progress']) for i in issues}
    tasks = {i['number']: i for i in issues if status[i['number']] != 'hidden'}
    if not tasks:
        return EMPTY_BODY
    repo = issues[0]['repo']
    # The tasks in the diagram: without show_done, done ones are dropped like hidden ones.
    drawn = {n: t for n, t in tasks.items() if config['show_done'] or status[n] != 'done'}
    nodes, edges = {}, set()
    for task in drawn.values():
        task_key = node_key(task, repo)
        nodes[task_key] = (task, status[task['number']])
        for blocker in task['blockedBy']:
            key = node_key(blocker, repo)
            internal = not key[0] and blocker['number'] in status
            # Without show_done, a closed external blocker is left out like a done task.
            if ((internal and blocker['number'] not in drawn) or is_hidden(blocker)
                    or (blocker['state'] == 'CLOSED' and not config['show_done'])):
                continue
            if not internal:
                nodes[key] = (blocker, 'external')
            edges.add((task_key, key))
        if task.get('unread'):  # drawn like an external blocker, still open
            key = (False, UNREAD, task['number'])
            nodes[key] = ({'number': task['number'], 'title': unread_text(task['unread']),
                           'url': None, 'state': 'OPEN', 'repo': repo}, 'external')
            edges.add((task_key, key))
    if counts is not None:
        counts.update(boxes=len(nodes), arrows=len(edges), unread=[
            (key[2], drawn[key[2]]['unread']) for key in sorted(nodes) if key[1] == UNREAD])
    # The statuses of the closed boxes: done tasks and closed external blockers.
    closed = {s for item, s in nodes.values() if item['state'] == 'CLOSED'}
    # The settings that can still shrink the output, for the size guards' hints.
    done = ['set show_done to false'] if config['show_done'] and closed else []
    titles = ['lower title_max'] if config['title_max'] > 1 and any(
        len(item['title']) > 1 for key, (item, _) in nodes.items() if key[1] != UNREAD) else []
    boxes = lambda: [step for step, change in BOX_STEPS if nodes and len(diagram_text(
        nodes, edges, repo, {**config, **change})) < len(diagram_text(nodes, edges, repo, config))]
    if len(edges) > MAX_EDGES:
        raise Fail(f'graph has {len(edges)} edges, over the limit of {MAX_EDGES}. ' + (
            'Setting show_done to false leaves out closed issues and their arrows.'
            if any(nodes[key][0]['state'] == 'CLOSED' for edge in edges for key in edge)
            else TOO_BIG))
    chart = 'Every task is done.'  # with show_done false, nothing is left to draw
    if nodes:
        diagram = diagram_text(nodes, edges, repo, config)
        if len(diagram) > MAX_DIAGRAM:
            raise Fail(f'diagram has {len(diagram)} characters, over the limit of {MAX_DIAGRAM}. '
                       + hint(done + titles + boxes()))
        repo_names = config['show_repo'] and any(key[0] for key in nodes)
        chart = ('```mermaid\n' + front_matter(config, repo_names, 'external' in closed) + diagram
                 + '```')
    page = config['page']
    credit = f'<sub>Want this graph for your own repo? Get it [here]({HOME_URL}).</sub>'
    note = ['> [!NOTE]', '> This discussion is generated by the task-graph workflow from the issues '
            f'labelled "{markdown_text(config["labels"]["task"])}". Edits by hand will be '
            'overwritten.']
    note += ['>', '> ' + credit] if page['show_credit'] else []
    end = '\n'.join(note) if page['show_note'] else credit if page['show_credit'] else ''
    # Blocks split by one blank line; a block left empty (no table shown, no note) is dropped.
    blocks = [MARKER + '\n' + chart, tables(tasks, status, repo, page), end]
    body = '\n\n'.join(block for block in blocks if block)
    if len(body) > MAX_BODY:
        raise Fail(f'body has {len(body)} characters, over the limit of {MAX_BODY}. '
                   + hint(done + ['leave tables out of page.tables'] * bool(blocks[1]) + titles
                        + boxes()))
    # The discussion.history comment holds only the chart, but its two lines can make it longer
    # than the post. Only a run that writes the post adds it, so write_discussion refuses it then,
    # before the post is written, not after.
    log = len(f'{HISTORY_MARKER}\n{HISTORY_LINE}\n\n{chart}')
    if counts is not None and config['discussion']['history']:
        counts['comment'] = None
        if log > MAX_BODY:  # turning history off always helps, so never TOO_BIG here
            steps = done + titles + boxes()
            counts['comment'] = (f'history comment would have {log} characters, over the limit '
                                 f'of {MAX_BODY}. ' + (hint(steps) + ' ' if steps else '')
                                 + 'To add no comment, set discussion.history to false.')
    return body


def hint(steps):
    """'To shorten it, a, b or c.' from the steps that can still help, else TOO_BIG."""
    if not steps:
        return TOO_BIG
    return 'To shorten it, ' + ' or '.join(filter(None, [', '.join(steps[:-1]), steps[-1]])) + '.'


def emitted(config, place, status=''):
    """Mermaid text of each set value whose row emits at `place`: 'front', 'css', 'link' or
    'theme'."""
    out = []
    for key, _, allowed, emit in OPTIONS:
        where, _, template = (emit or '').partition(' ')
        if where == place:
            value = lookup(config, key.replace('*', status))
            value = allowed[value] if isinstance(allowed, dict) else value
            if value is not None and value != '':
                out.append(template.replace('*', status).format(value))
    return out


def front_matter(config, names=False, closed_external=False):
    """The Mermaid front-matter block: each 'front' setting at its YAML path, then themeCSS:
    LINK_CSS, REPO_CSS when `names` (a Markdown label shows another repo's name) and, with
    show_status, each status's 'theme' rules, and with `closed_external` done's word colour
    for the `closed` class (the title's when null)."""
    tree = nest(text.split(': ', 1) for text in emitted(config, 'front'))
    repo = config['repo_color']
    repo_css = REPO_CSS[:-1] + f'; color: {repo} !important}}' if repo else REPO_CSS
    rules = [rule for status in STATUSES for rule in emitted(config, 'theme', status)]
    colour = config['styles']['done']['status_color'] or 'inherit'
    rules += [f'.closed .nodeLabel strong {{color: {colour} !important}}'] * closed_external
    css = ' '.join([LINK_CSS] + [repo_css] * names + (rules if config['show_status'] else []))
    lines = ['---', 'config:', *yaml_lines(tree, '  '), f'  themeCSS: "{css}"', '---', '']
    return '\n'.join(lines)


def yaml_lines(tree, indent):
    """Nested dicts of plain values as YAML lines."""
    for name, value in tree.items():
        if isinstance(value, dict):
            yield f'{indent}{name}:'
            yield from yaml_lines(value, indent + '  ')
        else:
            yield f'{indent}{name}: {value}'


def diagram_text(nodes, edges, repo, config):
    """Flowchart text after the front matter: nodes, edges, clicks and classes."""
    keys = sorted(nodes)
    others = sorted({key[1] for key in keys if key[0]})
    ids = {key: node_id(key, nodes[key][1], others) for key in keys}
    styles, arrows = config['styles'], config['arrows']
    lines = [f'flowchart {config["direction"]}']
    # A closed external blocker keeps the external box, with the word `done`.
    closed = [ids[k] for k in keys if nodes[k][1] == 'external'
              and nodes[k][0]['state'] == 'CLOSED']
    for key in keys:
        item, status = nodes[key]
        word = 'done' if item['state'] == 'CLOSED' else status
        # Another repo's name with show_repo (no owner when it is this repo's owner), cut to
        # repo_max, on its own first line; `#n` with show_numbers joins it there when
        # number_on_own_line, else goes before the title. Real line breaks: `<br/>` makes
        # Mermaid decode the escapes first.
        name = ''
        if key[0] and config['show_repo']:
            owner, _, short = item['repo'].partition('/')
            same = owner.lower() == repo.partition('/')[0].lower()
            name = shorten(short if same else item['repo'], config['repo_max'])
        # A Markdown label with show_status, or for the REPO_CSS hook on a box with a name.
        markdown = config['show_status'] or bool(name)
        escape = markdown_label_text if markdown else mermaid_text
        unread = key[1] == UNREAD  # its text is not a title: never cut, and no number
        title = item['title'] if unread else shorten(item['title'], config['title_max'])
        label, name = escape(title), escape(name)
        number = f'#{item["number"]}' if config['show_numbers'] and not unread else ''
        number = escape(number) if markdown else number
        own_line = config['number_on_own_line']
        if name and own_line:
            name, number = name + number, ''
        if number:
            label = number + ('\n' if own_line else ' ') + label
        if name:
            label = f'*{name}*\n{label}'  # the REPO_CSS hook
        if config['show_status']:
            # A Markdown string (in backticks) with the status word in bold on the last line.
            label = f'`{label or "#32;"}\n**{word.replace("_", "-")}**`'
        elif markdown:
            label = f'`{label}`'
        label = label or ' '  # an empty label is a Mermaid syntax error
        shape = SHAPES[styles[status]['shape']]
        half = len(shape) // 2
        lines.append(f'  {ids[key]}{shape[:half]}"{label}"{shape[half:]}')
    for blocked, blocker in sorted(edges):
        arrow = ARROWS[arrows['from_external' if nodes[blocker][1] == 'external' else 'style']]
        lines.append(f'  {ids[blocker]} {arrow} {ids[blocked]}')
    link = emitted(config, 'link')
    if edges and link:
        lines.append('  linkStyle default ' + ','.join(link))
    for key in keys:
        if key[1] != UNREAD:
            lines.append(f'  click {ids[key]} "{nodes[key][0]["url"]}"')
    for name in STATUSES:
        css = emitted(config, 'css', name)
        if css:  # an empty classDef is a syntax error; the class works without one
            lines.append(f'  classDef {name} ' + ','.join(css))
    for name in STATUSES:
        members = [ids[k] for k in keys if nodes[k][1] == name]
        if members:
            lines.append(f'  class {",".join(members)} {name}')
    if closed and config['show_status']:  # no classDef: the class only colours the status word
        lines.append(f'  class {",".join(closed)} closed')
    return '\n'.join(lines) + '\n'


def tables(tasks, status, repo, page):
    """A table per status in `page.tables`: issue, plain title and, for Blocked, the open
    blockers. Done is folded with `page.done_collapsed`; a status without issues is left out."""
    out = []
    for name in page['tables']:
        items = [tasks[n] for n in sorted(tasks) if status[n] == name]
        if not items:
            continue
        columns = ['Issue', 'Task'] + (['Waiting on'] if name == 'blocked' else [])
        rows = [columns, ['---'] * len(columns)]
        for item in items:
            rows.append([prefix(item, repo), markdown_text(item['title'])])
            if name == 'blocked':
                waits = sorted((b for b in item['blockedBy'] if b['state'] == 'OPEN'),
                               key=lambda b: node_key(b, repo))
                rows[-1].append(', '.join([prefix(b, repo) for b in waits] + (
                    [unread_text(item['unread']).lower()] if item.get('unread') else [])))
        table = '\n'.join('| ' + ' | '.join(row) + ' |' for row in rows)
        heading = TABLES[name] + (f' ({len(items)})' if page['show_counts'] else '')
        out.append(f'<details><summary>{heading}</summary>\n\n{table}\n\n</details>'
                   if name == 'done' and page['done_collapsed'] else f'### {heading}\n\n{table}')
    return '\n\n'.join(out)


# ---------- GitHub ----------

class Api:
    """Where and how to call GitHub's GraphQL API for one repository."""

    def __init__(self, environ):
        self.token = (environ.get('GITHUB_TOKEN') or '').strip()
        repository = environ.get('GITHUB_REPOSITORY', '')
        if not self.token:
            raise Fail('no token: set the token input, or GITHUB_TOKEN on the command line, to a '
                       'token that can read issues and discussions')
        if repository.count('/') != 1 or not all(repository.split('/')) or BROKEN.search(repository):
            raise Fail('GITHUB_REPOSITORY must be set as owner/repo')
        if BROKEN.search(environ.get('GITHUB_SERVER_URL') or ''):  # the graph's URL, like the repo
            raise Fail('GITHUB_SERVER_URL is not valid UTF-8')
        self.owner, self.name = repository.split('/')
        self.own = environ.get('TASK_GRAPH_USES_WORKFLOW_TOKEN') == 'true'
        self.url = environ.get('GITHUB_GRAPHQL_URL') or (
            (environ.get('GITHUB_API_URL') or 'https://api.github.com').rstrip('/') + '/graphql')

    def query(self, op, document, **variables):
        """Run one GraphQL document; fail, naming `op`, on HTTP errors or on an `errors` array,
        adding what the token needs when GitHub refused it."""
        write = document.lstrip().startswith('mutation')
        try:
            response = transport(self.url, self.token,
                                 {'query': document, 'variables': variables})
        except Fail as error:
            refused = 401 if str(error).endswith('HTTP 401') else str(error).endswith('HTTP 403')
            raise Fail(f'{op}: {error}' + refusal(op, write, refused, self.own)) from None
        if not isinstance(response, dict):
            raise Fail(f'{op}: GitHub GraphQL returned a response that is not a JSON object')
        if response.get('errors'):
            errors = response['errors']
            refused = any(isinstance(e, dict) and (e.get('type') in REFUSED_TYPES or str(
                e.get('message')).startswith('Resource not accessible')) for e in errors)
            raise Fail(f'{op}: GitHub GraphQL errors: ' + '; '.join(map(error_text, errors))
                       + refusal(op, write, refused, self.own))
        if not isinstance(response.get('data'), dict):
            raise Fail(f'{op}: GitHub GraphQL returned no data')
        return response['data']

    def repository(self, op, document, **variables):
        """Run a query rooted at repository(owner, name) and return that object."""
        data = self.query(op, document, owner=self.owner, name=self.name, **variables)
        if not data.get('repository'):
            raise Fail(f'repository {self.owner}/{self.name} not found')
        return data['repository']


REFUSED_TYPES = ('FORBIDDEN', 'INSUFFICIENT_SCOPES')  # GraphQL error types of a refused token


def refusal(op, write, refused, own=False):
    """The sentence added to a call's error when GitHub refused the token (401: not accepted at
    all): what it needs (a token itself is never printed). `own`: the token is the workflow's
    own (action.yml says so in TASK_GRAPH_USES_WORKFLOW_TOKEN), which no workflow can let edit
    a discussion; any other token can be given what it lacks."""
    whose = 'the token from the token input (GITHUB_TOKEN on the command line)'
    if not refused:
        return ''
    if own:
        whose = ("the workflow's own token, which the action uses when the token input is empty "
                 'or not given')
    if refused == 401:  # the workflow's own token lasts only while its job runs, at most 24 hours
        return (f'. GitHub did not accept {whose}: it expires when its job ends or after at most '
                '24 hours, so run the workflow again' if own else
                f'. GitHub did not accept {whose}: it is wrong, expired or revoked, so make a '
                'new one')
    if write:
        return (f'. GitHub refused {whose}. It cannot edit a discussion: set the token input to a '
                'token with Discussions read and write on this repo, see the README' if own else
                f'. GitHub refused {whose}: it needs Discussions read and write on this repo')
    return (f'. GitHub refused {whose}: it needs read access to issues'
            + (', discussions and contents' if op == 'config file query' else ' and discussions')
            + (", which it gets from the workflow's permissions" if own else ''))


def error_text(error):
    """One GraphQL error as its message, plus its path and type when present."""
    if not isinstance(error, dict):
        return str(error)
    details = []
    if isinstance(error.get('path'), list) and error['path']:
        details.append('path: ' + '.'.join(str(part) for part in error['path']))
    if error.get('type'):
        details.append(f'type: {error["type"]}')
    text = str(error.get('message', error))
    return f'{text} ({", ".join(details)})' if details else text


# Each backslash escape of a JSON text, one at a time so `\\` is skipped whole; group 1 is a
# surrogate escape that is not half of a pair (a pair is one character, kept).
LONE_ESCAPE = re.compile(r'\\(?:u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}'
                         r'|(u[dD][89a-fA-F][0-9a-fA-F]{2})|.)', re.S)


def transport(url, token, payload):
    """POST a GraphQL payload with urllib and return the decoded JSON."""
    try:
        request = urllib.request.Request(url, data=json.dumps(payload).encode(), method='POST')
        request.add_header('Authorization', f'bearer {token}')
        request.add_header('Content-Type', 'application/json')
        request.add_header('User-Agent', 'task-graph')
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read()
    except urllib.error.HTTPError as error:
        raise Fail(f'GitHub GraphQL returned HTTP {error.code}' + rate_limit(error)) from None
    except OSError as error:
        raise Fail(f'GitHub GraphQL request failed: {getattr(error, "reason", error)}') from None
    except http.client.HTTPException as error:  # a reply cut off, or not HTTP at all
        name, text = type(error).__name__, str(error)  # IncompleteRead's text names it already
        raise Fail('GitHub GraphQL request failed: '
                   + (text if text.startswith(name) else f'{name}: {text}')) from None
    except ValueError as error:  # it cannot be sent: a header can hold no line break and only
        # Latin-1 (never print the token, not even in part), and the address must be a URL
        raise Fail('GitHub GraphQL request failed: ' + (
            'the token (the token input, or GITHUB_TOKEN on the command line) contains '
            'characters that cannot be sent' if re.search('[^\x00-\t\x0b\x0c\x0e-\xff]', token)
            else f'the address {url} cannot be used: {error}')) from None
    try:  # a lone surrogate escape (a title's `\udcff`) as U+FFFD, so the body stays UTF-8
        return json.loads(LONE_ESCAPE.sub(lambda m: '\\ufffd' if m[1] else m[0],
                                          text.decode('utf-8')))
    except ValueError:
        raise Fail('GitHub GraphQL returned a response that is not JSON') from None
    except RecursionError:
        raise Fail('GitHub GraphQL returned JSON nested too deeply to read') from None


def rate_limit(error):
    """The sentence for an HTTP 429, or a 403 that GitHub marks as a rate limit (no requests
    left, a retry-after header or a rate limit message), else ''. A 403 without those marks
    keeps the refused-token sentence. No header value or body text is printed except a whole
    number of seconds to wait."""
    if error.code not in (403, 429):
        return ''
    headers = error.headers or {}
    wait = (headers.get('retry-after') or '').strip()
    try:
        body = error.read(65536).decode('utf-8', 'replace').lower()
    except (OSError, ValueError):
        body = ''
    spent = (headers.get('x-ratelimit-remaining') or '').strip() == '0'
    if error.code == 403 and not (wait or spent or 'rate limit' in body or 'abuse' in body):
        return ''
    wait = f'in {int(wait)} seconds' if re.fullmatch('[0-9]{1,6}', wait) else 'later'
    return f". GitHub's rate limit was hit: run again {wait}"


def nodes_of(connection):
    """Non-null nodes of a GraphQL connection."""
    return [node for node in (connection or {}).get('nodes') or [] if node]


def next_cursor(connection):
    """The cursor of a connection's next page, or None when there is none."""
    info = (connection or {}).get('pageInfo') or {}
    return (info.get('hasNextPage') and info.get('endCursor')) or None


def fetch_issues(api, label):
    """Every open and closed issue with `label`, with all its blockers."""
    issues, after, document = [], None, ISSUES_QUERY
    while True:
        try:
            repository = api.repository('issues query', document, label=label, after=after)
        except Fail as error:  # once, on a server without the summary field
            if document != ISSUES_QUERY or NO_SUMMARY not in str(error):
                raise
            document = ISSUES_QUERY_NO_SUMMARY
            continue
        connection = repository.get('issues')
        for node in nodes_of(connection):
            issues.append(issue_record(api, node, repository['nameWithOwner']))
        after = next_cursor(connection)
        if after is None:
            return sorted(issues, key=lambda i: i['number'])


def issue_record(api, node, repo):
    """Plain dict for one issue, paging its blockedBy list to the end; 'unread', when above 0,
    is how many of its open blockers the token cannot read."""
    def common(item):
        return {'number': item['number'], 'title': item['title'], 'url': item['url'],
                'state': item['state'], 'stateReason': item.get('stateReason')}

    connection = node.get('blockedBy')
    blockers, after = nodes_of(connection), next_cursor(connection)
    while after is not None:
        data = api.query('blockedBy query', BLOCKED_BY_QUERY, id=node['id'], after=after)
        connection = (data.get('node') or {}).get('blockedBy')
        blockers, after = blockers + nodes_of(connection), next_cursor(connection)
    record = {**common(node), 'repo': repo,
              'labels': [label['name'] for label in nodes_of(node.get('labels'))],
              'blockedBy': [{**common(b), 'repo': b['repository']['nameWithOwner']}
                            for b in blockers if (b.get('repository') or {}).get('nameWithOwner')]}
    total = (node.get('issueDependenciesSummary') or {}).get('blockedBy')
    # Open blockers it can see: the kept ones (a blocker without its repository is not), each
    # counted once, as the summary counts them.
    seen = {(b['repo'].lower(), b['number']) for b in record['blockedBy'] if b['state'] == 'OPEN'}
    unread = total - len(seen) if type(total) is int else 0
    return dict(record, unread=unread) if unread > 0 else record


def write_discussion(api, discussion, body, log=None, refuse=None):
    """Create or update the graph discussion; return (created, updated or unchanged, its number).
    With `log` (a dict), a run that creates or updates it puts its node id in log['id']. With
    `refuse` (an error), a run that would create or update it fails with that instead."""
    repository = api.repository('categories query', CATEGORIES_QUERY)
    category = discussion['category']
    if not repository.get('hasDiscussionsEnabled'):
        raise Fail(f'Discussions are disabled in {api.owner}/{api.name}; enable them and '
                   f'keep a "{category}" category')
    ids = [c['id'] for c in nodes_of(repository.get('discussionCategories'))
           if c.get('name') == category]
    if not ids:
        raise Fail(f'discussion category "{category}" not found in {api.owner}/{api.name}')
    found = find_discussion(api, ids[0])
    if found is not None and same_body(found.get('body') or '', body) and (
            found.get('title') == discussion['title']):
        return 'unchanged', found['number']
    if refuse:  # nothing written yet, so no post goes without its comment
        raise Fail(refuse)
    if found is None:
        data = api.query('createDiscussion', CREATE_MUTATION if log is None else CREATE_WITH_ID,
                         repositoryId=repository['id'], categoryId=ids[0],
                         title=discussion['title'], body=body)
        found = data['createDiscussion']['discussion']
        result, number = 'created', found['number']
    else:
        data = api.query('updateDiscussion', UPDATE_MUTATION, discussionId=found['id'],
                         title=discussion['title'], body=body)
        result, number = 'updated', data['updateDiscussion']['discussion']['number']
    if log is not None:
        log['id'] = found['id']
    return result, number


def add_comment(api, discussion_id, body):
    """Add `body` as a top-level comment under the discussion; return the comment (id, url)."""
    data = api.query('addDiscussionComment', COMMENT_MUTATION, discussionId=discussion_id,
                     body=body)
    comment = (data.get('addDiscussionComment') or {}).get('comment') or {}
    if not all(isinstance(comment.get(k), str) and re.fullmatch(r'\S+', comment[k])
               for k in ('id', 'url')):
        raise Fail('addDiscussionComment: GitHub GraphQL returned no comment')
    return comment


def trim_history(api, discussion_id, new_id, keep, show_notice, done=None):
    """Keep the newest `keep` own history comments, counting the new one `new_id`; return (how
    many older ones were deleted, whether the oldest became the notice, how many notices were
    deleted, whether the notice was updated). With `show_notice` and a limit, the oldest due one
    becomes the notice when there is none, the oldest notice is updated when its text is out of
    date and any other is deleted; otherwise every notice is deleted. Own means written by the
    token's account. `done` (a dict), when given, holds the same four as 'gone', 'edited',
    'unnoted', 'updated', plus 'kept' (own snapshots left, None before the list), each set as
    its call succeeds, so a failed call leaves what was done so far."""
    done = {} if done is None else done
    done.update(gone=0, edited=False, unnoted=0, updated=False, kept=None)
    comments, after = [], None
    while True:
        data = api.query('comments query', COMMENTS_QUERY, id=discussion_id, after=after)
        connection = (data.get('node') or {}).get('comments')
        if connection is None:
            raise Fail('comments query: GitHub GraphQL returned no discussion comments')
        comments += [c for c in nodes_of(connection)
                     if not c.get('deletedAt') and c.get('viewerDidAuthor') is True]
        after = next_cursor(connection)
        if after is None:
            break
    order = sorted(range(len(comments)), key=lambda i: (comments[i].get('createdAt') or '', i))
    comments = [comments[i] for i in order]
    log = [c for c in comments if (c.get('body') or '').startswith(HISTORY_MARKER)
           and c.get('id') != new_id]
    due = [] if keep is None else log[:max(0, len(log) - (keep - 1))]  # the new one is kept
    notices = [c for c in comments if (c.get('body') or '').startswith(NOTICE_MARKER)]
    wanted = show_notice and keep is not None  # with no limit nothing is deleted: no notice
    edit = wanted and bool(due) and not notices  # the oldest becomes the notice, atop the log
    notice = wanted and NOTICE_MARKER + '\n' + NOTICE.format(
        'one is' if keep == 1 else f'{keep} are')
    done['kept'] = len(log) + 1
    if edit:
        api.query('updateDiscussionComment', EDIT_COMMENT_MUTATION, commentId=due[0]['id'],
                  body=notice)
        done.update(edited=True, kept=done['kept'] - 1)
    for snap, comment in ([(True, c) for c in due[1 if edit else 0:]]
                          + [(False, c) for c in notices[1 if wanted else 0:]]):
        api.query('deleteDiscussionComment', DELETE_COMMENT_MUTATION, id=comment['id'])
        if snap:
            done.update(gone=done['gone'] + 1, kept=done['kept'] - 1)
        else:
            done['unnoted'] += 1
    update = wanted and bool(notices) and not same_body(notices[0].get('body') or '', notice)
    if update:
        api.query('updateDiscussionComment', EDIT_COMMENT_MUTATION, commentId=notices[0]['id'],
                  body=notice)
        done['updated'] = True
    return done['gone'], done['edited'], done['unnoted'], done['updated']


def find_discussion(api, category_id):
    """Lowest-numbered open discussion of the category whose body starts with MARKER."""
    after = None
    while True:
        repository = api.repository('discussions query', DISCUSSIONS_QUERY, categoryId=category_id, after=after)
        connection = repository.get('discussions')
        matches = [d for d in nodes_of(connection)
                   if not d.get('closed') and (d.get('body') or '').startswith(MARKER)]
        if matches:
            return min(matches, key=lambda d: d['number'])
        after = next_cursor(connection)
        if after is None:
            return None


def same_body(current, new):
    """Compare bodies, ignoring CRLF line ends and trailing whitespace."""
    return current.replace('\r\n', '\n').rstrip() == new.replace('\r\n', '\n').rstrip()


def count(n, word, words=None):
    """'1 box', '2 boxes'."""
    return f'{n} {word if n == 1 else words or word + "s"}'


def issue_counts(issues):
    """The `issues:` line: task issues, the other issues they wait on, blocked-by links, and the
    open blockers the token cannot read, when there are any."""
    tasks = {(i['repo'].lower(), i['number']) for i in issues}
    outside = {(b['repo'].lower(), b['number']) for i in issues for b in i['blockedBy']} - tasks
    links = sum(len(i['blockedBy']) for i in issues)
    unread = sum(i.get('unread', 0) for i in issues)
    return (f'issues: {count(len(issues), "task")}, {count(len(outside), "outside issue")}, '
            f'{count(links, "link")}' + (f', {count(unread, "hidden blocker")}' if unread else ''))


def switch(environ, name, default):
    """An on/off input from its variable (`dry-run` is TASK_GRAPH_DRY_RUN): true, false, or empty
    for `default`."""
    variable = 'TASK_GRAPH_' + name.upper().replace('-', '_')
    text = (environ.get(variable) or '').strip()
    if text not in ('', 'true', 'false'):
        raise Fail(f'the {name} input ({variable}) must be true or false, not {json.dumps(text)}')
    return text == 'true' if text else default


def append(environ, variable, text):
    """Add `text` to the file named by `variable` (GITHUB_OUTPUT, GITHUB_STEP_SUMMARY), if set."""
    if environ.get(variable):
        with open(as_path(environ[variable]), 'a', encoding='utf-8', newline='\n') as file:
            file.write(text)


def one_line(text):
    """`text` with each control character and line break shown as its JSON escape (`\\n`,
    `\\u0085`), so text from the settings cannot start a line the runner reads as a command; a
    lone surrogate (a path or key from bytes that are not UTF-8) too, so the line can be printed."""
    return re.sub('[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]',
                  lambda m: json.dumps(m[0])[1:-1], text)


def main(argv=None):
    """Read the settings, fetch, render and write; print a line per stage, then a closing line
    (or the error line), and write the outputs and the run summary when asked."""
    # stderr shows what UTF-8 cannot hold (an argument that is not UTF-8, in argparse's message)
    # as an escape, as Python's own stderr does; stdout stays strict.
    for name, errors in (('stdout', None), ('stderr', 'backslashreplace')):
        stream = getattr(sys, name)
        if hasattr(stream, 'reconfigure'):
            try:  # a detached or closed stream is left as it is
                stream.reconfigure(encoding='utf-8', errors=errors, newline='\n')
            except ValueError:
                pass
            continue
        # Python 3.6: a UTF-8 stream is kept, unless it is the one Python opened on Windows,
        # which writes \n as \r\n. So a second main() keeps the wrapper the first one made.
        encoding = str(getattr(stream, 'encoding', None) or '').lower()
        if encoding in ('utf-8', 'utf8') and (
                os.linesep == '\n' or stream is not getattr(sys, f'__{name}__', None)):
            continue
        try:  # a stream with no usable buffer (none, detached or closed) is left as it is
            wrapper = io.TextIOWrapper(stream.buffer, 'utf-8', errors, newline='\n',
                                       line_buffering=getattr(stream, 'line_buffering', False))
        except (AttributeError, ValueError):
            continue
        setattr(sys, name, wrapper)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-file', metavar='PATH',
                        help='a JSON settings file (env TASK_GRAPH_CONFIG_FILE)')
    parser.add_argument('--config', metavar='JSON',
                        help='inline JSON settings, applied after the file (env TASK_GRAPH_CONFIG)')
    parser.add_argument('--dry-run', action='store_true',
                        help='print the body and change nothing (env TASK_GRAPH_DRY_RUN)')
    args = parser.parse_args([as_text(a) for a in sys.argv[1:]] if argv is None else argv)
    environ, summary, posted = {k: as_text(v) for k, v in os.environ.items()}, False, None
    pick = lambda flag, variable: environ.get(variable) if flag is None else flag
    warnings = []  # set once rendered; a failure after that keeps them in its summary too
    try:
        summary = switch(environ, 'summary', True)
        dry_run = args.dry_run or switch(environ, 'dry-run', False)
        config, sources = load_config(pick(args.config_file, 'TASK_GRAPH_CONFIG_FILE'),
                                      pick(args.config, 'TASK_GRAPH_CONFIG'), environ)
        print(one_line('config: ' + ', '.join(sources)))
        api = Api(environ)
        issues = fetch_issues(api, config['labels']['task'])
        print(issue_counts(issues))
        counts = {'boxes': 0, 'arrows': 0}
        body = render(issues, config, counts)
        print(f'graph: {count(counts["boxes"], "box", "boxes")}, '
              f'{count(counts["arrows"], "arrow")}')
        warnings = [unread_warning(*pair) for pair in counts.get('unread', ())]
        for text in warnings:  # a run annotation on GitHub, as an error's
            print('::warning title=Task graph::' + text if environ.get('GITHUB_ACTIONS') == 'true'
                  else 'warning: ' + text)
        # The summary shows the graph as the discussion does, or the line standing in for it;
        # a discussion.history comment holds the same.
        chart = re.search(r'^```mermaid\n.*?^```$', body, re.S | re.M)
        chart = chart[0] if chart else body.split('\n')[1]
        log = {} if config['discussion']['history'] else None
        if dry_run:
            print(body)
            if log is not None:  # no discussion is read, so whether one would be added is unknown
                print(one_line('history: on, but a run that changes the graph fails: '
                               + counts['comment']) if counts.get('comment') else
                      'history: on, a comment is added when the graph changes')
            done = link = 'Done. Dry run, nothing written.'
            outputs = {'result': 'dry-run', 'changed': 'false', 'discussion-number': '',
                       'discussion-url': ''}
        else:
            result, number = write_discussion(api, config['discussion'], body, log,
                                              counts.get('comment'))
            print(f'discussion: {result} #{number}')
            server = (environ.get('GITHUB_SERVER_URL') or 'https://github.com').rstrip('/')
            url = f'{server}/{api.owner}/{api.name}/discussions/{number}'
            outputs = {'result': result, 'changed': str(result != 'unchanged').lower(),
                       'discussion-number': str(number), 'discussion-url': url}
            if log is not None and 'id' in log:  # after the post, never a graph the post lacks
                posted = url  # written: a failure from here on keeps the outputs and the link
                comment = add_comment(api, log['id'],
                                      f'{HISTORY_MARKER}\n{HISTORY_LINE}\n\n{chart}')
                log['url'], keep = comment['url'], config['discussion']['history_max']
                print(one_line('history: added ' + log['url']))
                show_notice, done = config['discussion']['history_notice'], {}
                try:
                    trim_history(api, log['id'], comment['id'], keep, show_notice, done)
                finally:  # also when a call fails: what was done before it, then the error
                    gone, unnoted = done.get('gone'), done.get('unnoted')
                    if done.get('edited'):  # first, as it is done first (then no notice exists)
                        print('history: turned the oldest comment into the cleanup note')
                    if gone:
                        print(f'history: deleted {count(gone, "older comment")}, '
                              f'{done["kept"]} kept')
                    notes = []
                    if unnoted:  # a second notice while one is wanted, else every notice
                        notes.append(f'removed {count(unnoted, "extra cleanup note")}'
                                     if show_notice and keep is not None else
                                     'removed the cleanup note' if unnoted == 1 else
                                     f'removed {unnoted} cleanup notes')
                    notes += ['updated the cleanup note'] * bool(done.get('updated'))
                    if notes:
                        print('history: ' + ', '.join(notes))
            done, link = f'Done. Task graph: {url}', f'Done. Task graph: [{url}]({url})'
        if log is not None:  # only with discussion.history on: without it, outputs as before
            outputs['history-url'] = log.get('url') or ''
        print(done)
        append(environ, 'GITHUB_OUTPUT', ''.join(f'{k}={v}\n' for k, v in outputs.items()))
        if summary:
            append(environ, 'GITHUB_STEP_SUMMARY', f'{link}\n\n'
                   + ''.join(f'Warning: {text}\n\n' for text in warnings) + f'{chart}\n')
    except Fail as error:
        message = one_line(str(error))
        if environ.get('GITHUB_ACTIONS') == 'true':  # a run annotation, escaped as GitHub asks
            print(f'::error title=Task graph::{message.replace("%", "%25")}')
        print(f'error: {message}', file=sys.stderr)
        if posted:  # the post (and maybe its comment) was written: those outputs are true
            outputs['history-url'] = log.get('url') or ''
            append(environ, 'GITHUB_OUTPUT', ''.join(f'{k}={v}\n' for k, v in outputs.items()))
        if summary:  # a code span, fenced longer than any backtick run, so nothing renders
            fence = '`' * (max(map(len, re.findall('`+', message)), default=0) + 1)
            append(environ, 'GITHUB_STEP_SUMMARY', f'error: {fence} {message} {fence}\n' + (
                f'\nTask graph: [{posted}]({posted})\n' if posted else '')
                   + ''.join(f'\nWarning: {text}\n' for text in warnings))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
