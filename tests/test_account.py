import asyncio
from typing import Dict, List, Optional

import httpx
import pytest

from app.auth import CurrentUser, get_auth_service, get_current_user
from app.main import app
from app.services.chat_store import get_chat_store
from app.services.library_store import get_library_store
from tests.frontend import FRONTEND

MAYA = CurrentUser(id="aaaaaaaa-1111-1111-1111-111111111111", is_anonymous=False)
GUEST = CurrentUser(id="bbbbbbbb-2222-2222-2222-222222222222", is_anonymous=True)
OTHER_ACCOUNT = CurrentUser(id="cccccccc-3333-3333-3333-333333333333", is_anonymous=False)
TOKENS = {"guest-token": GUEST, "maya-token": MAYA, "other-account-token": OTHER_ACCOUNT}


class FakeAuth:
    def __init__(self, fail_delete: bool = False) -> None:
        self.deleted: List[str] = []
        self.fail_delete = fail_delete

    async def verify(self, token: str) -> Optional[CurrentUser]:
        return TOKENS.get(token)

    async def delete_user(self, user_id: str) -> None:
        if self.fail_delete:
            raise ConnectionError("auth down")
        self.deleted.append(user_id)


class FakeStore:
    def __init__(self) -> None:
        self.owners: Dict[str, str] = {"c1": GUEST.id, "c2": GUEST.id, "c3": MAYA.id}

    async def transfer_sessions(self, from_owner: str, to_owner: str) -> int:
        moved = [k for k, v in self.owners.items() if v == from_owner]
        for k in moved:
            self.owners[k] = to_owner
        return len(moved)


class FakeLibrary:
    def __init__(self) -> None:
        self.merges: List[tuple] = []

    async def merge(self, from_owner: str, to_owner: str) -> int:
        self.merges.append((from_owner, to_owner))
        return 3


def request(method: str, path: str, user: CurrentUser, body: Optional[dict] = None, auth: Optional[FakeAuth] = None):
    auth = auth or FakeAuth()
    store = FakeStore()
    store.library = FakeLibrary()
    app.dependency_overrides = {get_current_user: lambda: user, get_auth_service: lambda: auth,
                                get_chat_store: lambda: store, get_library_store: lambda: store.library}

    async def run() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test", headers=FRONTEND) as client:
            return await client.request(method, path, json=body)

    try:
        return asyncio.run(run()), auth, store
    finally:
        app.dependency_overrides = {}


def test_claim_moves_the_guests_chats_and_deletes_the_guest():
    response, auth, store = request("POST", "/api/account/claim", MAYA, {"guest_token": "guest-token"})
    assert response.status_code == 200 and response.json() == {"moved": 2, "library_items": 3}
    assert set(store.owners.values()) == {MAYA.id}
    assert store.library.merges == [(GUEST.id, MAYA.id)]
    assert auth.deleted == [GUEST.id]


def test_claim_when_the_guest_became_the_account_moves_nothing():
    response, auth, store = request("POST", "/api/account/claim", MAYA, {"guest_token": "maya-token"})
    assert response.json() == {"moved": 0, "library_items": 0} and auth.deleted == []


@pytest.mark.parametrize("user, token, status", [
    (GUEST, "guest-token", 403),             # a guest can't claim into a guest
    (MAYA, "expired", 400),                  # guest session no longer valid
    (MAYA, "other-account-token", 400),      # can't take another real account's chats
])
def test_claim_refusals(user, token, status):
    response, auth, store = request("POST", "/api/account/claim", user, {"guest_token": token})
    assert response.status_code == status
    assert auth.deleted == [] and store.owners["c1"] == GUEST.id


def test_claim_still_succeeds_if_deleting_the_guest_fails():
    response, _, store = request("POST", "/api/account/claim", MAYA, {"guest_token": "guest-token"},
                                 auth=FakeAuth(fail_delete=True))
    assert response.json() == {"moved": 2, "library_items": 3} and store.owners["c1"] == MAYA.id


@pytest.mark.parametrize("user", [MAYA, GUEST])
def test_delete_account(user):
    response, auth, _ = request("DELETE", "/api/account", user)
    assert response.status_code == 204 and auth.deleted == [user.id]
