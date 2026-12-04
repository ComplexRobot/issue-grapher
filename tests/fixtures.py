"""Fixture builders shared by the offline tests and the Mermaid check."""
REPO = 'ComplexRobot/issue-grapher'
OTHER = 'ComplexRobot/Other-Repo.js'


def url(number, repo=REPO):
    return f'https://github.com/{repo}/issues/{number}'


def blocker(number, title='Blocker', state='OPEN', reason=None, repo=REPO):
    return {'number': number, 'title': title, 'url': url(number, repo), 'state': state,
            'stateReason': reason, 'repo': repo}


def issue(number, title='Task', state='OPEN', reason=None, labels=('task',), blockers=()):
    return {'number': number, 'title': title, 'url': url(number), 'state': state,
            'stateReason': reason, 'repo': REPO, 'labels': list(labels),
            'blockedBy': list(blockers)}


TITLES = {2: 'Write design doc', 3: 'Set up CI pipeline', 4: 'Build input parser',
          5: 'Build output exporter', 6: 'Add end-to-end tests', 7: 'Write user guide',
          8: 'Add plugin support', 9: 'Reserve package name on PyPI',
          10: 'Release version 1.0'}
TASKS = (2, 3, 4, 5, 6, 7, 8, 10)
LINKS = [(2, 4), (2, 5), (2, 8), (3, 6), (4, 6), (5, 6), (4, 7), (5, 7), (6, 10), (7, 10),
         (9, 10)]
STEPS = ('2.4 setup', '2.6', '2.7', '2.8', '2.12 gap', '2.12 after', '2.13 final')

# Expected status per issue after each step, from plan.md's sample table.
EXPECTED = {
    '2.4 setup': {2: 'done', 3: 'in_progress', 4: 'done', 5: 'ready', 6: 'blocked',
                  7: 'blocked', 8: 'ready', 9: 'external', 10: 'blocked'},
    '2.6': {2: 'done', 3: 'in_progress', 4: 'done', 5: 'done', 6: 'blocked', 7: 'ready',
            8: 'ready', 9: 'external', 10: 'blocked'},
    '2.7': {2: 'done', 3: 'in_progress', 4: 'done', 5: 'done', 6: 'blocked', 7: 'ready',
            8: 'in_progress', 9: 'external', 10: 'blocked'},
    '2.8': {2: 'done', 3: 'in_progress', 4: 'done', 5: 'done', 6: 'blocked', 7: 'ready',
            9: 'external', 10: 'blocked'},
    '2.13 final': {2: 'done', 3: 'in_progress', 4: 'done', 5: 'done', 6: 'ready',
                   7: 'in_progress', 9: 'external', 10: 'blocked'},
}


def sample(step):
    """The sample set as the fetch step would return it after `step`."""
    upto = STEPS.index(step)
    closed = {2: 'COMPLETED', 4: 'COMPLETED'}
    labels = {n: ['task'] for n in TASKS}
    labels[3].append('in-progress')
    links = list(LINKS)
    if upto >= 1:
        closed[5] = 'COMPLETED'
    if upto >= 2:
        labels[8].append('in-progress')
    if upto >= 3:
        closed[8] = 'NOT_PLANNED'
    if upto in (4, 6):
        links.remove((3, 6))
    if upto >= 6:
        labels[7].append('in-progress')

    def state(n):
        return ('CLOSED', closed[n]) if n in closed else ('OPEN', None)

    return [issue(n, TITLES[n], *state(n), labels=labels[n],
                  blockers=[blocker(b, TITLES[b], *state(b)) for b, t in links if t == n])
            for n in TASKS]


HOSTILE = {
    11: 'Say "hello" to [the] parser',
    12: 'Issue #12 refs #3 and see #5; then stop',
    13: 'Make <b>bold</b> &amp; <script>alert(1)</script> safe',
    14: 'Use `code` and \\ backslash | pipe',
    15: 'Icon fa:fa-car and fab:fa-github at 100%',
    16: 'Ping @octocat and @ComplexRobot/team now',
    17: 'Line one\nline two\r\nline three\ttab',
    18: 'Brackets ] [ ) ( *stars* _under_ ~strike~ $x$ end',
    19: '"[#`<b>&amp;fa:fa-car see #5; @all]"',
    20: 'Math $$E=mc^2$$ stays text',
    21: 'Restyle: http://example.com/#top',
    22: '`code` first, **then** bold',
    23: 'Ends in a backslash \\',
}


# More titles that try to start Markdown blocks, close the folded section or make links,
# emoji or mentions in the tables under the chart.
MARKDOWN_HOSTILE = {
    24: '# Heading',
    25: '> quote',
    26: '- item',
    27: '1. item',
    28: 'Close </details></td></table> here',
    29: 'See www.example.com, WWW.Example.com and https://example.com/x',
    30: 'Mail x@example.com about owner/repo#5 and #6',
    31: 'Party :tada: and :+1: now',
    32: '<https://example.com> and <!-- note --> and &#35;5',
    33: '| a | b |',
    34: '[text](https://example.com) and ![img](x.png)',
}


def markdown_hostile():
    """Tasks of every list status with every hostile title, and hostile blockers."""
    items = hostile() + [issue(n, t) for n, t in MARKDOWN_HOSTILE.items()]
    items[-1]['state'], items[-1]['stateReason'] = 'CLOSED', 'COMPLETED'
    items[-2]['labels'].append('in-progress')
    return items


