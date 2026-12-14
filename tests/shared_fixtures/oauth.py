"""OAuth provider application and client for tests of the OAuth flow and its users."""
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from wirecloud import settings
from wirecloud.commons.auth import routes
from wirecloud.database import get_session
from wirecloud.oauth2provider import service as delegated
from wirecloud.oauth2provider.plugins import OAuth2ProviderPlugin

AUDIENCE = "http://localhost/mcp"
SCOPES = {"wirecloud:read": "Read accessible data", "wirecloud:workspace:write": "Edit workspaces"}


@pytest.fixture
async def oauth_app(monkeypatch, db_session):
    # Authorization state and rate-limit buckets must not leak between tests.
    for collection in ("oauth_attempts", "oauth_clients", "oauth_codes", "oauth_tokens", "oauth_grants", "login_attempts"):
        await db_session.client[collection].delete_many({})
    app = FastAPI()
    OAuth2ProviderPlugin(app)
    app.include_router(routes.base_router)
    delegated.register_resource(app, delegated.OAuthResource(AUDIENCE, SCOPES, "Test resource", ("wirecloud:read",)))

    async def session():
        yield db_session

    app.dependency_overrides[get_session] = session
    monkeypatch.setattr(settings, "OAUTH2_PUBLIC_URL", "http://localhost", raising=False)
    monkeypatch.setattr(settings, "OID_CONNECT_ENABLED", False)
    monkeypatch.setattr(settings, "OAUTH2_DYNAMIC_REGISTRATION", True, raising=False)
    monkeypatch.setattr(settings, "JWT_KEY", "delegated-tests-signing-key-at-least-32-characters")
    return app


@pytest.fixture
async def oauth_client(oauth_app):
    async with AsyncClient(transport=ASGITransport(app=oauth_app), base_url="http://localhost") as client:
        yield client
