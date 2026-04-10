from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select, or_
from pydantic import BaseModel
from datetime import datetime

from app.db import get_session
from app.models import UserInDB, ContactInDB
from app.routers.deps import get_current_user


##############----------SCHEMAS-------------############

class PendingContactResponse(BaseModel):
    sender_id: str
    status: str
    added_at: datetime

###########----------------##################


router = APIRouter()


@router.post("/add/{recipient_id}", status_code=200)
async def send_contact_invite(
    recipient_id: str,
    db: AsyncSession = Depends(get_session),
    current_user: UserInDB = Depends(get_current_user),
):
    if recipient_id == current_user.id:
        raise HTTPException(status_code=400, detail="You can't send an invite to yourself")

    recipient = await db.execute(select(UserInDB).where(UserInDB.id == recipient_id))
    if not recipient.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="That user doesn't have an account")

    # Block both directions — A→B and B→A represent the same relationship
    existing = await db.execute(
        select(ContactInDB).where(
            or_(
                (ContactInDB.sender_id == current_user.id) & (ContactInDB.contact_id == recipient_id),
                (ContactInDB.sender_id == recipient_id) & (ContactInDB.contact_id == current_user.id),
            )
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="A contact request already exists between you and this user",
        )

    contact = ContactInDB(sender_id=current_user.id, contact_id=recipient_id)
    db.add(contact)
    await db.commit()
    await db.refresh(contact)

    return {"message": "Contact invite sent"}


@router.patch("/accept/{sender_id}", status_code=200)
async def accept_contact_invite(
    sender_id: str,
    db: AsyncSession = Depends(get_session),
    current_user: UserInDB = Depends(get_current_user),
):
    # Look up the exact row: sender sent to current_user
    result = await db.execute(
        select(ContactInDB).where(
            ContactInDB.sender_id == sender_id,
            ContactInDB.contact_id == current_user.id,
        )
    )
    contact = result.scalar_one_or_none()

    if not contact:
        raise HTTPException(status_code=404, detail="No such contact request was found")

    if contact.status == "accepted":
        raise HTTPException(status_code=400, detail="You are already contacts")

    contact.status = "accepted"
    db.add(contact)
    await db.commit()
    await db.refresh(contact)

    return {"message": "Contact request was accepted"}


@router.get("/pending", response_model=list[PendingContactResponse])
async def get_pending_contacts(
    db: AsyncSession = Depends(get_session),
    current_user: UserInDB = Depends(get_current_user),
):
    result = await db.execute(
        select(ContactInDB).where(
            ContactInDB.contact_id == current_user.id,
            ContactInDB.status == "pending",
        )
    )
    return result.scalars().all()
