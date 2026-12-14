"""Application that raises HTTP exceptions, to test the error pages."""
import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from wirecloud.commons.middleware import LocaleMiddleware
from wirecloud.commons.plugins import WirecloudCommonsPlugin


@pytest.fixture
async def error_client():
    app = FastAPI()
    WirecloudCommonsPlugin(app)
    app.add_middleware(LocaleMiddleware)

    @app.get("/http-error/{status}")
    async def raise_http_error(status: int):
        raise HTTPException(status, '<img src=x onerror="alert(1)">', headers={"X-Error": "preserved"})

    @app.get("/structured-error")
    async def raise_structured_error():
        raise HTTPException(401, {"error": "invalid_token"}, headers={"WWW-Authenticate": "Bearer"})

    @app.get("/bodyless-error")
    async def raise_bodyless_error():
        raise HTTPException(304, headers={"ETag": '"example"'})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        yield client
