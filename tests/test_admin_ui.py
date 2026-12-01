def test_admin_page(client):
    r = client.get("/admin")
    assert r.status_code == 200
    assert 'src="/static/admin.js"' in r.text
    assert client.get("/static/admin.js").status_code == 200


def test_admin_page_is_public_shell_only(client):
    html = client.get("/admin").text
    for secret in ("Returns and refunds", "GMY-10001", "aisyah@example.com", "scrypt$"):
        assert secret not in html


def test_api_still_protected(client):
    assert client.get("/api/admin/tickets").status_code == 401


def test_api_not_cached(admin):
    assert admin.get("/api/admin/dashboard").headers["cache-control"] == "no-store"
