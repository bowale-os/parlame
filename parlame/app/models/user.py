from sqlmodel import SQLModel, Field
from datetime import datetime, timezone
from sqlalchemy import DateTime
import uuid


# ─────────────────────────────────────────────
# USER
# ─────────────────────────────────────────────

class UserInDB(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    username: str = Field(unique=True)
    password: str
    main_lang: str
    is_online: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_type=DateTime(timezone=True)
    )
