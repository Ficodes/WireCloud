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

from fastapi import Request

from wirecloud import settings


def get_current_theme(request: Request) -> str:
    if "themeactive" in request.query_params and request.query_params["themeactive"] in settings.AVAILABLE_THEMES:
        return request.query_params["themeactive"]

    return settings.THEME_ACTIVE


def is_embedded(request: Request) -> bool:
    """Whether the page was requested to be embedded in another page.

    The documented form is ``?embedded=true``; ``?mode=embedded`` is still
    accepted for compatibility with links created by earlier versions.
    """
    params = request.query_params
    return params.get("embedded", "").lower() == "true" or params.get("mode") == "embedded"


def get_current_view(request: Request) -> str:
    """Name of the platform view (template and bundles) to render."""
    return "embedded" if is_embedded(request) else "classic"
