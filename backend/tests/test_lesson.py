from pathlib import Path

import pytest
import yaml

from app.domain.lesson import MAX_LESSON_BYTES, LessonError, load_lesson_yaml

FIXTURE = (Path(__file__).resolve().parents[2] / "lessons" / "robotics-feedback.yaml").read_text()


def mutate(fn) -> str:
    data = yaml.safe_load(FIXTURE)
    fn(data)
    return yaml.safe_dump(data)


def test_fixture_is_valid():
    lesson = load_lesson_yaml(FIXTURE)
    assert lesson.start_node == "motion"
    assert lesson.reachable_from("motion") == {
        "motion",
        "traction",
        "feedback",
        "recall",
        "experiment",
    }


@pytest.mark.parametrize(
    ("fn", "message"),
    [
        (lambda d: d.update(start_node="nope"), "start_node"),
        (lambda d: d["nodes"][0]["next"].append("ghost"), "unknown node"),
        (lambda d: d["nodes"][3]["next"].append("motion"), "cycle"),
        (lambda d: d["nodes"][2].update(objective_ids=[]), "required objectives"),
        (lambda d: d["nodes"][2].update(objective_ids=["missing"]), "unknown objective"),
        (lambda d: d["nodes"][0].pop("question"), "needs a question"),
        (lambda d: d["nodes"][0].update(script="rm -rf /"), "Extra inputs"),
        (lambda d: d["policy"].update(think_seconds=-5), "think_seconds"),
        (lambda d: d["nodes"].append(dict(d["nodes"][1])), "duplicate node"),
    ],
)
def test_invalid_graphs_rejected(fn, message):
    with pytest.raises(LessonError, match=message):
        load_lesson_yaml(mutate(fn))


def test_unsafe_yaml_and_size_limits():
    with pytest.raises(LessonError):
        load_lesson_yaml("!!python/object/apply:os.system ['echo hi']")
    with pytest.raises(LessonError, match="exceeds"):
        load_lesson_yaml("x" * (MAX_LESSON_BYTES + 1))
    with pytest.raises(LessonError, match="mapping"):
        load_lesson_yaml("- a\n- b\n")
