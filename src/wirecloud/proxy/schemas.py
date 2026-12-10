# -*- coding: utf-8 -*-
# Copyright (c) 2026 Future Internet Consulting and Development Solutions S.L.

# This file is part of Wirecloud.

# Wirecloud is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# Wirecloud is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.

# You should have received a copy of the GNU Affero General Public License
# along with Wirecloud.  If not, see <http://www.gnu.org/licenses/>.

from http.cookies import BaseCookie, SimpleCookie
from collections.abc import AsyncGenerator

from pydantic import BaseModel
from fastapi import Request, WebSocket

from wirecloud.commons.auth.schemas import UserAll
from wirecloud.platform.workspace.models import Workspace


class ProxyRequestData(BaseModel, arbitrary_types_allowed=True):
    workspace: Workspace | None = None
    component_type: str | None = None
    component_id: str | None = None
    headers: dict[str, str] = {}
    data: AsyncGenerator[bytes, None] | bytes | None = None
    method: str = "GET"
    url: str | None = None
    original_request: Request | WebSocket | None = None
    cookies: BaseCookie = SimpleCookie()
    user: UserAll | None = None
    is_ws: bool = False