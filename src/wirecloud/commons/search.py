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

from collections.abc import Callable

from elasticsearch import AsyncElasticsearch, BadRequestError, NotFoundError
from elasticsearch.helpers import async_bulk
from fastapi import Request
from pydantic import BaseModel

from wirecloud import settings
from wirecloud.catalogue.search import RESOURCES_INDEX, ResourceOutResponse
from wirecloud.commons.auth.crud import get_all_groups, get_all_users
from wirecloud.commons.auth.models import Group
from wirecloud.commons.auth.schemas import User
from wirecloud.database import DBSession
from wirecloud.platform.search import SearchWorkspaceOutputResponse

es_client = AsyncElasticsearch(hosts=f"{'https' if settings.ELASTICSEARCH['SECURE'] else 'http'}://{settings.ELASTICSEARCH['HOST']}:{settings.ELASTICSEARCH['PORT']}",
                               basic_auth=(settings.ELASTICSEARCH['USER'], settings.ELASTICSEARCH['PASSWORD']))

USERS_INDEX = 'users'
GROUPS_INDEX = 'groups'

USER_CONTENT_FIELDS = ['fullname', 'username']
GROUP_CONTENT_FIELDS = ['name']

USER_MAPPINGS = {
    "settings": {
        "analysis": {
            "analyzer": {
                "ngram_analyzer": {
                    "tokenizer": "ngram_tokenizer",
                    "filter": ["lowercase"]
                },
                "keyword_lowercase": {
                    "tokenizer": "keyword",
                    "filter": ["lowercase"]
                }
            },
            "tokenizer": {
                "ngram_tokenizer": {
                    "type": "ngram",
                    "min_gram": 2,
                    "max_gram": 20,
                    "token_chars": ["letter", "digit"]
                }
            }
        }
    },
    "mappings": {
        "properties": {
            "fullname": {
                "type": "text",
                "analyzer": "ngram_analyzer",
                "search_analyzer": "standard",
                "fields": {
                    "keyword": {"type": "keyword"}
                }
            },
            "username": {
                "type": "text",
                "analyzer": "ngram_analyzer",
                "search_analyzer": "standard",
                "fields": {
                    "keyword": {"type": "keyword"}
                }
            }
        }
    }
}
GROUP_MAPPINGS = {
    "settings": {
        "analysis": {
            "analyzer": {
                "ngram_analyzer": {
                    "tokenizer": "ngram_tokenizer",
                    "filter": ["lowercase"]
                },
                "keyword_lowercase": {
                    "tokenizer": "keyword",
                    "filter": ["lowercase"]
                }
            },
            "tokenizer": {
                "ngram_tokenizer": {
                    "type": "ngram",
                    "min_gram": 2,
                    "max_gram": 20,
                    "token_chars": ["letter", "digit"]
                }
            }
        }
    },
    "mappings": {
        "properties": {
            "name": {
                "type": "text",
                "analyzer": "ngram_analyzer",
                "search_analyzer": "standard",
                "fields": {
                    "keyword": {"type": "keyword"}
                }
            },
            "is_organization": {"type": "boolean"},
            "is_root": {"type": "boolean"}
        }
    }
}

_available_search_engines = None
_available_rebuild_engines = None


class SearchUserOutput(BaseModel):
    id: str = ""
    fullname: str
    username: str
    type: str = "user"


class SearchGroupOutput(BaseModel):
    name: str
    is_organization: bool
    is_root: bool
    type: str


class SearchResponse(BaseModel):
    offset: int
    pagecount: int
    pagelen: int
    pagenum: int
    results: list[SearchUserOutput | SearchGroupOutput | SearchWorkspaceOutputResponse | ResourceOutResponse]
    total: int


def get_available_search_engines() -> dict[str, Callable[[str, int, int, str | None], SearchResponse]]:
    global _available_search_engines

    if _available_search_engines is None:
        from wirecloud.catalogue.search import search_resources
        from wirecloud.platform.search import search_workspaces
        _available_search_engines = {"group": search_groups,
                                     "user": search_users,
                                     "workspace": search_workspaces,
                                     "usergroup": search_user_groups,
                                     "resource": search_resources}

    return _available_search_engines


