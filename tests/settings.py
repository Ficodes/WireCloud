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

# ---------------------------------------------------------------------------
# Shim: when wirecloud.settings does `from settings import *`, Python finds
# THIS file first (because tests/ is inserted before src/ in sys.path by
# conftest.py).  We simply re-export everything from settings_test so that
# the application uses lightweight test settings instead of the real ones.
# ---------------------------------------------------------------------------
from settings_test import *  # noqa: F403
