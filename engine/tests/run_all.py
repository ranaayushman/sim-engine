"""Validate every story, then run every engine/tests/test_*.py; exit 1 if anything fails.
usage: python3 engine/tests/run_all.py [tests_dir]"""
import glob, os, subprocess, sys
TESTS = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
steps = [[os.path.join(ENGINE, "tools", "validate.py")]] if len(sys.argv) == 1 else []
steps += [[t] for t in sorted(glob.glob(os.path.join(TESTS, "test_*.py")))]
failed = []
for step in steps:
    r = subprocess.run([sys.executable, *step], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    print(f"{'ok  ' if r.returncode == 0 else 'FAIL'} {os.path.relpath(step[0], ENGINE)}  {last if r.returncode == 0 else ''}")
    if r.returncode:
        failed.append(step[0]); print(r.stdout[-2000:] + r.stderr[-2000:])
print(f"{len(steps) - len(failed)}/{len(steps)} passed")
sys.exit(1 if failed else 0)
