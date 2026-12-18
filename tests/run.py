"""Runs every LookTwice test. Standard library only; needs Python 3.9+ and Google Chrome.

    python3 tests/run.py            static checks, then every test in Chrome, then speed
    python3 tests/run.py --static   static checks only (no browser)

The Chrome suites don't depend on each other, so they run side by side, each
with its own Chrome and its own local server. Speed is measured alone.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import static_checks  # noqa: E402

SUITES = [['e2e.py'], ['e2e_amber.py', 'show'], ['e2e_amber.py', 'attack'], ['e2e_amber.py', 'overlay'],
          ['e2e_reliability.py', 'restart'], ['e2e_reliability.py', 'faults'], ['e2e_reliability.py', 'incognito'],
          ['e2e_reliability.py', 'stall'], ['e2e_a11y.py']]


def run_static():
    failed = 0
    for name, fn in static_checks.CHECKS:
        problems = fn()
        print('%s %s' % ('PASS' if not problems else 'FAIL', name))
        for p in problems:
            print('     ' + p)
        failed += bool(problems)
    print('sizes:', json.dumps(static_checks.sizes()))
    return failed


def start(suite):
    return subprocess.Popen([sys.executable, os.path.join(HERE, suite[0])] + suite[1:],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def finish(suite, process):
    out = process.communicate()[0]
    print('\n== %s' % ' '.join(suite))
    print(out.strip(), flush=True)
    lines = out.splitlines()
    passed, failed = (sum(l.startswith(word) for l in lines) for word in ('PASS ', 'FAIL '))
    return passed, failed or int(process.returncode != 0)


if __name__ == '__main__':
    began = time.time()
    print('== Static checks')
    failed = run_static()
    if '--static' not in sys.argv:
        running = [(suite, start(suite)) for suite in SUITES]
        counts = [finish(*item) for item in running]
        counts.append(finish(['speed.py'], start(['speed.py'])))
        print('\nChrome tests: %d passed, %d failed, in %d s' % (*(sum(c) for c in zip(*counts)), time.time() - began))
        failed += sum(c[1] for c in counts)
    sys.exit(1 if failed else 0)
