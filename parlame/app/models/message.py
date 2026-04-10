from sqlmodel import SQLModel, Field
from sqlalchemy import ForeignKeyConstraint, DateTime
from typing import Literal
from datetime import datetime, timezone
import uuid

InputType = Literal["text", "voice"]


class MessageInDB(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    contact_sender: str 
    contact_receiver: str 
    sender_id: str = Field(foreign_key="userindb.id")
    original_text: str
    translated_text: str
    from_lang: str
    to_lang: str
    input_type: str = Field(default="text")
    sent_at: datetime = Field(
    default_factory=lambda: datetime.now(timezone.utc),
        sa_type=DateTime(timezone=True)
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["contact_sender", "contact_receiver"],
            ["contactindb.sender_id", "contactindb.contact_id"]
        ),
)
