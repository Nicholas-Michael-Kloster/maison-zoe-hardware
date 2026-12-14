"""Workspace hygiene, path-leak, CDN/autoplay, file-size, and git commit oracle."""

from __future__ import annotations

import re
import subprocess
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from e2e_tests.common.toolchain import resolve_git

HOME_LEAK_RE = re.compile(r"/home/[a-zA-Z0-9._-]+")
MEDIA_RESEARCH_RE = re.compile(r"/media/[a-zA-Z0-9._-]+/research")
FORBIDDEN_PROJECT_RE = re.compile(
    r"(zoe-frontier-os|zoe-creative-6pack|zoe-gentle-arm|zoe-gentle-stride)"
)
FORBIDDEN_PORT_RE = re.compile(r"(?<![0-9.])(?:8774|8776)(?![0-9.])")
EXTERNAL_URL_RE = re.compile(r"https?://[^\s'\"<>)]+", re.IGNORECASE)
PROTO_REL_URL_RE = re.compile(r"""(?:src|href|fetch)\s*(?:=\s*|\(\s*)['"]//[^'"]+""", re.IGNORECASE)
AUTOPLAY_TAG_RE = re.compile(r"<(?:audio|video)\b[^>]*\bautoplay\b", re.IGNORECASE)
ROOT_ABS_ASSET_RE = re.compile(r"""(?:(?:src|href)\s*=\s*|fetch\s*\(\s*)['"]/(?:assets|cad)/""", re.IGNORECASE)

TEXT_SUFFIXES = {
    ".py",
    ".html",
    ".htm",
    ".js",
    ".css",
    ".json",
    ".csv",
    ".txt",
    ".scad",
    ".dxf",
    ".xml",
    ".svg",
}


def find_markdown_files(root: Path) -> list[str]:
    """Return relative paths of stray .md/.markdown files under root (allowing package-root README.md, excluding .git/.pytest_cache)."""
    found: list[str] = []
    for p in root.rglob("*"):
        if ".git" in p.parts or ".pytest_cache" in p.parts:
            continue
        if p.is_file() and p.suffix.lower() in {".md", ".markdown"}:
            rel = str(p.relative_to(root))
            if rel != "README.md":
                found.append(rel)
    return sorted(found)


def count_home_markdown_files() -> int:
    """Count top-level *.md files in current user's home directory."""
    home = Path.home()
    return sum(1 for p in home.iterdir() if p.is_file() and p.suffix.lower() == ".md")


def _iter_repo_files(root: Path, include_e2e: bool = True) -> list[Path]:
    files: list[Path] = []
    for p in root.rglob("*"):
        if ".git" in p.parts or "__pycache__" in p.parts:
            continue
        if not include_e2e and "e2e_tests" in p.parts:
            continue
        if p.is_file():
            files.append(p)
    return sorted(files)


def scan_home_path_leaks(root: Path, include_e2e: bool = True) -> list[str]:
    """Detect current-home or /home/<user> path leaks in text, STL headers, and PPTX XML."""
    home_str = str(Path.home())
    home_bytes = home_str.encode("utf-8", errors="ignore")
    leaks: list[str] = []

    for p in _iter_repo_files(root, include_e2e=include_e2e):
        rel = str(p.relative_to(root))
        suf = p.suffix.lower()
        if suf in TEXT_SUFFIXES:
            txt = p.read_text(encoding="utf-8", errors="replace")
            if home_str in txt or HOME_LEAK_RE.search(txt):
                leaks.append(f"{rel}: home path leak in text")
        elif suf == ".stl":
            hdr = p.read_bytes()[:80]
            if home_bytes in hdr or HOME_LEAK_RE.search(hdr.decode("latin1", errors="ignore")):
                leaks.append(f"{rel}: home path leak in STL header")
        elif suf == ".pptx":
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    for name in zf.namelist():
                        if name.endswith(".xml") or name.endswith(".rels"):
                            xml_txt = zf.read(name).decode("utf-8", errors="replace")
                            if home_str in xml_txt or HOME_LEAK_RE.search(xml_txt):
                                leaks.append(f"{rel}!{name}: home path leak in PPTX")
            except zipfile.BadZipFile:
                leaks.append(f"{rel}: invalid pptx zip")
        else:
            raw = p.read_bytes()
            if home_bytes in raw or HOME_LEAK_RE.search(raw.decode("latin1", errors="ignore")):
                leaks.append(f"{rel}: raw home path bytes")
    return leaks


