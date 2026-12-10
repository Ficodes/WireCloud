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


from bson import ObjectId

from wirecloud.catalogue.schemas import (CatalogueResourceCreate, CatalogueResource, CatalogueResourceType, CatalogueResourceXHTML)
from wirecloud.catalogue.models import DBCatalogueResource as CatalogueResourceModel
from wirecloud.catalogue.models import XHTML
from wirecloud.commons.auth.models import Group
from wirecloud.commons.auth.schemas import UserAll, User
from wirecloud.commons.utils.template.schemas.macdschemas import (MACD, Vendor, Name, Version)
from wirecloud.database import DBSession, Id, commit


def build_schema_from_resource(resource: CatalogueResourceModel) -> CatalogueResource:
    return CatalogueResource(
        id=resource.id,
        vendor=resource.vendor,
        short_name=resource.short_name,
        version=resource.version,
        type=CatalogueResourceType(resource.type),
        public=resource.public,
        creation_date=resource.creation_date,
        template_uri=resource.template_uri,
        popularity=resource.popularity,
        description=resource.description,
        users=resource.users,
        groups=resource.groups,
    )


async def create_catalogue_resource(db: DBSession, resource: CatalogueResourceCreate) -> CatalogueResource:
    catalogue = CatalogueResourceModel(
        id=ObjectId(),
        vendor=resource.vendor,
        short_name=resource.short_name,
        version=resource.version,
        type=resource.type.value,
        public=resource.public,
        creation_date=resource.creation_date,
        template_uri=resource.template_uri,
        popularity=resource.popularity,
        description=resource.description,
        creator_id=ObjectId(resource.creator.id) if resource.creator is not None else None
    )
    result = await db.client.catalogue_resources.insert_one(catalogue.model_dump(by_alias=True))
    await commit(db)

    if result.inserted_id is None:
        raise ValueError('Resource not created')

    result_schema = build_schema_from_resource(catalogue)
    result_schema.id = result.inserted_id

    return result_schema


async def get_catalogue_resource(db: DBSession, vendor: Vendor, short_name: Name, version: Version, type: CatalogueResourceType | None = None) -> CatalogueResource | None:
    if type is None:
        query = {"vendor": vendor, "short_name": short_name, "version": version}
    else:
        query = {"vendor": vendor, "short_name": short_name, "version": version, "type": type.value}
    result = await db.client.catalogue_resources.find_one(query)

    if result is None:
        return None

    return build_schema_from_resource(CatalogueResourceModel.model_validate(result))


async def get_user_catalogue_resource(db: DBSession, user: User, vendor: Vendor, short_name: Name, version: Version) -> CatalogueResource | None:
    query = {"vendor": vendor, "short_name": short_name, "version": version, "users": {"$in": [ObjectId(user.id)]}}
    result = await db.client.catalogue_resources.find_one(query)

    if result is None:
        return None

    return build_schema_from_resource(CatalogueResourceModel.model_validate(result))


async def get_user_catalogue_resources(db: DBSession, user: User, vendor: Vendor, short_name: Name) -> list[CatalogueResource]:
    query = {"vendor": vendor, "short_name": short_name, "users": {"$in": [ObjectId(user.id)]}}
    results = await db.client.catalogue_resources.find(query).to_list()

    resources = [CatalogueResourceModel.model_validate(resource) for resource in results]
    return [build_schema_from_resource(resource) for resource in resources]


async def get_catalogue_resource_with_xhtml(db: DBSession, vendor: Vendor, short_name: Name, version: Version) -> CatalogueResourceXHTML | None:
    query = {"vendor": vendor, "short_name": short_name, "version": version}
    result = await db.client.catalogue_resources.find_one(query)

    if result is None:
        return None

    return CatalogueResourceXHTML.model_validate(result)


async def get_catalogue_resource_by_id(db: DBSession, resource_id: Id) -> CatalogueResource | None:
    query = {"_id": ObjectId(resource_id)}
    result = await db.client.catalogue_resources.find_one(query)

    if result is None:
        return None

    return build_schema_from_resource(CatalogueResourceModel.model_validate(result))


async def has_resource_user(db: DBSession, resource_id: Id, user_id: Id) -> bool:
    # Checks if the resource is owned by the user (present in CatalogueResource.users)
    query = {"_id": ObjectId(resource_id), "creator_id": ObjectId(user_id)}
    result = await db.client.catalogue_resources.find_one(query)

    return result is not None


async def get_all_catalogue_resource_versions(db: DBSession, vendor: Vendor, short_name: Name) -> list[CatalogueResource]:
    query = {"vendor": vendor, "short_name": short_name}

    resources = [CatalogueResourceModel.model_validate(resource) for resource in
                 await db.client.catalogue_resources.find(query).to_list()]

    return [build_schema_from_resource(resource) for resource in resources]