def get_available_rebuild_engines() -> dict[str, Callable[[DBSession], None]]:
    global _available_rebuild_engines

    if _available_rebuild_engines is None:
        from wirecloud.catalogue.search import rebuild_resource_index
        from wirecloud.platform.search import rebuild_workspace_index
        _available_rebuild_engines = {"group": rebuild_group_index,
                                      "user": rebuild_user_index,
                                      "workspace": rebuild_workspace_index,
                                      "resource": rebuild_resource_index,
                                      "all": rebuild_all_indexes}

    return _available_rebuild_engines


def is_available_search_engine(indexname: str) -> bool:
    return indexname in get_available_search_engines()


def is_available_rebuild_engine(indexname: str) -> bool:
    return indexname in get_available_rebuild_engines()


def get_search_engine(indexname: str) -> Callable[[str, int, int, str | None], SearchResponse] | None:
    return get_available_search_engines().get(indexname)


def get_rebuild_engine(indexname: str) -> Callable[[DBSession], None] | None:
    return get_available_rebuild_engines().get(indexname)


async def calculate_pagination(index: str, body: dict, pagenum: int, max_results: int) -> tuple[int, int, int, int]:
    resp = await es_client.count(index=index, body={"query": body.get("query", {"match_all": {}})})
    total = resp['count']

    pagecount = total // max_results
    if total % max_results != 0:
        pagecount += 1

    pagenum = max(1, pagecount) if pagenum > pagecount else pagenum

    offset = (pagenum - 1) * max_results
    return offset, pagecount, pagenum, total


async def build_search_response(index: str | list[str], body: dict, pagenum: int,
                                max_results: int,
                                clean: Callable[[dict], SearchUserOutput | SearchGroupOutput | SearchWorkspaceOutputResponse | ResourceOutResponse] | Callable[[dict, Request], SearchUserOutput | SearchGroupOutput | SearchWorkspaceOutputResponse | ResourceOutResponse],
                                request: Request | None = None) -> SearchResponse:
    try:
        offset, pagecount, pagenum, total = await calculate_pagination(index=index, body=body, pagenum=pagenum, max_results=max_results)
        resp = await es_client.search(index=index, body=body, from_=offset, size=max_results)
    except NotFoundError:
        # The index does not exist yet (nothing indexed and no rebuild): nothing to find
        return SearchResponse(offset=0, pagecount=0, pagelen=0, pagenum=1, results=[], total=0)

    hits = resp.get("hits", {}).get("hits", [])
    if index == RESOURCES_INDEX:
        results = [clean(hit, request) for hit in hits]
    else:
        results = [clean(hit) for hit in hits]

    total = resp.get("hits", {}).get("total", {}).get("value", len(results))

    return SearchResponse(
        offset=offset,
        pagecount=pagecount,
        pagelen=len(results),
        pagenum=pagenum,
        results=results,
        total=total
    )


def clean_user_out(hit: dict) -> SearchUserOutput:
    source = hit["_source"]
    return SearchUserOutput(
        id=hit["_id"],
        fullname=source["fullname"],
        username=source["username"],
        type="user"
    )


async def search_users(querytext: str, pagenum: int, max_results: int, order_by: tuple[str] | None = None) -> SearchResponse | None:
    body = {}
    if querytext:
        body = {"query": {"multi_match": {"query": querytext, "fields": USER_CONTENT_FIELDS}}}

    if order_by:
        sort_list = []
        for f in order_by:
            field_name = f.lstrip("-")
            if field_name not in SearchUserOutput.model_fields:
                return None

            order = "desc" if f.startswith("-") else "asc"
            sort_list.append({field_name + ".keyword": {"order": order}})

        body["sort"] = sort_list

    return await build_search_response(index=USERS_INDEX, body=body, pagenum=pagenum, max_results=max_results, clean=clean_user_out)


async def add_user_to_index(user: User):
    await es_client.index(index=USERS_INDEX, id=str(user.id), document=SearchUserOutput(
        fullname=f"{user.first_name} {user.last_name}".strip(),
        username=user.username,
        type="user"
    ).model_dump())


async def delete_user_from_index(user: User):
    await es_client.delete(index=USERS_INDEX, id=str(user.id))


async def add_group_to_index(group: Group):
    await es_client.index(index=GROUPS_INDEX, id=str(group.id), document=SearchGroupOutput(
        name=group.name,
        is_organization=group.is_organization,
        is_root=len(group.path) == 1,
        type="organization" if group.is_organization else "group"
    ).model_dump())


async def delete_group_from_index(group: Group):
    await es_client.delete(index=GROUPS_INDEX, id=str(group.id))


