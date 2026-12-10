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

from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints

from wirecloud.platform.iwidget.models import WidgetPermissions, WidgetLayout, WidgetVariables

ScreenSizeKey = Annotated[str, StringConstraints(pattern=r'^\d+$')]


class WidgetLayoutUpdate(BaseModel):          # partial update, every field optional
    x: int | None = Field(default=None, ge=0)
    y: int | None = Field(default=None, ge=0)
    w: int | None = Field(default=None, ge=1)
    h: int | None = Field(default=None, ge=1)
    minimized: bool | None = None
    titlevisible: bool | None = None
    fulldragboard: bool | None = None
    visible: bool | None = None
    dock: str | None = Field(default=None, description="Dock position. Null undocks the widget; omit to keep its current docking.")
    dock_mode: str | None = None
    dock_open: bool | None = None


class WidgetInstanceDataCreate(BaseModel):
    title: str
    widget: str                                 # vendor/name/version
    layouts: dict[ScreenSizeKey, WidgetLayout] = {}
    read_only: bool = False
    permissions: WidgetPermissions = WidgetPermissions()
    variable_values: dict[str, WidgetVariables] | None = None


class WidgetInstanceDataPreference(BaseModel):
    name: str
    secure: bool
    readonly: bool
    hidden: bool
    value: Any


WidgetInstanceDataProperty = WidgetInstanceDataPreference


class WidgetInstanceData(WidgetInstanceDataCreate):   # unchanged apart from removed fields
    id: str = ''
    preferences: dict[str, WidgetInstanceDataPreference] = {}
    properties: dict[str, WidgetInstanceDataProperty] = {}


class WidgetInstanceDataUpdate(BaseModel):
    id: str | None = None
    tab: str | None = None
    title: str | None = None
    widget: str | None = None
    move: bool | None = None                 # viewer "move" permission toggle (unchanged behaviour)
    layouts: dict[ScreenSizeKey, WidgetLayoutUpdate | None] | None = None
