import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "static"
UNSAFE_SINKS = re.compile(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function")


def test_store_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert 'src="/widget.js"' in r.text


def test_widget_script(client):
    r = client.get("/widget.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]
    assert "textContent" in r.text


def test_widget_css(client):
    assert client.get("/static/widget.css").status_code == 200


@pytest.mark.parametrize("path", sorted(STATIC.glob("*.js")), ids=lambda p: p.name)
def test_no_unsafe_html_sinks(path):
    assert not UNSAFE_SINKS.search(path.read_text(encoding="utf-8"))


def test_no_inline_scripts():
    for page in STATIC.glob("*.html"):
        html = page.read_text(encoding="utf-8")
        assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), page.name
        assert not re.search(r"<[^>]+\son[a-z]+=", html), page.name  # no inline handlers


def test_csp_header(client):
    csp = client.get("/").headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp


@pytest.mark.parametrize("path", ["/", "/health", "/api/admin/me"])
def test_nosniff_everywhere(client, path):
    assert client.get(path).headers["x-content-type-options"] == "nosniff"


def test_cors_off_by_default(client):
    r = client.options("/api/chat", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_cors_allowed_origin(make_client):
    with make_client(allowed_origins=("https://shop.example",)) as c:
        r = c.post("/api/chat", json={"message": "warranty?"}, headers={"Origin": "https://shop.example"})
        assert r.headers["access-control-allow-origin"] == "https://shop.example"
        assert "access-control-allow-credentials" not in r.headers
