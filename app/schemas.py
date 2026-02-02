from pydantic import BaseModel
from uuid import UUID
from datetime import datetime
from typing import Optional


class TaskCreate(BaseModel):
    payload: str


class TaskResponse(BaseModel):
    task_id: UUID
    status: str


class TaskDetail(BaseModel):
    id: UUID
    payload: str
    status: str
    result: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
