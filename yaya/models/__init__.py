"""数据库模型与引擎。"""
from sqlmodel import SQLModel, Session as DBSession, create_engine

from yaya.core.config import settings
from yaya.models.tables import Material, SessionState

_connect_args = {"check_same_thread": False} if settings.db_url.startswith("sqlite") else {}
engine = create_engine(settings.db_url, connect_args=_connect_args)


def init_db():
    SQLModel.metadata.create_all(engine)


def session_scope():
    return DBSession(engine)


__all__ = ["Material", "SessionState", "SQLModel", "engine", "init_db", "session_scope"]
