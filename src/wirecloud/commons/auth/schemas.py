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

from pydantic import BaseModel, Field, field_serializer
from typing import Any
from enum import Enum
from datetime import datetime

from wirecloud.commons.auth import docs
from wirecloud.database import Id

class Permission(BaseModel):
    codename: str = Field(description=docs.permission_codename_description, min_length=1, max_length=255)


class UserBase(BaseModel):
    username: str = Field(description=docs.user_username_description, min_length=1, max_length=150)


class UserLogin(UserBase):
    password: str = Field(description=docs.user_login_password_description, min_length=1)


class UserDetails(UserBase):
    email: str = Field(description=docs.user_email_description)
    first_name: str = Field(description=docs.user_first_name_description, max_length=30)
    last_name: str = Field(description=docs.user_last_name_description, max_length=150)
    is_superuser: bool = Field(description=docs.user_is_superuser_description)
    is_staff: bool = Field(description=docs.user_is_staff_description)
    is_active: bool = Field(description=docs.user_is_active_description)
    idm_data: dict[str, dict[str, Any | None]] = {} # FIXME Docs?? Why this has docs if it's not returned by the API?

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()


class User(UserDetails):
    id: Id = Field(description=docs.user_id_description)
    date_joined: datetime = Field(description=docs.user_date_joined_description)
    last_login: datetime | None = Field(description=docs.user_last_login_description, default=None)


class UserCreate(UserDetails, UserLogin):
    pass


class UserWithPassword(User, UserLogin):
    pass


class UserAll(User):
    groups: list[Id] = Field(default=[])
    permissions: list[Permission] = Field(default=[], serialization_alias="user_permissions")

    def has_perm(self, codename: str) -> bool:
        for permission in self.permissions:
            if permission.codename == codename:
                return True

            if permission.codename.endswith(".*"):
                prefix = permission.codename[:-2]
                if codename.startswith(prefix + "."):
                    return True

        return False


class OIDCToken(BaseModel):
    refresh: str
    refresh_expiration: int


class Session(BaseModel):
    id: Id
    real_user: str | None = Field(default=None)
    real_fullname: str | None = Field(default=None)
    requires_csrf: bool = Field(default=True)
    token_data: dict = Field(default_factory=dict)


class UserTokenType(str, Enum):
    bearer = 'bearer'


class UserToken(BaseModel):
    access_token: str = Field(description=docs.user_token_token_description)
    token_type: UserTokenType = Field(description=docs.user_token_token_type_description)


class SwitchUserRequest(BaseModel):
    username: str


class UserUpdate(BaseModel):
    username: str
    email: str
    first_name: str
    last_name: str
    is_staff: bool
    is_active: bool
    is_superuser: bool
    permissions: list[str] | None = None


class GroupCreate(BaseModel):
    name: str
    codename: str
    users: list[Id] = []


class GroupUpdate(BaseModel):
    name: str
    codename: str
    permissions: list[str] | None = None
    users: list[Id]

    @field_serializer('users')
    def serialize_users(self, users: list[Id]):
        return [str(user_id) for user_id in users]


OrganizationCreate = GroupCreate


class OrganizationGroupData(BaseModel):
    name: str
    codename: str
    users: list[Id]
    path: list[Id]

    @field_serializer('path')
    def serialize_path(self, path: list[Id]):
        return [str(group_id) for group_id in path]

    @field_serializer('users')
    def serialize_users(self, users: list[Id]):
        return [str(user_id) for user_id in users]


class OrganizationGroupUpdate(BaseModel):
    parent_name: str
