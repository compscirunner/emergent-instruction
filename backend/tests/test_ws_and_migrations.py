from __future__ import annotations

import pytest
from sqlalchemy import inspect
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.db.models import Base
from app.db.session import Database
from app.main import create_app
from tests.conftest import make_settings


def test_migrations_match_models(tmp_path):
    db = Database(f"sqlite:///{tmp_path / 'm.db'}")
    db.migrate()
    tables = set(inspect(db.engine).get_table_names())
    assert set(Base.metadata.tables) <= tables


def test_websocket_auth_and_role_filtering(tmp_path):
    settings = make_settings(tmp_path, run_migrations=True)
    app = create_app(settings)
    with TestClient(app) as client:
        key = client.get("/api/lessons").json()[0]["key"]
        room = client.post("/api/rooms", json={"lesson_key": key}).json()
        st = client.post("/api/join", json={"code": room["code"], "alias": "A"}).json()
        url = f"/ws/rooms/{room['room_id']}"

        with client.websocket_connect(url) as ws:
            ws.send_json({"token": "wrong"})
            try:
                ws.receive_json()
                raise AssertionError("expected close")
            except Exception as exc:  # noqa: BLE001
                assert getattr(exc, "code", None) == 4401

        with (
            client.websocket_connect(url) as inst,
            client.websocket_connect(url) as stu,
        ):
            inst.send_json({"token": room["instructor_token"]})
            assert inst.receive_json()["type"] == "hello"
            stu.send_json({"token": st["token"]})
            assert stu.receive_json() == {"type": "hello", "role": "participant", "revision": 1}
            assert inst.receive_json()["type"] == "progress_changed"  # student connected

            h = {"Authorization": f"Bearer {room['instructor_token']}"}
            client.post(f"/api/rooms/{room['room_id']}/commands", json={"type": "start"}, headers=h)
            assert inst.receive_json()["type"] == "phase_changed"
            assert stu.receive_json()["type"] == "phase_changed"

        with (  # refused before accept
            pytest.raises(WebSocketDisconnect) as exc,
            client.websocket_connect(url, headers={"origin": "http://evil.example"}),
        ):
            pass
        assert exc.value.code == 4403
