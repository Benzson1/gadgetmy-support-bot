"""Smoke test a running deployment (stdlib only).

Usage: python scripts/smoke_test.py https://your-app.onrender.com
Exit code 0 = all checks passed, 1 = at least one failed.
"""
import json
import sys
import urllib.error
import urllib.request


def http_fetch(base_url: str):
    def fetch(method: str, path: str, body: dict | None = None) -> tuple[int, dict | str]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "User-Agent": "smoke-test"})
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                status, raw = res.status, res.read().decode()
        except urllib.error.HTTPError as err:
            status, raw = err.code, err.read().decode()
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw
    return fetch


def run_checks(fetch) -> bool:
    checks = []

    status, data = fetch("GET", "/health")
    checks.append(("health is ok", status == 200 and isinstance(data, dict) and data.get("status") == "ok",
                   f"{status} {data}"))

    status, data = fetch("POST", "/api/chat", {"message": "What is your return policy?"})
    reply = data.get("reply", "") if isinstance(data, dict) else ""
    checks.append(("chat answers", status == 200 and bool(reply), f"{status} {reply[:80]!r}"))

    status, data = fetch("POST", "/api/chat", {"message": "x" * 1001})
    checks.append(("chat rejects long message (422)", status == 422, str(status)))

    for path in ("/api/admin/me", "/api/admin/dashboard", "/api/admin/tickets"):
        status, _ = fetch("GET", path)
        checks.append((f"{path} needs login (401)", status == 401, str(status)))

    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} - {detail}")
    passed = all(ok for _, ok, _ in checks)
    print("ALL CHECKS PASSED" if passed else "SMOKE TEST FAILED")
    return passed


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python scripts/smoke_test.py <base_url>")
        return 2
    return 0 if run_checks(http_fetch(sys.argv[1])) else 1


if __name__ == "__main__":
    sys.exit(main())
