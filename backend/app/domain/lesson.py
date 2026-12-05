"""Declarative lesson graphs: schema, validation and safe YAML loading.

Lessons contain no executable content. A lesson is a DAG of nodes; required
objectives must be reachable from the start node.
"""

from __future__ import annotations

from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_LESSON_BYTES = 64 * 1024
Ident = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")

NodeType = Literal["inquiry", "concept", "exploration", "experiment"]


class LessonError(ValueError):
    pass


class Objective(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Ident
    description: str = Field(max_length=300)
    required: bool = False


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Ident
    type: NodeType
    title: str = Field(min_length=1, max_length=100)
    anchor: str | None = Field(default=None, max_length=300)
    question: str | None = Field(default=None, max_length=300)
    context: str | None = Field(default=None, max_length=1000)
    expected_misconceptions: list[str] = Field(default_factory=list, max_length=5)
    objective_ids: list[str] = Field(default_factory=list, max_length=10)
    next: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _inquiry_has_question(self) -> Node:
        if self.type == "inquiry" and not self.question:
            raise ValueError(f"inquiry node '{self.id}' needs a question")
        for m in self.expected_misconceptions:
            if len(m) > 300:
                raise ValueError("expected_misconceptions entries must be <= 300 chars")
        return self


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    think_seconds: int = Field(default=120, ge=15, le=3600)
    dialogue_seconds: int = Field(default=300, ge=15, le=3600)
    revise_seconds: int = Field(default=90, ge=15, le=3600)
    curate_seconds: int = Field(default=30, ge=5, le=300)
    max_tutor_turns: int = Field(default=5, ge=1, le=20)
    exploration_budget_seconds: int = Field(default=600, ge=0, le=7200)


class Lesson(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    id: str = Ident
    title: str = Field(min_length=1, max_length=100)
    start_node: str
    objectives: list[Objective] = Field(default_factory=list, max_length=50)
    nodes: list[Node] = Field(min_length=1, max_length=100)
    policy: Policy = Field(default_factory=Policy)

    @model_validator(mode="after")
    def _validate_graph(self) -> Lesson:
        ids = [n.id for n in self.nodes]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate node ids")
        obj_ids = [o.id for o in self.objectives]
        if len(obj_ids) != len(set(obj_ids)):
            raise ValueError("duplicate objective ids")
        nodes = {n.id: n for n in self.nodes}
        if self.start_node not in nodes:
            raise ValueError(f"start_node '{self.start_node}' does not exist")
        for n in self.nodes:
            for t in n.next:
                if t not in nodes:
                    raise ValueError(f"node '{n.id}' links to unknown node '{t}'")
            for o in n.objective_ids:
                if o not in obj_ids:
                    raise ValueError(f"node '{n.id}' references unknown objective '{o}'")

        # Cycle check (MVP: graphs must be acyclic; open questions live in a backlog).
        state: dict[str, int] = {}

        def visit(nid: str, path: list[str]) -> None:
            state[nid] = 1
            for t in nodes[nid].next:
                if state.get(t) == 1:
                    raise ValueError(f"cycle detected: {' -> '.join([*path, nid, t])}")
                if t not in state:
                    visit(t, [*path, nid])
            state[nid] = 2

        for nid in nodes:
            if nid not in state:
                visit(nid, [])

        reachable = self.reachable_from(self.start_node)
        covered = {o for nid in reachable for o in nodes[nid].objective_ids}
        missing = [o.id for o in self.objectives if o.required and o.id not in covered]
        if missing:
            raise ValueError(f"required objectives not reachable from start: {missing}")
        return self

    def node(self, node_id: str) -> Node:
        for n in self.nodes:
            if n.id == node_id:
                return n
        raise KeyError(node_id)

    def reachable_from(self, node_id: str) -> set[str]:
        nodes = {n.id: n for n in self.nodes}
        seen: set[str] = set()
        stack = [node_id]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(nodes[cur].next)
        return seen

    def objective(self, objective_id: str) -> Objective:
        for o in self.objectives:
            if o.id == objective_id:
                return o
        raise KeyError(objective_id)


def load_lesson_yaml(text: str) -> Lesson:
    if len(text.encode()) > MAX_LESSON_BYTES:
        raise LessonError(f"lesson exceeds {MAX_LESSON_BYTES} bytes")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise LessonError(f"invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise LessonError("lesson must be a YAML mapping")
    try:
        return Lesson.model_validate(data)
    except ValueError as exc:
        raise LessonError(str(exc)) from exc
