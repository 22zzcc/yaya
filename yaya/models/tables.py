"""SQLModel 表定义。"""
from sqlalchemy import JSON, Column

from sqlmodel import Field, SQLModel


class SessionState(SQLModel, table=True):
    __tablename__ = "sessions"
    id: str = Field(primary_key=True)
    state: dict = Field(default_factory=dict, sa_column=Column(JSON))


class Material(SQLModel, table=True):
    __tablename__ = "materials"
    id: int | None = Field(default=None, primary_key=True)
    kind: str
    body: str
    tags: str
