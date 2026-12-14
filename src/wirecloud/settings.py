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

import sys

# The deployment settings module defines the configuration: import all of it
try:
    from settings import *  # noqa: F403
except ImportError:
    # Try adding the project root to the path
    from pathlib import Path
    project_root = Path(__file__).parent.parent.resolve()
    sys.path.insert(0, str(project_root))

    from settings import *  # noqa: F403
