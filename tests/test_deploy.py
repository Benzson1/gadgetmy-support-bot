import re
from pathlib import Path

import yaml

from scripts.smoke_test import run_checks

ROOT = Path(__file__).resolve().parent.parent


def client_fetch(client):
    def fetch(method, path, body=None):
        r = client.request(method, path, json=body)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text
    return fetch


def test_blueprint_valid():
    bp = yaml.safe_load((ROOT / "render.yaml").read_text())
    web = bp["services"][0]
    db = bp["databases"][0]
    assert web["type"] == "web" and web["region"] == "singapore" and web["branch"] == "main"
    assert db["plan"] == "free" and db["region"] == "singapore"
    env = {e["key"]: e for e in web["envVars"]}
    assert env["DATABASE_URL"]["fromDatabase"]["name"] == db["name"]
    assert env["COOKIE_SECURE"]["value"] == "true"


def test_no_secrets_in_blueprint():
    env = {e["key"]: e for e in yaml.safe_load((ROOT / "render.yaml").read_text())["services"][0]["envVars"]}
    for key in ("ANTHROPIC_API_KEY", "ADMIN_EMAIL", "ADMIN_PASSWORD"):
        assert env[key] == {"key": key, "sync": False}


def test_smoke_pass(client, capsys):
    assert run_checks(client_fetch(client)) is True
    assert "ALL CHECKS PASSED" in capsys.readouterr().out


def test_smoke_fail_when_admin_open(client):
    real = client_fetch(client)

    def broken(method, path, body=None):
        if path.startswith("/api/admin"):
            return 200, {}
        return real(method, path, body)

    assert run_checks(broken) is False


def test_env_example_complete():
    config = (ROOT / "app" / "config.py").read_text()
    used = set(re.findall(r'os\.getenv\("([A-Z_]+)"', config))
    example = (ROOT / ".env.example").read_text()
    documented = set(re.findall(r"^([A-Z_]+)=", example, re.M))
    assert used and used <= documented


def test_client_ip_uses_rightmost_trusted_hop(make_client):
    with make_client(trusted_proxy_hops=1, chat_rate_limit=2) as c:
        # Attacker rotates a spoofed leftmost value; the proxy-appended IP stays the same.
        codes = [c.post("/api/chat", json={"message": "hi"},
                        headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]
