from __future__ import annotations

import concurrent.futures
import json
import os
import re
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

COMMON_SUBDOMAINS = [
    "www", "mail", "api", "dev", "staging", "beta", "docs", "m", "blog", "shop",
    "cdn", "app", "admin", "portal", "status", "static", "support", "img", "assets", "ftp",
]
DOMAIN_PATTERN = re.compile(r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$")


def is_valid_domain(domain: str) -> bool:
    return bool(DOMAIN_PATTERN.fullmatch(domain))


def resolve_host(host: str) -> str | None:
    try:
        return socket.gethostbyname(host)
    except socket.gaierror:
        return None


def brute_force_subdomains(domain: str) -> set[str]:
    discovered: set[str] = set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(resolve_host, f"{prefix}.{domain}"): f"{prefix}.{domain}"
            for prefix in COMMON_SUBDOMAINS
        }
        for future in concurrent.futures.as_completed(futures):
            host = futures[future]
            if future.result() is not None:
                discovered.add(host)
    return discovered


def fetch_from_crtsh(domain: str) -> set[str]:
    url = f"https://crt.sh/?q=%25.{domain}&output=json"
    with urlopen(url, timeout=12) as response:
        payload = response.read().decode("utf-8")

    discovered: set[str] = set()
    for item in json.loads(payload or "[]"):
        for name in item.get("name_value", "").splitlines():
            cleaned = name.strip().lstrip("*.").lower()
            if cleaned.endswith(f".{domain}") or cleaned == domain:
                discovered.add(cleaned)
    return discovered


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            self._serve_file(TEMPLATES_DIR / "index.html", "text/html; charset=utf-8")
            return
        if self.path == "/static/styles.css":
            self._serve_file(STATIC_DIR / "styles.css", "text/css; charset=utf-8")
            return
        if self.path == "/health":
            self._json_response({"ok": True})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/find-subdomains":
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"

        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            self._json_response({"error": "Invalid JSON payload."}, HTTPStatus.BAD_REQUEST)
            return

        domain = str(payload.get("domain", "")).strip().lower()
        if not is_valid_domain(domain):
            self._json_response({"error": "Please provide a valid domain (e.g. example.com)."}, HTTPStatus.BAD_REQUEST)
            return

        discovered: set[str] = set()
        errors: list[str] = []

        try:
            discovered.update(fetch_from_crtsh(domain))
        except (URLError, TimeoutError, json.JSONDecodeError):
            errors.append("Certificate Transparency lookup is temporarily unavailable.")

        discovered.update(brute_force_subdomains(domain))

        self._json_response(
            {
                "domain": domain,
                "count": len(discovered),
                "subdomains": sorted(discovered),
                "errors": errors,
            }
        )

    def _serve_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json_response(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), AppHandler)
    print(f"Serving on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
