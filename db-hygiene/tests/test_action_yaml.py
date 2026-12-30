"""Unit tests for the db-hygiene composite action metadata and safety invariants."""

from pathlib import Path

import yaml

ACTION_FILE = Path(__file__).resolve().parent.parent / "action.yml"


def test_action_yaml_structure_and_defaults() -> None:
    doc = yaml.safe_load(ACTION_FILE.read_text(encoding="utf-8"))
    assert doc["runs"]["using"] == "composite"
    inputs = doc["inputs"]
    assert inputs["working-directory"]["default"] == "."
    assert inputs["version"]["default"] == ">=0.2.0,<1.0"
    assert inputs["python-version"]["default"] == "3.12"


def test_run_step_does_not_interpolate_inputs_directly() -> None:
    doc = yaml.safe_load(ACTION_FILE.read_text(encoding="utf-8"))
    run_steps = [s for s in doc["runs"]["steps"] if "run" in s]
    assert len(run_steps) == 1
    step = run_steps[0]
    assert "${{ inputs." not in step["run"]
    assert "uvx --from" in step["run"]
    assert "ss-db-hygiene" in step["run"]
    assert set(step["env"]) == {"DBH_PATHS", "DBH_CONFIG", "DBH_IGNORE", "DBH_VERSION"}