async def get_catalogue_resource_versions_for_user(db: DBSession, vendor: Vendor | None = None,
                                                   short_name: Name | None = None,
                                                   user: UserAll | None = None) -> list[CatalogueResource]:
    # Gets all public resources and the resources owned by the user or the groups the user belongs to
    base_query = {}
    if vendor is not None:
        base_query["vendor"] = vendor
    if short_name is not None:
        base_query["short_name"] = short_name

    has_global_view = user and user.has_perm("COMPONENT.VIEW")
    if has_global_view:
        query = base_query
    elif user is None:
        query = {**base_query, "public": True}
    else:
        public_resources_query = {**base_query, "public": True}
        user_resources_query = {**base_query, "users": {"$in": [ObjectId(user.id)]}}
        group_resources_query = {**base_query, "groups": {"$in": user.groups}}

        query = {"$or": [public_resources_query, user_resources_query, group_resources_query]}

    result = await db.client.catalogue_resources.find(query).to_list()
    resources = [CatalogueResourceModel.model_validate(resource) for resource in result]

    return [build_schema_from_resource(resource) for resource in resources]


async def get_all_catalogue_resources(db: DBSession) -> list[CatalogueResource]:
    result = await db.client.catalogue_resources.find().to_list()
    resources = [CatalogueResourceModel.model_validate(resource) for resource in result]

    return [build_schema_from_resource(resource) for resource in resources]


async def update_catalogue_resource_description(db: DBSession, resource_id: Id, description: MACD) -> None:
    query = {"_id": ObjectId(resource_id)}
    update = {"$set": {"description": description.model_dump_json()}}
    await db.client.catalogue_resources.update_one(query, update)


async def delete_catalogue_resources(db: DBSession, resource_ids: list[Id]) -> None:
    query = {"_id": {"$in": [ObjectId(rid) for rid in resource_ids]}}
    await db.client.catalogue_resources.delete_many(query)


async def mark_resources_as_not_available(db: DBSession, resources: list[CatalogueResource]) -> None:
    for resource in resources:
        await db.client.catalogue_resources.update_one({"_id": ObjectId(resource.id)}, {"$set": {"template_uri": ""}})


async def change_resource_publicity(db: DBSession, resource: CatalogueResource, public: bool) -> None:
    await db.client.catalogue_resources.update_one({"_id": ObjectId(resource.id)}, {"$set": {"public": public}})


async def install_resource_to_user(db: DBSession, resource: CatalogueResource, user: User) -> bool:
    # Check integrity
    query = {"_id": ObjectId(resource.id), "user_id": ObjectId(user.id)}
    result = await db.client.catalogue_resource_users.find_one(query)
    if result is not None:
        return False
    else:
        await db.client.catalogue_resources.update_one({"_id": ObjectId(resource.id)},
                                                       {"$push": {"users": ObjectId(user.id)}})
        await commit(db)
        return True


async def install_resource_to_group(db: DBSession, resource: CatalogueResource, group: Group) -> bool:
    # Check integrity
    query = {"_id": ObjectId(resource.id), "groups": ObjectId(group.id)}
    result = await db.client.catalogue_resources.find_one(query)
    if result is not None:
        return False
    else:
        await db.client.catalogue_resources.update_one({"_id": ObjectId(resource.id)},
                                                       {"$push": {"groups": ObjectId(group.id)}})
        await commit(db)
        return True


async def uninstall_resource_to_user(db: DBSession, resource: CatalogueResource, user: User) -> bool:
    # Check integrity
    query = {"_id": ObjectId(resource.id), "users": ObjectId(user.id)}
    result = await db.client.catalogue_resources.find_one(query)
    if result is None:
        return False
    else:
        await db.client.catalogue_resources.update_one({"_id": ObjectId(resource.id)},
                                                       {"$pull": {"users": ObjectId(user.id)}})
        await commit(db)
        return True


async def delete_resource_if_not_used(db: DBSession, resource: CatalogueResource) -> bool:
    # Check if the resource is not used by any user or group
    query = {"_id": ObjectId(resource.id), "users": {"$size": 0}, "groups": {"$size": 0}, "public": False}
    result = await db.client.catalogue_resources.find_one(query)

    if result is not None:
        await db.client.catalogue_resources.delete_one({"_id": ObjectId(resource.id)})
        await commit(db)
        return True
    else:
        return False


async def get_catalogue_resources_with_regex(db: DBSession, vendor: Vendor, name: Name, version: Version) -> list[CatalogueResource]:
    query = {
        "$and": [
            {"vendor": vendor},
            {"version": version},
            {
                "$or": [
                    {"short_name": name},
                    {"short_name": {"$regex": f"^{name}@"}}
                ]
            }
        ]
    }

    results = await db.client.catalogue_resources.find(query).to_list()
    resources = [build_schema_from_resource(CatalogueResourceModel.model_validate(resource)) for resource in results]

    return resources


async def save_catalogue_resource_xhtml(db: DBSession, resource_id: Id, xhtml: XHTML) -> None:
    query = {"_id": ObjectId(resource_id)}
    update = {"$set": {"xhtml": xhtml.model_dump()}}
    await db.client.catalogue_resources.update_one(query, update)