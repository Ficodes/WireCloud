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

import os
from copy import deepcopy
from datetime import UTC, datetime
from io import BytesIO

from bson import ObjectId
from fastapi import Request, Response

from wirecloud.catalogue import utils as catalogue
from wirecloud.catalogue.crud import get_catalogue_resource
from wirecloud.catalogue.schemas import CatalogueResource, CatalogueResourceType
from wirecloud.commons.auth.crud import get_all_user_groups, get_user_by_username
from wirecloud.commons.auth.models import Group
from wirecloud.commons.auth.schemas import User, UserAll
from wirecloud.commons.utils.db import save_alternative
from wirecloud.commons.utils.downloader import download_http_content
from wirecloud.commons.utils.template import TemplateParser
from wirecloud.commons.utils.template.schemas.macdschemas import (
    MACDMashupWithParametrization,
    MACType,
)
from wirecloud.commons.utils.urlify import URLify
from wirecloud.commons.utils.wgt import WgtFile
from wirecloud.database import DBSession, Id
from wirecloud.platform.localcatalogue.schemas import MassiveUpdateResponse
from wirecloud.platform.localcatalogue.utils import install_component
from wirecloud.platform.preferences.schemas import WorkspacePreference
from wirecloud.platform.search import delete_workspace_from_index, update_workspace_in_index
from wirecloud.platform.wiring.utils import check_wiring
from wirecloud.platform.workspace.models import Tab, Workspace, WorkspaceAccessPermissions
from wirecloud.platform.workspace.utils import (
    _variable_values_cache_key,
    _workspace_cache_key,
    create_tab,
)
from wirecloud.settings import cache
from wirecloud.translation import gettext as _


async def get_workspace_list(db: DBSession, user: UserAll | None) -> list[Workspace]:
    if user is not None:
        if user.has_perm("WORKSPACE.VIEW"):
            query = {}
        else:
            user_groups = await get_all_user_groups(db, user)

            query = { "$or": [
                {'public': True, 'searchable': True},
                {'users.id': ObjectId(user.id)},
                {'groups.id': {"$in": [group.id for group in user_groups]}},
            ]}
    else:
        query = {"public": True, "searchable": True}
    workspaces = await db.client.workspaces.find(query).to_list()
    results = []
    for workspace in workspaces:
        results.append(Workspace.model_validate(workspace))

    return results


async def create_empty_workspace(db: DBSession, title: str, user: User, allow_renaming: bool = False,
                                 name: str | None = None, translate: bool = True) -> Workspace | None:
    if name is None or name == '':
        name = URLify(title)

    workspace = Workspace(
        _id=Id(),
        title=title,
        name=name,
        creator=Id(user.id),
        users=[WorkspaceAccessPermissions(id=Id(user.id))]
    )
    await create_tab(db, user, _('Tab') if translate else 'Tab', workspace)

    if allow_renaming:
        await save_alternative(db, 'workspaces', 'name', workspace)
    else:
        if await is_a_workspace_with_that_name(db, name, workspace.creator):
            return None
        await insert_workspace(db, workspace)

    return workspace


async def get_workspace_by_id(db: DBSession, workspace_id: Id) -> Workspace | None:
    query = {"_id": ObjectId(workspace_id)}
    workspace = await db.client.workspaces.find_one(query)
    if workspace is None:
        return None

    return Workspace.model_validate(workspace)


