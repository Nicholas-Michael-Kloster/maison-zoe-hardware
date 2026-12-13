"""Playwright headless Chrome harness, ephemeral HTTP server, and zero-CDN gate."""

from __future__ import annotations

import functools
import http.server
import socketserver
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from e2e_tests.common.contract_adapter import E2EContractError
from e2e_tests.common.toolchain import ensure_extra_site_packages, resolve_chrome_executable

FORBIDDEN_PORTS = {8774, 8776}

AUDIO_GUARD_INIT_SCRIPT = """
(() => {
  window.__zjcAudioCalls = [];
  const OrigAC = window.AudioContext || window.webkitAudioContext;
  if (OrigAC) {
    const WrappedAC = function(...args) {
      window.__zjcAudioCalls.push('AudioContext');
      return new OrigAC(...args);
    };
    WrappedAC.prototype = OrigAC.prototype;
    if (window.AudioContext) window.AudioContext = WrappedAC;
    if (window.webkitAudioContext) window.webkitAudioContext = WrappedAC;
  }
  if (window.HTMLMediaElement && window.HTMLMediaElement.prototype) {
    const origPlay = window.HTMLMediaElement.prototype.play;
    window.HTMLMediaElement.prototype.play = function(...args) {
      window.__zjcAudioCalls.push('HTMLMediaElement.play');
      return origPlay.apply(this, args);
    };
  }
})();
"""


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Quiet static file handler with explicit MIME types for .stl/.json/.js/.css."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".stl": "application/octet-stream",
        ".json": "application/json",
        ".js": "application/javascript",
        ".css": "text/css",
        ".html": "text/html",
        ".png": "image/png",
        ".txt": "text/plain",
    }

    def log_message(self, format: str, *args: Any) -> None:
        return


class _ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


class EphemeralStaticServer:
    """Serve a directory on 127.0.0.1:0 (never 8774/8776) for isolated browser tests."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir
        self._server: _ReusableTCPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = 0

    def __enter__(self) -> "EphemeralStaticServer":
        handler = functools.partial(_QuietHandler, directory=str(self.root_dir))
        self._server = _ReusableTCPServer(("127.0.0.1", 0), handler)
        self.port = int(self._server.server_address[1])
        if self.port in FORBIDDEN_PORTS:
            self._server.server_close()
            raise E2EContractError(
                "VALIDATION_ERROR", f"Bound forbidden port {self.port}"
            )
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def url(self, rel_path: str = "index.html") -> str:
        rel = rel_path.lstrip("/")
        return f"http://127.0.0.1:{self.port}/{rel}"

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


def _is_local_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in ("file", "data", "blob"):
        return True
    if parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost", "::1"):
        return True
    return False


def run_playwright_session(
    url: str,
    *,
    viewport: tuple[int, int] = (1440, 900),
    action_fn: Callable[[Any], Any] | None = None,
    block_external: bool = True,
    timeout_ms: int = 15000,
) -> dict[str, Any]:
    """Open URL in headless Chrome via Playwright, gating CDNs, autoplay, and JS errors."""
    ensure_extra_site_packages()
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise E2EContractError("IMPORT_ERROR", f"Playwright unavailable: {exc}") from exc

    chrome_bin = resolve_chrome_executable()
    console_errors: list[str] = []
    console_messages: list[str] = []
    page_errors: list[str] = []
    external_requests: list[str] = []
    failed_local_requests: list[str] = []
    status_code: int | None = None

    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {"headless": True}
        if chrome_bin:
            launch_kwargs["executable_path"] = chrome_bin
        browser = p.chromium.launch(**launch_kwargs)
        try:
            context = browser.new_context(
                viewport={"width": viewport[0], "height": viewport[1]}
            )
            page = context.new_page()
            page.set_default_timeout(timeout_ms)
            page.add_init_script(AUDIO_GUARD_INIT_SCRIPT)

            def on_console(msg: Any) -> None:
                text = f"[{msg.type}] {msg.text}"
                console_messages.append(text)
                if msg.type == "error":
                    console_errors.append(msg.text)

            def on_pageerror(err: Any) -> None:
                page_errors.append(str(err))

            def on_request_failed(req: Any) -> None:
                if _is_local_url(req.url):
                    failed_local_requests.append(f"{req.url} ({req.failure})")

            def handle_route(route: Any) -> None:
                req_url = route.request.url
                if _is_local_url(req_url):
                    route.continue_()
                else:
                    external_requests.append(req_url)
                    if block_external:
                        route.abort()
                    else:
                        route.continue_()

            page.on("console", on_console)
            page.on("pageerror", on_pageerror)
            page.on("requestfailed", on_request_failed)
            page.route("**/*", handle_route)

            wait_until = "load" if url.startswith("file://") else "networkidle"
            response = page.goto(url, wait_until=wait_until)
            if response is not None:
                status_code = response.status

            page.wait_for_timeout(150)
            autoplay_count = page.evaluate(
                "() => document.querySelectorAll('[autoplay]').length"
            )
            audio_calls = page.evaluate("() => window.__zjcAudioCalls || []")
            layout = page.evaluate(
                "() => ({scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})"
            )
            action_result = action_fn(page) if action_fn is not None else None
            context.close()
        finally:
            browser.close()

    return {
        "url": url,
        "status": status_code,
        "console_errors": console_errors,
        "console_messages": console_messages,
        "page_errors": page_errors,
        "external_requests": external_requests,
        "failed_local_requests": failed_local_requests,
        "autoplay_count": int(autoplay_count),
        "audio_calls": list(audio_calls),
        "scroll_width": int(layout["scrollWidth"]),
        "inner_width": int(layout["innerWidth"]),
        "action_result": action_result,
    }


def check_live_http_200(url: str, timeout: float = 10.0) -> tuple[int, str]:
    """Fetch a live URL and return (status_code, content_snippet)."""
    req = urllib.request.Request(url, headers={"User-Agent": "zjc-e2e-verifier/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(4096).decode("utf-8", errors="replace")
            return int(resp.status), body
    except urllib.error.HTTPError as exc:
        return int(exc.code), str(exc)
    except Exception as exc:
        raise E2EContractError(
            "PAGES_UNPUBLISHED", f"Live HTTP check failed for {url}: {exc}"
        ) from exc
