#!/usr/bin/env python3
"""Release gate: tests first, package only if everything passes.

    python3 tests/release.py BUILD_DIR v21 OUT_DIR

1. runs the FULL test suite (tests/run_tests.py) on BUILD_DIR
2. stops with exit code 1 if anything fails (fix, then run again)
3. if all green: writes OUT_DIR/Kanz-Garden-Episode-<version>.zip and copies the test report next to it
Never overwrites an existing zip (every release is a new copy).
"""
import os, shutil, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    if len(sys.argv) < 4:
        print(__doc__); sys.exit(2)
    build, ver, out = sys.argv[1], sys.argv[2], sys.argv[3]
    report = os.path.join(out, f'test-report-{ver}')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'run_tests.py'), build, '--report', report])
    if r.returncode != 0:
        print(f'\n✘ {ver} NOT released: tests failed. See {report}/report.md'); sys.exit(1)
    os.makedirs(out, exist_ok=True)
    z = os.path.join(out, f'Kanz-Garden-Episode-{ver}.zip')
    if os.path.exists(z):
        print('✘ refusing to overwrite', z); sys.exit(1)
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for d, ds, fs in os.walk(build):
            ds[:] = [x for x in ds if x not in ('tests', 'test-report', '.git', '.github', '__pycache__')]
            for f in fs:
                p = os.path.join(d, f)
                zf.write(p, os.path.relpath(p, build))
    print(f'\n✔ {ver} released: {z}')


if __name__ == '__main__':
    main()