def clean_group_out(hit: dict) -> SearchGroupOutput:
    source = hit["_source"]
    is_org = source["is_organization"]
    return SearchGroupOutput(
        name=source["name"],
        is_organization=is_org,
        is_root=source.get("is_root", True),
        type="organization" if is_org else "group"
    )


async def search_groups(querytext: str, pagenum: int, max_results: int, order_by: str | None = None) -> SearchResponse | None:
    body = {}
    if querytext:
        body = {"query": {"multi_match": {"query": querytext, "fields": GROUP_CONTENT_FIELDS}}}

    if order_by:
        sort_list = []
        for f in order_by:
            field_name = f.lstrip("-")
            if field_name not in SearchGroupOutput.model_fields:
                return None

            order = "desc" if f.startswith("-") else "asc"
            sort_list.append({field_name + ".keyword": {"order": order}})

        body["sort"] = sort_list

    return await build_search_response(index=GROUPS_INDEX, body=body, pagenum=pagenum, max_results=max_results, clean=clean_group_out)


async def search_user_groups(querytext: str, pagenum: int, max_results: int, order_by: str | None = None) -> SearchResponse | None:
    body = {}
    if querytext:
        all_fields = USER_CONTENT_FIELDS + GROUP_CONTENT_FIELDS
        body = {"query": {"multi_match": {"query": querytext, "fields": all_fields}}}

    if order_by:
        sort_list = []
        for f in order_by:
            field_name = f.lstrip("-")
            if field_name not in SearchUserOutput.model_fields and field_name not in SearchGroupOutput.model_fields:
                return None

            order = "desc" if f.startswith("-") else "asc"
            sort_list.append({field_name + ".keyword": {"order": order}})

        body["sort"] = sort_list

    return await build_search_response(index=[USERS_INDEX, GROUPS_INDEX], body=body,
                                       pagenum=pagenum, max_results=max_results,
                                       clean=lambda hit: clean_group_out(hit) if hit["_index"] == GROUPS_INDEX else clean_user_out(hit))


async def prepare_index(index: str, mappings: dict, recreate: bool = True) -> bool:
    """Create `index` with its settings and mappings, and return whether it has to be filled.

    With `recreate`, an existing index is deleted first. Without it, an existing index is
    left untouched and False is returned, also when another process creates it first.
    """
    if await es_client.indices.exists(index=index):
        if not recreate:
            return False
        await es_client.indices.delete(index=index)

    try:
        await es_client.indices.create(index=index, body={
            "settings": {"index": {"max_ngram_diff": 18}, "analysis": mappings["settings"]["analysis"]},
            "mappings": mappings["mappings"]})
    except BadRequestError as e:
        if not recreate and e.error == "resource_already_exists_exception":
            return False
        raise

    return True


async def rebuild_user_index(db: DBSession, recreate: bool = True) -> None:
    if not await prepare_index(USERS_INDEX, USER_MAPPINGS, recreate):
        return

    data = await get_all_users(db)
    actions = [{'_index': USERS_INDEX, '_id': str(user.id), '_source': SearchUserOutput(
        fullname=f"{user.first_name} {user.last_name}".strip(),
        username=user.username,
        type="user"
    ).model_dump()} for user in data]
    await async_bulk(es_client, actions)


async def rebuild_group_index(db: DBSession, recreate: bool = True) -> None:
    if not await prepare_index(GROUPS_INDEX, GROUP_MAPPINGS, recreate):
        return

    data = await get_all_groups(db)
    actions = [{'_index': GROUPS_INDEX, '_id': str(group.id), '_source': SearchGroupOutput(
        name=group.name,
        is_organization=group.is_organization,
        is_root=len(group.path) == 1,
        type="organization" if group.is_organization else "group"
    ).model_dump()} for group in data]
    await async_bulk(es_client, actions)


async def rebuild_all_indexes(db: DBSession, recreate: bool = True) -> None:
    from wirecloud.catalogue.search import rebuild_resource_index
    from wirecloud.platform.search import rebuild_workspace_index

    await rebuild_user_index(db, recreate)
    await rebuild_group_index(db, recreate)
    await rebuild_workspace_index(db, recreate)
    await rebuild_resource_index(db, recreate)


async def ensure_search_indexes(db: DBSession) -> None:
    """Create and fill the search indexes that do not exist yet; existing ones are kept.

    Indexing into a missing index makes Elasticsearch create it with dynamic mappings,
    which break the searches (for instance, collapsing on a `text` field).
    """
    await rebuild_all_indexes(db, recreate=False)
