"""记忆管理：短期（会话状态）与长期（个人素材）记忆。"""
import json

from sqlmodel import select

from yaya.core.config import settings
from yaya.models import SessionState, Material, session_scope


class MemoryManager:
    def __init__(self):
        self._client = None

    # ---- 短期记忆：会话状态 ----
    def load_session(self, session_id):
        encoded = self._cache_get(session_id)
        if encoded is not None:
            return json.loads(encoded)
        with session_scope() as db:
            row = db.get(SessionState, session_id)
        return dict(row.state) if row and row.state else None

    def save_session(self, session_id, state):
        encoded = json.dumps(state, ensure_ascii=False)
        with session_scope() as db:
            row = db.get(SessionState, session_id)
            if row is None:
                db.add(SessionState(id=session_id, state=state))
            else:
                row.state = state
            db.commit()
        self._cache_set(session_id, encoded)

    # ---- 长期记忆：个人素材 ----
    def list_materials(self):
        with session_scope() as db:
            rows = db.exec(select(Material).order_by(Material.id.desc())).all()
        return [{"id": r.id, "kind": r.kind, "body": r.body, "tags": r.tags} for r in rows]

    def add_material(self, kind, body, tags):
        with session_scope() as db:
            row = Material(kind=kind, body=body, tags=tags)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row.id

    def delete_material(self, material_id):
        with session_scope() as db:
            row = db.get(Material, material_id)
            if row is not None:
                db.delete(row)
                db.commit()

    def retrieve(self, query):
        ranked = []
        grams = {query[i:i + 2] for i in range(len(query) - 1) if query[i:i + 2].isalnum()}
        for row in self.list_materials():
            score = sum(3 for tag in row["tags"].split() if tag in query)
            score += sum(gram in row["body"] for gram in grams)
            if score:
                ranked.append((score, row))
        ranked.sort(key=lambda pair: -pair[0])
        return [{"id": row["id"], "kind": row["kind"], "body": row["body"][:350]}
                for _, row in ranked[:3]]

    # ---- 可选 Redis 缓存 ----
    def _cache(self):
        if self._client is not None:
            return self._client
        if settings.redis_url:
            import redis
            self._client = redis.Redis.from_url(
                settings.redis_url, socket_timeout=1, socket_connect_timeout=1
            )
        return self._client

    def _cache_get(self, session_id):
        client = self._cache()
        if client is None:
            return None
        from redis.exceptions import RedisError
        try:
            return client.get("yaya:session:" + session_id)
        except RedisError:
            return None

    def _cache_set(self, session_id, encoded):
        client = self._cache()
        if client is None:
            return
        from redis.exceptions import RedisError
        try:
            client.setex("yaya:session:" + session_id, 86400, encoded)
        except RedisError:
            pass


memory = MemoryManager()
