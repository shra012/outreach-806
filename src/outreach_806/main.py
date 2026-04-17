#!/usr/bin/env python
"""Entry point for the Outreach 806 crew."""

import json
import sys
import warnings
from datetime import datetime
from pathlib import Path

import yaml

from outreach_806.crew import Outreach806

warnings.filterwarnings("ignore", category=SyntaxWarning, module="pysbd")

_CONFIG_PATH = Path(__file__).parent / "config" / "inputs.yaml"


def _load_inputs() -> dict:
    """Load inputs from ``config/inputs.yaml`` and add dynamic fields."""
    with _CONFIG_PATH.open() as fh:
        inputs: dict = yaml.safe_load(fh) or {}
    inputs["current_year"] = str(datetime.now().year)
    return inputs


def run() -> None:
    """Run the outreach crew."""
    try:
        Outreach806().crew().kickoff(inputs=_load_inputs())
    except Exception as e:
        raise Exception(f"An error occurred while running the crew: {e}") from e


def train() -> None:
    """Train the crew for a given number of iterations."""
    try:
        Outreach806().crew().train(
            n_iterations=int(sys.argv[1]),
            filename=sys.argv[2],
            inputs=_load_inputs(),
        )
    except Exception as e:
        raise Exception(f"An error occurred while training the crew: {e}") from e


def replay() -> None:
    """Replay the crew execution from a specific task."""
    try:
        Outreach806().crew().replay(task_id=sys.argv[1])
    except Exception as e:
        raise Exception(f"An error occurred while replaying the crew: {e}") from e


def test() -> None:
    """Test the crew execution and return results."""
    try:
        Outreach806().crew().test(
            n_iterations=int(sys.argv[1]),
            eval_llm=sys.argv[2],
            inputs=_load_inputs(),
        )
    except Exception as e:
        raise Exception(f"An error occurred while testing the crew: {e}") from e


def run_with_trigger() -> None:
    """Run the crew with a trigger payload."""
    if len(sys.argv) < 2:
        raise Exception(
            "No trigger payload provided. Please provide JSON payload as argument."
        )

    try:
        trigger_payload = json.loads(sys.argv[1])
    except json.JSONDecodeError as exc:
        raise Exception("Invalid JSON payload provided as argument") from exc

    # Merge: config file defaults ← trigger payload overrides
    inputs = _load_inputs()
    inputs["crewai_trigger_payload"] = trigger_payload
    for key in ("role", "location", "filters", "master_resume_path", "user_whatsapp"):
        if key in trigger_payload:
            inputs[key] = trigger_payload[key]

    try:
        result = Outreach806().crew().kickoff(inputs=inputs)
        return result
    except Exception as e:
        raise Exception(
            f"An error occurred while running the crew with trigger: {e}"
        ) from e