def scan_forbidden_references(root: Path) -> list[str]:
    """Scan shipped repo artifacts (excluding e2e_tests/ oracle defs) for forbidden paths/ports."""
    hits: list[str] = []
    for p in _iter_repo_files(root, include_e2e=False):
        rel = str(p.relative_to(root))
        if p.suffix.lower() in TEXT_SUFFIXES:
            txt = p.read_text(encoding="utf-8", errors="replace")
            if MEDIA_RESEARCH_RE.search(txt):
                hits.append(f"{rel}: forbidden media research path")
            if FORBIDDEN_PROJECT_RE.search(txt):
                hits.append(f"{rel}: forbidden sibling project reference")
            if FORBIDDEN_PORT_RE.search(txt):
                hits.append(f"{rel}: forbidden port 8774/8776 reference")
    return hits


def scan_file_sizes(root: Path, max_bytes: int = 50_000_000) -> list[tuple[str, int]]:
    """Return list of (rel_path, size) for any file >= max_bytes."""
    oversized: list[tuple[str, int]] = []
    for p in _iter_repo_files(root, include_e2e=True):
        sz = p.stat().st_size
        if sz >= max_bytes:
            oversized.append((str(p.relative_to(root)), sz))
    return oversized


def scan_web_static_cdn_autoplay(root: Path) -> dict[str, list[str]]:
    """Static scan of HTML/CSS/JS shipped files for external URLs, autoplay, and root-abs paths."""
    external_urls: list[str] = []
    autoplay_hits: list[str] = []
    root_abs_hits: list[str] = []

    web_files: list[Path] = []
    for name in ("index.html", "viewer.html"):
        f = root / name
        if f.is_file():
            web_files.append(f)
    assets_dir = root / "assets"
    if assets_dir.is_dir():
        for p in assets_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in {".html", ".css", ".js"}:
                web_files.append(p)

    for p in sorted(web_files):
        rel = str(p.relative_to(root))
        txt = p.read_text(encoding="utf-8", errors="replace")
        for m in EXTERNAL_URL_RE.finditer(txt):
            url = m.group(0)
            parsed = urllib.parse.urlparse(url)
            if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                external_urls.append(f"{rel}: {url}")
        for m in PROTO_REL_URL_RE.finditer(txt):
            external_urls.append(f"{rel}: {m.group(0)}")
        if AUTOPLAY_TAG_RE.search(txt):
            autoplay_hits.append(rel)
        if ROOT_ABS_ASSET_RE.search(txt):
            root_abs_hits.append(rel)

    return {
        "scanned_files": [str(p.relative_to(root)) for p in web_files],
        "external_urls": external_urls,
        "autoplay_hits": autoplay_hits,
        "root_abs_hits": root_abs_hits,
    }


def check_git_hygiene(root: Path) -> dict[str, Any]:
    """Check git commit subjects are single-line and contain zero Co-Authored-By trailers."""
    git_dir = root / ".git"
    if not git_dir.exists():
        return {"has_git": False, "commit_count": 0, "violations": []}

    git_bin = resolve_git()
    if not git_bin:
        return {"has_git": True, "commit_count": 0, "violations": ["git CLI not found"]}

    proc = subprocess.run(
        [git_bin, "-C", str(root), "log", "--format=%H%x1f%B%x1e"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        # Repo initialized but zero commits yet
        return {"has_git": True, "commit_count": 0, "violations": []}

    violations: list[str] = []
    commits = [c for c in proc.stdout.split("\x1e") if c.strip()]
    for raw in commits:
        if "\x1f" not in raw:
            continue
        sha, body = raw.split("\x1f", 1)
        lines = [ln for ln in body.strip().splitlines() if ln.strip()]
        if len(lines) > 1:
            violations.append(f"{sha[:8]}: multi-line commit message ({len(lines)} lines)")
        if "co-authored-by:" in body.lower():
            violations.append(f"{sha[:8]}: contains Co-Authored-By trailer")
    return {"has_git": True, "commit_count": len(commits), "violations": violations}
