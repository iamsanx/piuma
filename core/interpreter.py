import os
import re
import shutil
import subprocess
from pathlib import Path


def detect_interpreters(project_path: str | Path | None = None) -> list[tuple[str, str]]:
    interpreters = set()

    if project_path:
        for folder in (".venv", "venv", "env"):
            relative = (
                "Scripts/python.exe"
                if os.name == "nt"
                else "bin/python"
            )

            path = Path(project_path) / folder / relative

            if path.is_file():
                interpreters.add(str(path))

    for command in ("python", "python3"):
        path = shutil.which(command)

        if path:
            interpreters.add(path)

    if os.name == "nt" and shutil.which("py"):
        try:
            result = subprocess.run(
                ["py", "-0p"],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=subprocess.CREATE_NO_WINDOW
            )

            for line in result.stdout.splitlines():
                match = re.search(
                    r"([A-Za-z]:\\.*?\.exe)\s*$",
                    line
                )

                if match:
                    interpreters.add(match.group(1))

        except (OSError, subprocess.TimeoutExpired):
            pass

    paths = sorted({
        os.path.normcase(os.path.abspath(path))
        for path in interpreters
    })

    results = []

    for path in paths:
        try:
            version = subprocess.check_output(
                [path, "--version"],
                stderr=subprocess.STDOUT,
                text=True,
                timeout=3,
                creationflags=(
                    subprocess.CREATE_NO_WINDOW
                    if os.name == "nt"
                    else 0
                )
            ).strip()

            if version.startswith("Python "):
                results.append((version, path))

        except (OSError, subprocess.SubprocessError):
            continue

    return results