from sqlmodel import SQLModel, Field
from datetime import datetime
from typing import Optional

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(index=True)          # UUID string
    app_id: str = Field(index=True)           # brightnote/quizzical/questify
    api_key_hash: str = Field(index=True)     # store HASH, not raw key
    status: str = "active"                    # active/locked
    usage_count: int = 0
    violation_count: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: Optional[datetime] = None
