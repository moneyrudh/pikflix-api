import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.auth import AuthService, CurrentUser, get_auth_service, get_current_user
from app.services.chat_store import ChatStore, get_chat_store
from app.services.library_store import LibraryStore, get_library_store

logger = logging.getLogger(__name__)
router = APIRouter()


class ClaimRequest(BaseModel):
    guest_token: str = Field(min_length=1, description="The access token of the guest session being merged in")


class ClaimResult(BaseModel):
    moved: int                 # chats
    library_items: int = 0     # saved/seen items merged


@router.post("/claim", response_model=ClaimResult)
async def claim_guest_chats(
    body: ClaimRequest,
    user: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
    store: ChatStore = Depends(get_chat_store),
    library: LibraryStore = Depends(get_library_store),
) -> ClaimResult:
    """A guest signed in to an account that already existed: move the guest's chats and library into it and
    delete the guest. (Signing up from a guest, or linking Google to it, keeps the same user, so nothing needs moving.)
    Proof of both sides is required: the account's token in the header, the guest's in the body."""
    if user.is_anonymous:
        raise HTTPException(status_code=403, detail="Sign in to an account first")
    try:
        guest = await auth.verify(body.guest_token)
    except Exception:
        logger.exception("Couldn't verify a guest token")
        raise HTTPException(status_code=503, detail="Sign-in check unavailable, please try again")
    if guest is None:
        raise HTTPException(status_code=400, detail="That guest session has expired")
    if guest.id == user.id:
        return ClaimResult(moved=0)  # the guest became this account: its chats are already here
    if not guest.is_anonymous:
        raise HTTPException(status_code=400, detail="Only a guest's chats can be moved")

    moved = await store.transfer_sessions(guest.id, user.id)
    merged = await library.merge(guest.id, user.id)
    try:
        await auth.delete_user(guest.id)  # nothing left to keep; its chats now belong to the account
    except Exception:
        logger.exception("Moved %d chats but couldn't delete guest %s", moved, guest.id)
    logger.info("Moved %d guest chats and %d library items into account %s", moved, merged, user.id)
    return ClaimResult(moved=moved, library_items=merged)


@router.delete("", status_code=204)
async def delete_account(
    user: CurrentUser = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
) -> Response:
    """Delete the signed-in user and all their chats."""
    await auth.delete_user(user.id)
    logger.info("Deleted account %s", user.id)
    return Response(status_code=204)