async def create_workspace(db: DBSession, request: Request | None, owner: UserAll,
                           mashup: str | WgtFile | Workspace,
                           mashup_user: UserAll | None = None,
                           new_name: str | None = None,
                           new_title: str | None = None, preferences: dict[str, str | WorkspacePreference] | None = None,
                           searchable: bool = True, public: bool = False,
                           allow_renaming: bool = False, dry_run: bool = False) -> Workspace | None:
    if preferences is None:
        preferences = {}
    if isinstance(mashup, str):
        values = mashup.split('/', 3)
        if len(values) != 3:
            raise ValueError(_('Invalid mashup id'))

        (mashup_vendor, mashup_name, mashup_version) = values
        resource = await get_catalogue_resource(db, mashup_vendor, mashup_name, mashup_version)
        if resource is None or not resource.is_available_for(
                mashup_user if mashup_user is not None else owner) or resource.resource_type() != 'mashup':
            raise ValueError(_("Mashup not found %(mashup)s") % {'mashup': mashup})

        base_dir = catalogue.wgt_deployer.get_base_dir(mashup_vendor, mashup_name, mashup_version)
        wgt_file = WgtFile(os.path.join(base_dir, resource.template_uri))
        template = TemplateParser(wgt_file.get_template())

    elif isinstance(mashup, Workspace):
        options = MACDMashupWithParametrization(
            type=MACType.mashup,
            vendor='api',
            name=mashup.name,
            version='1.0',
            title=mashup.title if mashup.title is not None and mashup.title.strip() != "" else mashup.name,
            description='Temporal mashup for the workspace copy operation',
            email='a@example.com'
        )
        from wirecloud.platform.workspace.mashupTemplateGenerator import (
            build_json_template_from_workspace,
        )
        parser = await build_json_template_from_workspace(db, request, options, mashup)

        template = TemplateParser(parser.model_dump())

    else:
        wgt = mashup if isinstance(mashup, WgtFile) else WgtFile(mashup)
        template = TemplateParser(wgt.get_template())

        resource_info = template.get_resource_processed_info(process_urls=False)
        if resource_info.type != MACType.mashup:
            raise ValueError("WgtFile is not a mashup")

        for embedded_resource in resource_info.embedded:
            if embedded_resource.src.startswith(('http://', 'https://')):
                resource_file = await download_http_content(embedded_resource.src)
            else:
                resource_file = BytesIO(wgt.read(embedded_resource.src))

            extra_resource_contents = WgtFile(resource_file)
            await install_component(db, extra_resource_contents, executor_user=owner, users=[owner])

    from wirecloud.platform.workspace.mashupTemplateParser import (
        build_workspace_from_template,
        check_mashup_dependencies,
    )
    await check_mashup_dependencies(db, template, mashup_user if mashup_user is not None else owner)

    if dry_run:
        if (new_name is None or new_name.strip() == '') and (new_title is None or new_title.strip() == ''):
            processed_info = template.get_resource_processed_info(process_urls=False)
            new_name = processed_info.name
            new_title = processed_info.title
        elif new_title is None or new_title.strip() == '':
            new_title = new_name
        elif new_name is None or new_name.strip() == '':
            new_name = URLify(new_title)

        if not allow_renaming and await is_a_workspace_with_that_name(db, new_name, owner.id):
            return None

        return Workspace(
            _id=Id(),
            name=new_name,
            title=new_title,
            creator=owner.id,
            public=public,
            searchable=searchable,
            users=[WorkspaceAccessPermissions(id=owner.id)],
        )

    workspace = await build_workspace_from_template(db, request, template, owner, allow_renaming=allow_renaming,
                                                    new_name=new_name, new_title=new_title,
                                                    searchable=searchable, public=public, resource_owner=mashup_user)
    if workspace is None:
        return None

    if len(preferences) > 0:
        from wirecloud.platform.preferences.crud import update_workspace_preferences
        await update_workspace_preferences(db, owner, workspace, preferences, invalidate_cache=False)

    return workspace


async def get_workspace_description(db: DBSession, workspace: Workspace) -> str:
    query = {"_id": ObjectId(workspace.id)}
    workspaces = [Workspace.model_validate(workspace) for workspace in
                  await db.client.workspaces.find(query).to_list()]

    resources = []
    for workspace in workspaces:
        for tab in workspace.tabs.values():
            for widget in tab.widgets.values():
                resources.append(widget)

    description = 'Wirecloud Mashup composed of: '
    for resource in resources:
        description += resource.title + ', '

    return description[:-2]


async def clear_workspace_users(db: DBSession, workspace: Workspace) -> None:
    query = {"_id": ObjectId(workspace.id)}
    await db.client.workspaces.update_one(query, {"$set": {"users": []}})


async def clear_workspace_groups(db: DBSession, workspace: Workspace) -> None:
    query = {"_id": ObjectId(workspace.id)}
    await db.client.workspaces.update_one(query, {"$set": {"groups": []}})


async def add_group_to_workspace(db: DBSession, workspace: Workspace, group: Group) -> None:
    query = {"_id": ObjectId(workspace.id)}
    await db.client.workspaces.update_one(query, {"$push": {"groups": ObjectId(group.id)}})


async def add_user_to_workspace(db: DBSession, workspace: Workspace, user: User) -> None:
    query = {"_id": ObjectId(workspace.id)}
    await db.client.workspaces.update_one(query, {"$push": {"users": ObjectId(user.id)}})


async def insert_workspace(db: DBSession, workspace: Workspace) -> None:
    data = workspace.model_dump(by_alias=True)

    await db.client.workspaces.insert_one(data)


