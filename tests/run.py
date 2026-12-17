"""Runs every LookTwice test. Standard library only; needs Python 3.9+ and Google Chrome.

    python3 tests/run.py            static checks, then unit and end-to-end tests in Chrome
    python3 tests/run.py --static   static checks only (no browser)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import static_checks  # noqa: E402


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


if __name__ == '__main__':
    print('== Static checks')
    failed = run_static()
    if '--static' not in sys.argv:
        print('\n== Chrome tests')
        import e2e
        run = e2e.main()
        bad = [x for x in run.results if not x['ok']]
        print('\n%d passed, %d failed' % (len(run.results) - len(bad), len(bad)))
        print('metrics:', json.dumps(run.metrics, indent=2))
        failed += len(bad)
    sys.exit(1 if failed else 0)
