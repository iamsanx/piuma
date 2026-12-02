import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def current_interpreter() -> str:
    path = Path(sys.executable)
    if path.name.lower() == "pythonw.exe" and path.with_name("python.exe").is_file():
        path = path.with_name("python.exe")
    return str(path)


def detect_interpreters(project_path: str | Path | None = None) -> list[tuple[str, str]]:
    candidates = []
    if project_path:
        for folder in (".venv", "venv", "env"):
            relative = "Scripts/python.exe" if os.name == "nt" else "bin/python"
            path = Path(project_path) / folder / relative
            if path.is_file():
                candidates.append(str(path))
    candidates.append(current_interpreter())
    for command in ("python", "python3"):
        path = shutil.which(command)
        if path:
            candidates.append(path)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    if os.name == "nt" and shutil.which("py"):
        try:
            result = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=3, creationflags=flags)
            for line in result.stdout.splitlines():
                match = re.search(r"([A-Za-z]:\\.*?\.exe)\s*$", line)
                if match:
                    candidates.append(match[1])
        except (OSError, subprocess.TimeoutExpired):
            pass
    seen = set()
    results = []
    for candidate in candidates:
        path = os.path.abspath(candidate)
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        try:
            version = subprocess.check_output(
                [path, "--version"], stderr=subprocess.STDOUT, text=True,
                timeout=3, creationflags=flags,
            ).strip()
            if version.startswith("Python "):
                results.append((version, path))
        except (OSError, subprocess.SubprocessError):
            continue
    return results
