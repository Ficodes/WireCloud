"""Fixtures for the MCP tests."""
from unittest.mock import AsyncMock

import pytest

from shared_fixtures.oauth import AUDIENCE
from wirecloud import settings
from wirecloud.commons.utils.wgt import WgtDeployer


@pytest.fixture
async def mcp_setup(oauth_app, monkeypatch, db_session, tmp_path):
    oauth_app.state.oauth2_resources.pop(AUDIENCE)
    existing_workspaces = [item["_id"] async for item in db_session.client.workspaces.find({}, {"_id": 1})]
    monkeypatch.setattr(settings, "MCP_PUBLIC_URL", AUDIENCE, raising=False)
    monkeypatch.setattr(settings, "SECRET_KEY", "0123456789abcdef0123456789abcdef")
    await db_session.client.catalogue_resources.delete_many({"vendor": "test"})
    from wirecloud.platform.workspace import utils as workspace_utils
    monkeypatch.setattr(workspace_utils, "SECRET_KEY", "0123456789abcdef0123456789abcdef")
    from wirecloud.catalogue import utils as catalogue_utils
    from wirecloud.commons import search
    from wirecloud.platform.widget import utils as widget_utils
    monkeypatch.setattr(search, "es_client", AsyncMock())
    monkeypatch.setattr(catalogue_utils, "wgt_deployer", WgtDeployer(str(tmp_path / "catalogue")))
    from wirecloud.platform.workspace import routes as workspace_routes
    monkeypatch.setattr(workspace_routes, "wgt_deployer", catalogue_utils.wgt_deployer)
    monkeypatch.setattr(widget_utils, "wgt_deployer", WgtDeployer(str(tmp_path / "widgets")))
    from wirecloud.mcp.plugins import WirecloudMCPPlugin

    plugin = WirecloudMCPPlugin(oauth_app)
    from asgi_lifespan import LifespanManager
    try:
        async with LifespanManager(oauth_app):
            yield oauth_app, plugin
    finally:
        await db_session.client.workspaces.delete_many({"_id": {"$nin": existing_workspaces}})
