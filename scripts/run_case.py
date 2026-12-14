"""One-command run of the whole drafting pipeline (prepare -> compose -> finalize).

This is the entry a caller uses when it wants a compliant body without writing
prose itself. When the agent writes its own body, it should call prepare.py,
save the prose to <work>/discussion_agent.md, then call finalize.py.

    python3 scripts/run_case.py --input-dir <case dir with case.json+materials> \
        --work /app/work --out /app/output

Exit codes: 0 audit clean, 2/3 case problems, 4 audit findings, 6 no outline,
7 compose refused.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def step(script, extra):
    cmd = [sys.executable, os.path.join(HERE, script)] + extra
    proc = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)
    return proc.returncode


def main(argv=None):
    ap = argparse.ArgumentParser(description='run prepare + compose + finalize')
    ap.add_argument('--case', default=None)
    ap.add_argument('--input-dir', default=None)
    ap.add_argument('--work', default='/app/work')
    ap.add_argument('--out', default='/app/output')
    args = ap.parse_args(argv)
    os.makedirs(args.work, exist_ok=True)

    common = []
    if args.case:
        common += ['--case', args.case]
    if args.input_dir:
        common += ['--input-dir', args.input_dir]

    rc = step('prepare.py', common + ['--work', args.work, '--out', args.out])
    if rc in (2, 6):
        return rc
    rc = step('compose.py', ['--work', args.work])
    if rc:
        return rc
    rc = step('finalize.py', ['--work', args.work, '--out', args.out])
    return rc


if __name__ == '__main__':
    sys.exit(main())
