from sqlmodel import SQLModel, Field
from typing import Optional, Literal
from datetime import datetime, timezone
from sqlalchemy import DateTime

ContactStatus = Literal["pending", "accepted"]

class ContactInDB(SQLModel, table=True):
    sender_id: str = Field(foreign_key="userindb.id", primary_key=True)
    contact_id: str = Field(foreign_key="userindb.id", primary_key=True)
    status: str = Field(default="pending")
    added_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_type=DateTime(timezone=True)
    )