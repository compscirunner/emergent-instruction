"""CR-002 slice 2: model pool configuration, balanced assignment, blind routing, failover.

AC ids refer to emergent-instruction-cr-002.md §16.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.model_pool import (
    ModelEntry,
    PoolConfig,
    balanced_assign,
    permitted_models,
    pseudonyms,
)
from app.providers.base import ProviderError
from app.providers.fake import FakeProvider
from app.services.engine import ASSISTANT_CHANGED, TUTOR_UNAVAILABLE
from app.services.pool import ModelPool, PoolError
from tests.conftest import Classroom, make_settings

# ---------------- pure assignment (AC2-06) ----------------


def entries(*ids: str, **kw) -> list[ModelEntry]:
    return [ModelEntry(id=i, provider="p", **kw) for i in ids]


def everyone(n: int, models: list[str]) -> dict[str, list[str]]:
    return {f"p{i:02d}": list(models) for i in range(n)}


@pytest.mark.parametrize("n", range(1, 31))
def test_equal_weights_differ_by_at_most_one(n):
    models = entries("a", "b", "c")
    people = everyone(n, ["a", "b", "c"])
    got = balanced_assign(models, people, people, seed=f"seed-{n}")
    assert len(got) == n
    counts = Counter(got.values())
    sizes = [counts.get(m, 0) for m in ("a", "b", "c")]
    assert max(sizes) - min(sizes) <= 1


def test_assignment_is_deterministic_and_seed_dependent():
    models = entries("a", "b", "c")
    people = everyone(12, ["a", "b", "c"])
    first = balanced_assign(models, people, people, seed="r1")
    assert balanced_assign(models, people, people, seed="r1") == first
    assert any(balanced_assign(models, people, people, seed=f"r{i}") != first for i in range(2, 6))


def test_weights_and_caps():
    models = [
        ModelEntry(id="big", provider="p", weight=2),
        ModelEntry(id="small", provider="p", weight=1),
        ModelEntry(id="local", provider="p", weight=1, max_participants=2),
    ]
    people = everyone(12, ["big", "small", "local"])
    counts = Counter(balanced_assign(models, people, people, seed="w").values())
    assert counts["local"] == 2  # capped
    assert counts["big"] == 7 and counts["small"] == 3  # the 10 uncapped seats split 2:1


def test_constrained_people_get_their_permitted_models_first():
    models = entries("local", "cloud1", "cloud2")
    people = everyone(9, ["local", "cloud1", "cloud2"])
    for i in range(3):
        people[f"p{i:02d}"] = ["local"]  # local-only privacy choice
    people["p99"] = []  # no permitted model: left unassigned, never forced
    got = balanced_assign(models, people, people, seed="c")
    assert all(got[f"p{i:02d}"] == "local" for i in range(3))
    assert "p99" not in got
    assert Counter(got.values()) == {"local": 3, "cloud1": 3, "cloud2": 3}


@pytest.mark.parametrize("n", [3, 7, 9, 10, 24])
def test_rotation_avoids_repeats_when_feasible(n):
    models = entries("a", "b", "c")
    people = everyone(n, ["a", "b", "c"])
    for k in range(200):  # many seeds: the greedy fill alone left repeats ~1 time in 7
        first = balanced_assign(models, people, people, seed=f"a{k}")
        second = balanced_assign(models, people, people, seed=f"b{k}", previous=first)
        assert all(second[p] != first[p] for p in people), k
        assert Counter(second.values()) == Counter(first.values())
    # Without rotation, history is ignored: same seed, same assignment.
    plain = balanced_assign(models, people, people, seed="b0")
    assert balanced_assign(models, people, people, seed="b0", previous=plain, rotate=False) == plain


def test_pseudonyms_are_stable_per_round():
    assert pseudonyms(["a", "b"], "r1") == pseudonyms(["b", "a"], "r1")
    assert set(pseudonyms(["a", "b"], "r1").values()) <= {
        f"AI {n}" for n in ("Kestrel", "Heron", "Otter", "Lynx", "Wren", "Marten", "Plover", "Ibex")
    }


# ---------------- configuration validation ----------------

GOOD = {
    "providers": [
        {
            "id": "gateway",
            "kind": "openai",
            "base_url": "https://gateway.example/v1",
            "api_key_env": "GATEWAY_KEY",
            "destination": "cloud",
            "disclosure": "Hosted gateway; provider retains prompts 30 days.",
        },
        {"id": "lab", "kind": "fake", "destination": "local", "disclosure": "On the lab server."},
    ],
    "models": [
        {"id": "econ_a", "provider": "gateway", "model": "vendor/model-a"},
        {"id": "local_small", "provider": "lab"},
    ],
}


def bad(**patch) -> dict:
    cfg = json.loads(json.dumps(GOOD))
    for path, value in patch.items():
        section, idx, key = path.split("__")
        cfg[section][int(idx)][key] = value
    return cfg


@pytest.mark.parametrize(
    "cfg, msg",
    [
        (bad(models__1__id="econ_a"), "duplicate model"),
        (bad(models__1__provider="nope"), "unknown provider"),
        (bad(models__0__model=""), "'model' is required"),
        (bad(providers__0__api_key_env="sk-live-123"), "env var NAME"),
        (bad(providers__0__extra_body={"model": "x"}), "may not set 'model'"),
        (bad(providers__0__base_url="file:///etc/passwd"), r"http\(s\) URL"),
        (bad(providers__1__base_url="http://x"), "take no endpoint"),
        ({**GOOD, "allowed_hosts": ["other.example"]}, "not allowed"),
        ({**GOOD, "roles": {"curator": "ghost"}}, "unknown model"),
        ({**GOOD, "surprise": 1}, "Extra inputs"),
    ],
)
def test_invalid_configs_are_rejected(cfg, msg):
    with pytest.raises(ValidationError, match=msg):
        PoolConfig.model_validate(cfg)


def test_valid_config_routes_local_only(tmp_path):
    cfg = PoolConfig.model_validate(GOOD)
    assert permitted_models(cfg, "local") == ["local_small"]
    assert permitted_models(cfg, "any") == ["econ_a", "local_small"]
    settings = make_settings(tmp_path)
    with pytest.raises(PoolError, match="GATEWAY_KEY is not set"):
        ModelPool.build(cfg, settings, env={})
    pool = ModelPool.build(cfg, settings, env={"GATEWAY_KEY": "sk-secret-value"})
    red = json.dumps(pool.redacted())
    assert "sk-secret-value" not in red and "GATEWAY_KEY" not in red
    assert pool.role("curator") == "econ_a" and pool.role("assessor") == "econ_a"


def test_pool_file_loads_from_settings(tmp_path):
    path = tmp_path / "pool.yaml"
    path.write_text(
        "model_pool:\n"
        "  providers:\n"
        "    - {id: lab, kind: fake, destination: local, disclosure: On the lab server.}\n"
        "  models:\n"
        "    - {id: one, provider: lab}\n"
        "    - {id: two, provider: lab}\n"
        "  roles: {curator: two}\n"
    )
    pool = ModelPool.load(make_settings(tmp_path, model_pool_file=path))
    assert pool is not None and not pool.legacy
    assert pool.model_ids == ["one", "two"] and pool.role("assessor") == "two"


# ---------------- integration with three synthetic models ----------------


class Flaky(FakeProvider):
    def __init__(self, label: str) -> None:
        super().__init__(latency=0, label=label)
        self.fail = False
        self.calls = 0

    async def tutor(self, ctx, timeout):
        self.calls += 1
        if self.fail:
            raise ProviderError("down", status="error")
        return await super().tutor(ctx, timeout)


def three_model_pool(tmp_path: Path, **extra) -> ModelPool:
    cfg = PoolConfig.model_validate(
        {
            "providers": [
                {"id": "edge", "kind": "fake", "destination": "local", "disclosure": "Local."},
                {"id": "hosted", "kind": "fake", "destination": "cloud", "disclosure": "Cloud."},
            ],
            "models": [
                {"id": "local_a", "provider": "edge"},
                {"id": "cloud_b", "provider": "hosted"},
                {"id": "cloud_c", "provider": "hosted"},
            ],
            "roles": {"curator": "cloud_c"},
            **extra,
        }
    )
    pool = ModelPool.build(cfg, make_settings(tmp_path))
    pool.providers = {m: Flaky(m) for m in pool.model_ids}
    return pool


@pytest.fixture
def provider(tmp_path):
    return three_model_pool(tmp_path)


async def to_dialogue(cl: Classroom, n: int = 9, **join_kw):
    room = await cl.create()
    sts = [await cl.join(room["code"], f"S{i}") for i in range(n)]
    rid = await cl.to_think(room)
    for st in sts:
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, "Equal commands.")
    await cl.ok(room, "advance")
    assert await cl.phase(room) == "DIALOGUE"
    return room, sts, rid


async def export(cl: Classroom, room) -> dict:
    r = await cl.c.get(
        f"/api/rooms/{room['room_id']}/export", headers=cl.auth(room["instructor_token"])
    )
    return r.json()


async def test_balanced_blind_routing_and_provenance(classroom: Classroom, provider):
    """AC2-06/07/09: 3/3/3 split, neutral name, the turn comes from the assigned model."""
    cl = classroom
    room, sts, rid = await to_dialogue(cl)
    exp = await export(cl, room)
    models = {r["alias"]: r["model"]["model_id"] for r in exp["rounds"][0]["responses"]}
    assert sorted(Counter(models.values()).values()) == [3, 3, 3]
    assert exp["rounds"][0]["pool_version"] == provider.version

    for i, st in enumerate(sts):
        r = await cl.talk(room["room_id"], st["token"], rid, "Why would it drift?")
        assert r.status_code == 200 and r.json()["role"] == "tutor"
        assert provider.providers[models[f"S{i}"]].calls >= 1
    # Every tutor call went to the assigned model: per-model calls == assigned counts.
    assert {m: p.calls for m, p in provider.providers.items()} == Counter(models.values())

    me = await cl.snap(room["room_id"], sts[0]["token"])
    assert me["round"]["assistant_name"] == "Classroom AI"
    proj = await cl.snap(room["room_id"], room["projection_key"])
    pres = await cl.snap(room["room_id"], room["instructor_token"])
    for view in (me, proj, pres):
        raw = json.dumps(view)
        for mid in provider.model_ids:
            assert mid not in raw  # no model ids in ordinary payloads (AC2-09)
    assert pres["ai"]["assigned"] == 9 and pres["ai"]["models"] == 3

    # Usage rows carry the pool entry, so per-model metrics are possible later.
    with cl.engine.db.session() as s:
        from app.db.models import DialogueTurn

        turns = s.query(DialogueTurn).filter_by(role="tutor").all()
        assert {t.pool_model for t in turns} == set(provider.model_ids)


async def test_rotation_across_rounds(classroom: Classroom, provider):
    """AC2-07: a different model next round when feasible; assignments persist."""
    cl = classroom
    room, sts, _ = await to_dialogue(cl)
    first = {
        r["alias"]: r["model"]["model_id"]
        for r in (await export(cl, room))["rounds"][0]["responses"]
    }
    while await cl.phase(room) not in ("DISCUSSION_READY",):
        await cl.ok(room, "advance")
        await cl.engine.wait_idle()
    await cl.ok(room, "advance")  # DISCUSSION
    await cl.ok(room, "goto_node", args={"node_id": "motion"})  # ask the question again
    await cl.ok(room, "launch")
    second = {r["alias"]: r["model"] for r in (await export(cl, room))["rounds"][1]["responses"]}
    assert all(second[a]["model_id"] != first[a] for a in first)


async def test_local_only_choice_is_honoured(classroom: Classroom, provider):
    """AC2-08: a local-only participant is never routed to a cloud destination."""
    cl = classroom
    room = await cl.create()
    info = (await cl.c.get("/api/info")).json()
    assert info["local_only_available"] and len(info["ai_destinations"]) == 2
    local = []
    for i in range(4):
        r = await cl.c.post(
            "/api/join",
            json={"code": room["code"], "alias": f"L{i}", "ai_scope": "local"},
        )
        local.append(r.json())
    others = [await cl.join(room["code"], f"C{i}") for i in range(5)]
    rid = await cl.to_think(room)
    for st in local + others:
        await cl.act(room["room_id"], st["token"], "submit_initial", rid, "Equal commands.")
    await cl.ok(room, "advance")
    for st in local:
        await cl.talk(room["room_id"], st["token"], rid, "hm")
    rows = {
        r["alias"]: r["model"]["model_id"]
        for r in (await export(cl, room))["rounds"][0]["responses"]
    }
    assert all(rows[f"L{i}"] == "local_a" for i in range(4))
    assert provider.providers["cloud_b"].calls == provider.providers["cloud_c"].calls == 0

    # Even when the local model fails, failover never moves them to the cloud.
    provider.providers["local_a"].fail = True
    r = await cl.talk(room["room_id"], local[0]["token"], rid, "again")
    assert r.json()["text"] == TUTOR_UNAVAILABLE
    assert provider.providers["cloud_b"].calls == provider.providers["cloud_c"].calls == 0


async def test_failover_switches_once_and_is_recorded(classroom: Classroom, provider):
    """AC2-07/AC2-20: a model outage moves the learner, tells them, and marks the pairing."""
    cl = classroom
    room, sts, rid = await to_dialogue(cl, n=3)
    exp = await export(cl, room)
    victim = exp["rounds"][0]["responses"][0]
    st = sts[int(victim["alias"][1:])]
    broken = victim["model"]["model_id"]
    provider.providers[broken].fail = True

    r = await cl.talk(room["room_id"], st["token"], rid, "Why?")
    assert r.json()["role"] == "tutor"  # answered by the fallback model, same request
    turns = (await cl.snap(room["room_id"], st["token"]))["round"]["dialogue"]
    assert [t["text"] for t in turns if t["role"] == "system"] == [ASSISTANT_CHANGED]
    row = next(
        x
        for x in (await export(cl, room))["rounds"][0]["responses"]
        if x["alias"] == victim["alias"]
    )
    assert row["model"]["switched_from"] == broken and row["model"]["model_id"] != broken
    assert row["model"]["switch_reason"] == "error"
    pres = await cl.snap(room["room_id"], room["instructor_token"])
    assert pres["ai"]["switched"] == 1 and pres["degraded"]

    # Bounded: the replacement failing too does not switch again.
    provider.providers[row["model"]["model_id"]].fail = True
    r = await cl.talk(room["room_id"], st["token"], rid, "Still?")
    assert r.json()["text"] == TUTOR_UNAVAILABLE


async def test_manual_failover_never_switches(classroom: Classroom, tmp_path):
    pool = three_model_pool(tmp_path, assignment={"failover": "manual"})
    cl = classroom
    cl.engine.pool = pool
    room, sts, rid = await to_dialogue(cl, n=3)
    for p in pool.providers.values():
        p.fail = True
    r = await cl.talk(room["room_id"], sts[0]["token"], rid, "Why?")
    assert r.json()["text"] == TUTOR_UNAVAILABLE
    assert sum(p.calls for p in pool.providers.values()) == 1


async def test_synthesis_reserve_and_curator_role(classroom: Classroom, tmp_path):
    """AC2-19: tutoring cannot consume the tokens reserved for slide preparation."""
    cl = classroom
    budget = cl.engine.settings.room_token_budget
    cl.engine.pool = three_model_pool(tmp_path, budget={"synthesis_reserve_tokens": budget})
    room, sts, rid = await to_dialogue(cl, n=3)
    r = await cl.talk(room["room_id"], sts[0]["token"], rid, "Why?")
    assert r.status_code == 409 and r.json()["error"]["code"] == "budget_exhausted"
    for st in sts:
        await cl.act(room["room_id"], st["token"], "done", rid)
    while await cl.phase(room) != "DISCUSSION_READY":
        await cl.ok(room, "advance")
        await cl.engine.wait_idle()
    exp = await export(cl, room)
    assert exp["rounds"][0]["curation_source"].startswith("curator:")
    with cl.engine.db.session() as s:
        from app.db.models import UsageRecord

        curator = s.query(UsageRecord).filter_by(role="curator").one()
        assert curator.pool_model == "cloud_c"  # the configured synthesis model


async def test_per_model_token_cap_moves_learner(classroom: Classroom, tmp_path):
    pool = three_model_pool(tmp_path)
    for m in pool.cfg.models:
        m.max_tokens_per_room = 1000
    cl = classroom
    cl.engine.pool = pool
    room, sts, rid = await to_dialogue(cl, n=3)
    exp = await export(cl, room)
    victim = exp["rounds"][0]["responses"][0]
    st = sts[int(victim["alias"][1:])]
    with cl.engine.db.session() as s:
        from app.db.models import UsageRecord

        s.add(
            UsageRecord(
                room_id=room["room_id"],
                role="tutor",
                provider="fake",
                model="x",
                prompt_tokens=1000,
                status="ok",
                created_at=0,
                pool_model=victim["model"]["model_id"],
            )
        )
    r = await cl.talk(room["room_id"], st["token"], rid, "Why?")
    assert r.json()["role"] == "tutor"
    row = next(
        x
        for x in (await export(cl, room))["rounds"][0]["responses"]
        if x["alias"] == victim["alias"]
    )
    assert row["model"]["switch_reason"] == "model_budget"


async def test_pseudonym_mode_and_admin_view(classroom: Classroom, tmp_path):
    cl = classroom
    cl.engine.pool = three_model_pool(tmp_path, assignment={"identity": "pseudonym"})
    room, sts, _ = await to_dialogue(cl, n=3)
    names = {(await cl.snap(room["room_id"], st["token"]))["round"]["assistant_name"] for st in sts}
    assert len(names) == 3 and all(n.startswith("AI ") for n in names)
    admin = (await cl.c.get("/api/admin/model-pool")).json()
    assert admin["enabled"] and [m["id"] for m in admin["models"]] == [
        "local_a",
        "cloud_b",
        "cloud_c",
    ]


async def test_no_local_model_means_no_ai_not_a_cloud_send(classroom: Classroom, tmp_path):
    cl = classroom
    pool = three_model_pool(tmp_path)
    pool.cfg = pool.cfg.model_copy(
        update={"models": [m for m in pool.cfg.models if m.id != "local_a"]}
    )
    cl.engine.pool = pool
    room = await cl.create()
    st = (
        await cl.c.post("/api/join", json={"code": room["code"], "alias": "L", "ai_scope": "local"})
    ).json()
    rid = await cl.to_think(room)
    await cl.act(room["room_id"], st["token"], "submit_initial", rid, "x")
    await cl.ok(room, "advance")
    me = (await cl.snap(room["room_id"], st["token"]))["round"]
    assert not me["tutor_available"] and me["ai_note"] and me["reflection_prompts"]
    r = await cl.talk(room["room_id"], st["token"], rid, "hi")
    assert r.status_code == 409
    assert sum(p.calls for p in pool.providers.values()) == 0