async def change_workspace(db: DBSession, workspace: Workspace, user: User | None) -> None:
    from wirecloud.platform.workspace.concurrency import check_write, conditional_query
    await cache.delete(_workspace_cache_key(workspace, user))
    await cache.delete(_variable_values_cache_key(workspace, user))

    timestamp = datetime.now(UTC)
    timestamp = timestamp.replace(microsecond=timestamp.microsecond // 1000 * 1000)
    if workspace.last_modified is not None:
        from datetime import timedelta
        previous = workspace.last_modified.replace(tzinfo=UTC)
        timestamp = max(timestamp, previous.replace(microsecond=previous.microsecond // 1000 * 1000) + timedelta(milliseconds=1))
    workspace.last_modified = timestamp
    query = conditional_query(workspace.id, {"_id": ObjectId(workspace.id)})

    data = workspace.model_dump(by_alias=True)

    result = await db.client.workspaces.replace_one(query, data)
    check_write(workspace.id, result, workspace.last_modified)
    await update_workspace_in_index(db, workspace)


async def get_workspace_by_username_and_name(db: DBSession, creator_username: str, name: str) -> Workspace | None:
    creator = await get_user_by_username(db, creator_username)
    if creator is None:
        return None
    query = {"creator": ObjectId(creator.id), "name": name}
    workspace = await db.client.workspaces.find_one(query)
    if workspace is None:
        return None

    return Workspace.model_validate(workspace)


async def is_a_workspace_with_that_name(db: DBSession, name: str, creator_id: Id) -> bool:
    query = {"name": name, "creator": creator_id}
    workspace = await db.client.workspaces.find_one(query)
    return workspace is not None


async def delete_workspace(db: DBSession, workspace: Workspace) -> None:
    from wirecloud.platform.workspace.concurrency import check_write, conditional_query
    query = conditional_query(workspace.id, {"_id": ObjectId(workspace.id)})
    result = await db.client.workspaces.delete_one(query)
    check_write(workspace.id, result, deleted=True)
    await delete_workspace_from_index(workspace)


async def change_tab(db: DBSession, user: User, workspace: Workspace, tab: Tab, save_workspace: bool = True) -> None:
    workspace.tabs[tab.id] = tab

    if save_workspace:
        await change_workspace(db, workspace, user)


async def set_visible_tab(db: DBSession, user: User, workspace: Workspace, tab: Tab) -> None:
    for visible_tab in workspace.tabs.values():
        visible_tab.visible = False
        await change_tab(db, user, workspace, visible_tab, save_workspace=False)

    tab.visible = True
    await change_tab(db, user, workspace, tab)


async def get_all_workspaces(db: DBSession) -> list[Workspace]:
    workspaces = await db.client.workspaces.find().to_list()
    results = []
    for workspace in workspaces:
        results.append(Workspace.model_validate(workspace))

    return results


async def update_all_workspaces_with_widgets(db: DBSession, user: UserAll, vendor: str, name: str, new_version: str,
                                            new_id: Id) -> MassiveUpdateResponse:
    workspaces = await get_all_workspaces(db)
    new_widget_uri = f"{vendor}/{name}/{new_version}"
    updated_widgets = 0
    updated_workspaces = 0

    for workspace in workspaces:
        changed = False
        if await workspace.is_editable_by(db, user):
            for tab in workspace.tabs.values():
                for widget in tab.widgets.values():
                    if widget.widget_uri.startswith(f"{vendor}/{name}/") and widget.widget_uri != new_widget_uri:
                        widget.widget_uri = new_widget_uri
                        widget.resource = new_id
                        updated_widgets += 1
                        changed = True
        if changed:
            await change_workspace(db, workspace, user)
            updated_workspaces += 1

    return MassiveUpdateResponse(
        resource_type="widget",
        total_workspaces_updated=updated_workspaces,
        total_resources_updated=updated_widgets
    )


async def update_all_workspaces_with_operators(db: DBSession, user: UserAll, request: Request, vendor: str, name: str,
                                               new_version: str) -> Response | MassiveUpdateResponse:
    workspaces = await get_all_workspaces(db)
    new_operator_uri = f"{vendor}/{name}/{new_version}"
    updated_operators = 0
    updated_workspaces = 0

    for workspace in workspaces:
        old_wiring = workspace.wiring_status
        new_wiring = deepcopy(old_wiring)
        changed = False
        if await workspace.is_editable_by(db, user):
            for op in new_wiring.operators.values():
                if op.name.startswith(f"{vendor}/{name}/") and op.name != new_operator_uri:
                    op.name = new_operator_uri
                    changed = True
                    updated_operators += 1

        if not changed:
            continue

        result = await check_wiring(db, request, user, new_wiring, old_wiring, workspace)

        if isinstance(result, Response):
            return result

        workspace.wiring_status = new_wiring
        await change_workspace(db, workspace, user)
        updated_workspaces += 1

    return MassiveUpdateResponse(
        resource_type="operator",
        total_workspaces_updated=updated_workspaces,
        total_resources_updated=updated_operators
    )


async def update_all_workspaces_with_resources(db: DBSession, user: UserAll, request: Request,
                                              resource: CatalogueResource) -> Response | MassiveUpdateResponse:
    vendor = resource.vendor
    name = resource.short_name
    new_version = resource.version

    if resource.type == CatalogueResourceType.widget:
        return await update_all_workspaces_with_widgets(db, user, vendor, name, new_version, resource.id)
    elif resource.type == CatalogueResourceType.operator:
        return await update_all_workspaces_with_operators(db, user, request, vendor, name, new_version)
    else:
        raise ValueError(_('This resource type is not supported for massive updates'))
