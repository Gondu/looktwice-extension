"""Writes extension/data/texts.js, a copy of LookTwice's texts as a script.

    python3 tools/make_texts.py

Run it after changing extension/_locales/en/messages.json. The static checks
fail if the two differ. extension/lib/text.js says why the copy is needed. It
can't import the JSON file itself: then Chrome 159 doesn't restart the
background worker after stopping it.
"""
import json
import os

EXT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'extension')
SOURCE = os.path.join(EXT, '_locales', 'en', 'messages.json')
TARGET = os.path.join(EXT, 'data', 'texts.js')


def build():
    """One text per line: its key, a space, and the text with $1, $2 in place of $NAME$."""
    with open(SOURCE, encoding='utf-8') as f:
        entries = json.load(f)
    lines = []
    for key, entry in entries.items():
        text = entry['message']
        for name, value in entry.get('placeholders', {}).items():
            text = text.replace('$%s$' % name.upper(), value['content'])
        assert '\n' not in text, key
        lines.append('%s %s' % (key, text))
    return ('// Made by tools/make_texts.py from _locales/en/messages.json. Do not edit by hand.\n'
            'export const TEXTS = () => %s;\n' % json.dumps('\n'.join(lines)))


if __name__ == '__main__':
    with open(TARGET, 'w', encoding='utf-8') as f:
        f.write(build())
    print('written:', os.path.relpath(TARGET))
