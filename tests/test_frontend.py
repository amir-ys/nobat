"""The booking frontend is served by the same app as the API."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_root_serves_persian_rtl_booking_page(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'lang="fa" dir="rtl"' in response.text
    assert "رزرو نوبت" in response.text
    assert 'src="/static/js/main.js"' in response.text
    assert 'href="/static/css/base.css"' in response.text
    assert "family=Vazirmatn" in response.text
    assert "display=swap" in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "https://fonts.googleapis.com" in response.headers["content-security-policy"]
    assert "https://fonts.gstatic.com" in response.headers["content-security-policy"]


def test_frontend_assets_are_served(client: TestClient) -> None:
    assets = {
        "/static/css/base.css": "text/css",
        "/static/css/booking.css": "text/css",
        "/static/css/admin.css": "text/css",
        "/static/js/main.js": "javascript",
        "/static/js/booking.js": "javascript",
        "/static/js/admin.js": "javascript",
        "/static/js/api.js": "javascript",
    }

    for path, content_type in assets.items():
        response = client.get(path)
        assert response.status_code == 200, path
        assert content_type in response.headers["content-type"], path
        assert response.headers["cache-control"] == "no-cache"


def test_frontend_uses_same_origin_api_and_session_only_admin_key(
    client: TestClient,
) -> None:
    api_js = client.get("/static/js/api.js").text
    admin_js = client.get("/static/js/admin.js").text
    booking_js = client.get("/static/js/booking.js").text

    assert '"/providers' in api_js
    assert '"/services' in api_js
    assert "`/availability?" in api_js
    assert '"/appointments"' in api_js
    assert "sessionStorage" in admin_js
    assert "localStorage" not in admin_js
    assert "upcomingDates(state.timezone, 14)" in booking_js


def test_frontend_does_not_shadow_api_or_docs(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/providers").status_code == 200
    assert client.get("/services").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/static/does-not-exist.js").status_code == 404
    assert client.get("/does-not-exist").status_code == 404