# Titles that try to start Markdown inside a Markdown-string label (show_status on).
STATUS_HOSTILE = {
    60: '1) item', 61: '+ item', 62: '**Bold** first', 63: 'Trailing spaces  ',
    64: 'Wait for it\u2026', 65: '$$x$$ math', 66: 'Icon fa:fa-car', 67: '<b>bold</b> tag',
    68: 'Amp &amp; entity', 69: 'Hi @user there', 70: 'Ends in backslash\\', 71: '* star',
    72: '---', 73: '_under_ ~~strike~~', 74: '[link](x) {c}', 75: '1.5 is a number',
}


def all_hostile():
    """Every hostile title of the three sets, in every status, with hostile blockers."""
    return markdown_hostile() + [issue(n, t) for n, t in STATUS_HOSTILE.items()]


def hostile():
    """Tasks with titles that try to break Mermaid labels and Markdown links."""
    items = [issue(n, t) for n, t in HOSTILE.items()]
    items[1]['blockedBy'] = [blocker(11, HOSTILE[11]), blocker(16, HOSTILE[16])]
    items[0]['blockedBy'] = [blocker(40, 'External <i>@ext</i> [x]|y', repo=OTHER)]
    return items


def mixed():
    """Every status, a hidden task, external blockers in this and another repo."""
    return [
        issue(1, 'Done task', 'CLOSED', 'COMPLETED'),
        issue(2, 'Done without reason', 'CLOSED', None, labels=('task', 'in-progress')),
        issue(3, 'Dropped task', 'CLOSED', 'NOT_PLANNED'),
        issue(4, 'Duplicate task', 'CLOSED', 'DUPLICATE'),
        issue(5, 'Busy task', labels=('task', 'in-progress'), blockers=[blocker(20, 'Open ext')]),
        issue(6, 'Ready task'),
        issue(7, 'Unblocked by drop', blockers=[blocker(3, 'Dropped task', 'CLOSED',
                                                        'NOT_PLANNED')]),
        issue(8, 'Blocked by other repo', blockers=[blocker(77, 'Upstream fix', repo=OTHER)]),
        issue(9, 'Blocked by task', blockers=[blocker(6, 'Ready task'),
                                              blocker(1, 'Done task', 'CLOSED', 'COMPLETED')]),
        issue(10, 'After closed external',
              blockers=[blocker(21, 'Closed ext', 'CLOSED', 'COMPLETED'),
                        blocker(22, 'Rejected ext', 'CLOSED', 'NOT_PLANNED')]),
    ]


# Settings that reproduce the output of commit a556828 (before shapes, borders, arrows, fonts).
OLD_COLOURS = {'done': ('lightgreen', 'green', 'darkgreen'),
               'in_progress': ('lemonchiffon', 'darkgoldenrod', 'saddlebrown'),
               'ready': ('lightskyblue', 'mediumblue', 'navy'),
               'blocked': ('lightpink', 'firebrick', 'darkred'),
               'external': ('whitesmoke', 'gray', 'darkslategray')}
LEGACY = {'theme': 'neutral', 'look': 'classic', 'direction': 'LR', 'curve': 'basis', 'font_family': None,
          'font_size': None, 'show_status': False, 'show_numbers': True, 'number_on_own_line': False, 'title_max': 60,
          'styles': {s: {'fill': f, 'border': b, 'text': t, 'shape': 'rectangle',
                         'border_width': None, 'border_style': 'solid', 'bold': False,
                         'italic': False} for s, (f, b, t) in OLD_COLOURS.items()},
          'arrows': {'color': None, 'width': None, 'style': 'solid', 'from_external': 'solid'}}


# The box colours that were the default up to e93c830 (fill, border, text), and as a config
# with the box shape and border width of then (pill, rounded for external, 2px).
E93_PALETTE = {'done': ('darkolivegreen', 'palegreen', 'honeydew'),
               'in_progress': ('saddlebrown', 'goldenrod', 'cornsilk'),
               'ready': ('midnightblue', 'cornflowerblue', 'aliceblue'),
               'blocked': ('maroon', 'lightcoral', 'mistyrose'),
               'external': ('dimgray', 'gainsboro', 'white')}
E93_COLOURS = {'styles': {s: {'fill': f, 'border': b, 'text': t, 'border_width': 2,
                              'shape': 'rounded' if s == 'external' else 'pill'}
                          for s, (f, b, t) in E93_PALETTE.items()}}
# Every box colour null and nothing else in the classDef: no classDef line at all.
ALL_NULL = {'styles': {s: {'fill': None, 'border': None, 'text': None, 'border_width': None,
                           'border_style': 'solid'} for s in E93_PALETTE}}

# The 148 CSS named colours (CSS Color Module Level 4), lowercase.
CSS_COLOURS = '''
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet
brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan
darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen
darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey
darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite
forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue
lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon
lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime
limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple
mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue
mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen
seashell sienna silver skyblue slateblue slategray slategrey snow springgreen steelblue tan teal
thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen
'''.split()
# Accepted colour words that are Mermaid keywords and break the diagram.
RESERVED_COLOURS = ('end', 'default', 'graph', 'subgraph', 'class', 'classDef', 'linkStyle',
                    'interpolate', 'flowchart', 'v', 'call', 'href', 'click')


def readme_sample():
    """The five issues behind the README's sample chart: one of each status."""
    done = blocker(2, TITLES[2], 'CLOSED', 'COMPLETED')
    return [
        issue(2, TITLES[2], 'CLOSED', 'COMPLETED'),
        issue(3, TITLES[3], labels=('task', 'in-progress')),
        issue(4, TITLES[4], blockers=[done]),
        issue(6, TITLES[6], blockers=[blocker(3, TITLES[3]), blocker(4, TITLES[4]),
                                      blocker(9, TITLES[9])]),
    ]
