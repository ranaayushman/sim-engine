"""The runner must fail when any test fails, and pass only when all pass.
usage: python3 engine/tests/test_run_all.py"""
import os, subprocess, sys, tempfile
RUNNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_all.py")
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, "test_good.py"), "w").write("print('ok')")
    assert subprocess.run([sys.executable, RUNNER, d], capture_output=True).returncode == 0, "all passing must pass"
    open(os.path.join(d, "test_bad.py"), "w").write("raise SystemExit(1)")
    assert subprocess.run([sys.executable, RUNNER, d], capture_output=True).returncode == 1, "anti: one failing test must fail the run"
print("ok")
