import pytest
from starlette.requests import Request

from wirecloud.platform import utils


def _request(query_string=b"", headers=None):
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "path": "/",
            "query_string": query_string,
            "headers": headers or [],
        }
    )


def test_get_current_theme_uses_query_when_available(monkeypatch):
    monkeypatch.setattr(utils.settings, "AVAILABLE_THEMES", ("wirecloud.defaulttheme", "other"))
    monkeypatch.setattr(utils.settings, "THEME_ACTIVE", "wirecloud.defaulttheme")

    req = _request(query_string=b"themeactive=other")
    assert utils.get_current_theme(req) == "other"

    req2 = _request(query_string=b"themeactive=missing")
    assert utils.get_current_theme(req2) == "wirecloud.defaulttheme"


@pytest.mark.parametrize(("query", "view"), [
    (b"", "classic"),
    (b"embedded=true", "embedded"),
    (b"embedded=True", "embedded"),
    (b"embedded=false", "classic"),
    (b"mode=embedded", "embedded"),  # earlier form, still accepted
    (b"mode=smartphone", "classic"),
    (b"mode=classic", "classic"),
])
def test_get_current_view(query, view):
    assert utils.get_current_view(_request(query_string=query)) == view
    assert utils.is_embedded(_request(query_string=query)) is (view == "embedded")


def test_get_current_view_does_not_depend_on_user_agent():
    # Issue #8: it used to fail without a User-Agent header and to pick a
    # "smartphone" view for mobile user agents
    mobile = b"Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148"
    assert utils.get_current_view(_request(headers=[(b"user-agent", mobile)])) == "classic"
    assert utils.get_current_view(_request()) == "classic"
