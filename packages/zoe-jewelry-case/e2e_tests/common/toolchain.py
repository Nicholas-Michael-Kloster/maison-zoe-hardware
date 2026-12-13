"""Path-agnostic toolchain discovery for zoe-jewelry-case E2E tests."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
_SITE_PACKAGES_READY = False


def _candidate_site_packages() -> list[Path]:
    """Return candidate site-packages directories discovered without hardcoded user paths."""
    candidates: list[Path] = []
    ver = f"python{sys.version_info.major}.{sys.version_info.minor}"

    extra_sp = os.environ.get("ZJC_EXTRA_SITE_PACKAGES", "")
    for entry in extra_sp.split(os.pathsep):
        if entry:
            candidates.append(Path(entry))

    venv_dirs: list[Path] = []
    for env_key in ("ZJC_VENV_DIR", "VIRTUAL_ENV"):
        val = os.environ.get(env_key, "")
        if val:
            venv_dirs.append(Path(val))

    pw_py = os.environ.get("PLAYWRIGHT_PYTHON", "")
    if pw_py:
        pw_path = Path(pw_py).resolve()
        venv_dirs.append(pw_path.parent.parent)

    pw_exe = shutil.which("playwright")
    if pw_exe:
        venv_dirs.append(Path(pw_exe).resolve().parent.parent)

    home = Path.home()
    for rel in ("security-tools", ".venv", "venv"):
        venv_dirs.append(home / rel)

    seen: set[Path] = set()
    resolved: list[Path] = []
    for base in venv_dirs:
        if not base.exists():
            continue
        direct = base / "lib" / ver / "site-packages"
        if direct.is_dir() and direct not in seen:
            seen.add(direct)
            resolved.append(direct)
        lib_dir = base / "lib"
        if lib_dir.is_dir():
            for sp in sorted(lib_dir.glob("python*/site-packages")):
                if sp.is_dir() and sp not in seen:
                    seen.add(sp)
                    resolved.append(sp)

    for cand in candidates:
        if cand.is_dir() and cand not in seen:
            seen.add(cand)
            resolved.append(cand)

    return resolved


def ensure_extra_site_packages() -> list[str]:
    """Ensure `playwright` and `pptx` are importable if present in local toolchains."""
    global _SITE_PACKAGES_READY
    added: list[str] = []
    need_pw = importlib.util.find_spec("playwright") is None
    need_pptx = importlib.util.find_spec("pptx") is None
    if not (need_pw or need_pptx) and _SITE_PACKAGES_READY:
        return added

    if need_pw or need_pptx:
        for sp in _candidate_site_packages():
            has_pkg = (sp / "playwright").exists() or (sp / "pptx").exists()
            sp_str = str(sp)
            if has_pkg and sp_str not in sys.path:
                sys.path.append(sp_str)
                added.append(sp_str)
    _SITE_PACKAGES_READY = True
    return added


def find_system_python() -> str:
    """Return system python3 executable path suitable for stdlib isolation checks."""
    sys_py = Path("/usr/bin/python3")
    if sys_py.is_file() and os.access(sys_py, os.X_OK):
        return str(sys_py)
    found = shutil.which("python3")
    return found or sys.executable


def resolve_chrome_executable() -> str | None:
    """Locate headless-capable Chrome/Chromium binary without hardcoded home paths."""
    env_bin = os.environ.get("ZJC_CHROME_BIN", "")
    if env_bin and Path(env_bin).is_file():
        return env_bin

    for cmd in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(cmd)
        if found:
            return found

    for candidate in (
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
        Path("/usr/bin/chromium-browser"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def resolve_libreoffice() -> str | None:
    """Locate LibreOffice binary for headless PPTX -> PDF conversion."""
    return shutil.which("libreoffice") or shutil.which("soffice")


def resolve_pdftoppm() -> str | None:
    """Locate pdftoppm binary for PDF -> PNG rasterization."""
    return shutil.which("pdftoppm")


def resolve_git() -> str | None:
    """Locate git CLI."""
    return shutil.which("git")


def resolve_gh() -> str | None:
    """Locate GitHub CLI."""
    return shutil.which("gh")


def sanitize_path_for_report(path: Path | str) -> str:
    """Convert absolute paths to repo-relative or ~-prefixed paths to avoid home leaks."""
    p = Path(path)
    try:
        return str(p.resolve().relative_to(REPO_ROOT.resolve()))
    except Exception:
        pass
    home_str = str(Path.home().resolve())
    p_str = str(p)
    if p_str.startswith(home_str):
        return "~" + p_str[len(home_str):]
    return p_str


def probe_toolchain() -> dict[str, object]:
    """Probe available local tooling and versions with sanitized paths."""
    ensure_extra_site_packages()
    info: dict[str, object] = {
        "python_executable": sanitize_path_for_report(find_system_python()),
        "python_version": sys.version.split()[0],
        "numpy_available": importlib.util.find_spec("numpy") is not None,
        "pil_available": importlib.util.find_spec("PIL") is not None,
        "playwright_available": importlib.util.find_spec("playwright") is not None,
        "pptx_available": importlib.util.find_spec("pptx") is not None,
        "chrome_executable": sanitize_path_for_report(resolve_chrome_executable() or "none"),
        "libreoffice_executable": sanitize_path_for_report(resolve_libreoffice() or "none"),
        "pdftoppm_executable": sanitize_path_for_report(resolve_pdftoppm() or "none"),
        "git_executable": sanitize_path_for_report(resolve_git() or "none"),
        "gh_executable": sanitize_path_for_report(resolve_gh() or "none"),
    }
    for key, cmd in (
        ("libreoffice_version", [resolve_libreoffice() or "", "--version"]),
        ("pdftoppm_version", [resolve_pdftoppm() or "", "-v"]),
        ("git_version", [resolve_git() or "", "--version"]),
    ):
        if cmd[0]:
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                out = (proc.stdout or proc.stderr or "").strip().splitlines()
                info[key] = out[0] if out else f"rc={proc.returncode}"
            except Exception as exc:
                info[key] = f"error:{exc}"
    return info
