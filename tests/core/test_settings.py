import os
import subprocess
import sys


def test_base_settings_require_django_secret_key():
    environment = os.environ.copy()
    environment.pop("DJANGO_SECRET_KEY", None)

    result = subprocess.run(
        [sys.executable, "-c", "import config.settings.base"],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
    )

    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY environment variable is required" in result.stderr
