import subprocess
import sys


def test_cli_help_runs():
    result = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "run-once" in result.stdout
    assert "list-recent" in result.stdout
    assert "test-notification" in result.stdout
