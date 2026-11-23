from yaya.core.memory.manager import memory


def test_material_crud_and_retrieve():
    material_id = memory.add_material("灵感", "毕业那年夏天的操场", "校园 毕业")
    rows = memory.list_materials()
    assert any(r["id"] == material_id and r["body"] == "毕业那年夏天的操场" for r in rows)

    recalled = memory.retrieve("毕业 校园")
    assert any(r["id"] == material_id for r in recalled)

    memory.delete_material(material_id)
    assert all(r["id"] != material_id for r in memory.list_materials())


def test_session_roundtrip():
    state = {"a": 1, "task": {"avoid": "x y", "text": "操场"}}
    memory.save_session("test-session-1", state)
    assert memory.load_session("test-session-1") == state


def test_missing_session_returns_none():
    assert memory.load_session("no-such-session") is None
