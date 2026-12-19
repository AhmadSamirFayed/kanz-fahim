#!/usr/bin/env python3
"""Run the whole Kanz Fahim test suite against a built episode folder.

    python3 tests/run_tests.py BUILD_DIR            # everything (~6-8 min)
    python3 tests/run_tests.py BUILD_DIR --quick    # skip the slow ones (~2-3 min)
    python3 tests/run_tests.py BUILD_DIR -k toys    # only tests whose name contains "toys"

Exit code 0 = all passed. A report (report.md + report.json + failure screenshots
+ visual contact sheets for a human look) is written to BUILD_DIR/../test-report/.
Rule: no version is released unless this passes.
"""
import argparse, asyncio, importlib, inspect, json, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ARGS, CHROME, Server, TestFail  # noqa: E402

MODULES = ['test_static', 'test_boot', 'test_speech', 'test_toys', 'test_garden', 'test_games', 'test_robust']


class Ctx:
    def __init__(self, build, report, browser, server):
        self.build, self.report, self.browser, self.server = build, report, browser, server
        self.current = None
        self.notes = []  # warnings that do not fail the run

    def warn(self, msg):
        self.notes.append(msg)


async def run(build, quick, only, report=None):
    report = report or os.path.join(os.path.dirname(os.path.abspath(build)), 'test-report')
    os.makedirs(report, exist_ok=True)
    for f in os.listdir(report):
        try:
            os.remove(os.path.join(report, f))
        except IsADirectoryError:
            pass
    tests = []
    for m in MODULES:
        mod = importlib.import_module(m)
        for t in mod.TESTS:
            name, fn = t[0], t[1]
            opts = t[2] if len(t) > 2 else {}
            if quick and opts.get('slow'):
                continue
            if only and not any(o in name for o in only):
                continue
            tests.append((m, name, fn, opts))
    from playwright.async_api import async_playwright
    server = Server(build)
    results = []
    async with async_playwright() as p:
        kw = {'args': ARGS}
        if CHROME:
            kw['executable_path'] = CHROME
        browser = await p.chromium.launch(**kw)
        ctx = Ctx(os.path.abspath(build), report, browser, server)
        for m, name, fn, opts in tests:
            ctx.current = None
            t0 = time.time(); status, detail = 'PASS', ''
            try:
                r = fn(ctx)
                if inspect.isawaitable(r):
                    await asyncio.wait_for(r, timeout=opts.get('timeout', 180))
                g = ctx.current
                if g is not None:
                    errs = g.real_errors()
                    if errs:
                        raise TestFail('errors in page: ' + ' | '.join(errs[:4]))
            except TestFail as e:
                status, detail = 'FAIL', str(e)
            except asyncio.TimeoutError:
                status, detail = 'FAIL', 'timed out'
            except Exception as e:  # a crash in the test or the game
                status, detail = 'FAIL', 'crash: %r\n%s' % (e, traceback.format_exc(limit=3))
            if status == 'FAIL' and ctx.current is not None:
                try:
                    await ctx.current.pg.screenshot(path=os.path.join(report, 'FAIL_' + name + '.png'))
                except Exception:
                    pass
            if ctx.current is not None:
                await ctx.current.close()
            dt = time.time() - t0
            results.append({'module': m, 'test': name, 'status': status, 'seconds': round(dt, 1), 'detail': detail})
            print(('  ✔ ' if status == 'PASS' else '  ✘ ') + f'{name:42s} {dt:5.1f}s' + ('' if status == 'PASS' else '   ' + detail.splitlines()[0][:160]), flush=True)
        await browser.close()
    server.close()
    fails = [r for r in results if r['status'] == 'FAIL']
    with open(os.path.join(report, 'report.json'), 'w', encoding='utf-8') as f:
        json.dump({'build': build, 'results': results, 'warnings': ctx.notes}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(report, 'report.md'), 'w', encoding='utf-8') as f:
        f.write(f'# Test report\n\n{len(results) - len(fails)}/{len(results)} passed\n\n| test | result | time | detail |\n|---|---|---|---|\n')
        for r in results:
            f.write(f"| {r['test']} | {r['status']} | {r['seconds']}s | {r['detail'].splitlines()[0][:200] if r['detail'] else ''} |\n")
        if ctx.notes:
            f.write('\n## Warnings (do not fail the run)\n\n' + '\n'.join('- ' + n for n in ctx.notes) + '\n')
    print(f'\n{len(results) - len(fails)}/{len(results)} passed' + (f' — {len(fails)} FAILED' if fails else ' — all good'))
    for n in ctx.notes:
        print('  ⚠ ' + n)
    print('report:', os.path.join(report, 'report.md'))
    return 1 if fails else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('build')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('-k', action='append', default=[])
    ap.add_argument('--report', help='where to write the report (default: next to the build folder)')
    a = ap.parse_args()
    sys.exit(asyncio.run(run(a.build, a.quick, a.k, a.report)))
