"""Roda scripts/weekly.sh com git, uv e gh falsos: nada é coletado nem publicado."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "weekly.sh"
FAKE = """#!/bin/bash
echo "$(basename "$0") $*" >> "$CALLS"
case "$(basename "$0") $*" in
  "git status"*) printf '%s' "$FAKE_DIRTY" ;;
  "uv run --extra r2 cmpa run"*)
    echo "storage=$CMPA_STORAGE" >> "$CALLS"
    exit "${FAKE_RUN_EXIT:-0}" ;;
  "uv run python"*) exec "$REAL_PYTHON" - ;;
esac
"""
PUBLISH = (
    "gh workflow run pipeline.yml --repo concretesis/poa-legal --ref main -f publish_only=true"
)


@pytest.fixture
def weekly(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "bin").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "weekly.sh")
    for tool in ("git", "uv", "gh"):
        fake = tmp_path / "bin" / tool
        fake.write_text(FAKE)
        fake.chmod(0o755)

    def run(*args, extract=0, sessoes=0, reports=0, answer="", **env):
        sources = {
            "sessoes": {"ingest_errors": sessoes, "downloaded": 5},
            "efetividade": {"ingest_errors": 0, "downloaded": reports},
        }
        summary = {"extract_errors": extract, "sources": sources}
        (tmp_path / "data" / "run_summary.json").write_text(json.dumps(summary))
        calls = tmp_path / "calls"
        calls.write_text("")
        done = subprocess.run(
            ["bash", str(tmp_path / "scripts" / "weekly.sh"), *args],
            input=answer,
            capture_output=True,
            text=True,
            timeout=30,
            env={
                "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin",
                "HOME": os.environ.get("HOME", ""),
                "CALLS": str(calls),
                "REAL_PYTHON": sys.executable,
                "FAKE_DIRTY": "",
                **env,
            },
        )
        return done, calls.read_text().splitlines()

    return run


def test_clean_run_goes_through_the_four_steps_in_order(weekly):
    done, calls = weekly()
    assert done.returncode == 0, done.stderr
    steps = [
        "git switch main",
        "git pull --ff-only",
        "uv run --extra r2 cmpa run --weekly",
        "storage=r2",
        "uv run cmpa summary",
        PUBLISH,
    ]
    assert [call for call in calls if call in steps] == steps


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ({"FAKE_DIRTY": " M arquivo"}, "mudanças sem commit"),
        ({"FAKE_RUN_EXIT": "1"}, ""),
        ({"extract": 2, "answer": "s\n"}, "2 erro(s) de extração"),
        ({"sessoes": 1}, "nada foi publicado"),
        ({"reports": 1, "answer": "n\n"}, "confira as notas"),
        ({"sessoes": 1, "reports": 1, "answer": "s\n"}, "confira as notas"),
    ],
)
def test_stops_without_publishing(weekly, case, message):
    done, calls = weekly(**case)
    assert done.returncode != 0
    assert message in done.stderr
    assert PUBLISH not in calls


def test_uncommitted_changes_stop_before_anything_runs(weekly):
    _, calls = weekly(FAKE_DIRTY=" M arquivo")
    assert calls == ["gh auth status", "git status --porcelain"]


def test_publishes_after_every_question_is_accepted(weekly):
    done, calls = weekly(sessoes=1, reports=1, answer="s\ns\n")
    assert done.returncode == 0, done.stderr
    assert calls[-1] == PUBLISH


def issues(calls):
    return [call for call in calls if call.startswith("gh issue create")]


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ({"sessoes": 1}, "Houve erro ao coletar: sessoes"),
        ({"reports": 1}, "Há 1 PDF(s) novo(s) de efetividade"),
        ({"extract": 2}, "2 erro(s) de extração"),
        ({"FAKE_RUN_EXIT": "7"}, "o script saiu com código 7"),
    ],
)
def test_unattended_stop_opens_one_issue_and_does_not_publish(weekly, case, reason):
    # O "s" na entrada não pode valer como resposta: neste modo ninguém é consultado.
    done, calls = weekly("--unattended", answer="s\ns\n", **case)
    assert done.returncode != 0
    assert PUBLISH not in calls
    assert len(issues(calls)) == 1
    assert "--repo concretesis/poa-legal --title Coleta semanal parou em" in issues(calls)[0]
    assert reason in "\n".join(calls)


def test_unattended_clean_run_publishes_without_issue(weekly):
    done, calls = weekly("--unattended")
    assert done.returncode == 0, done.stderr
    assert calls[-1] == PUBLISH
    assert issues(calls) == []


def test_attended_stop_does_not_open_issue(weekly):
    done, calls = weekly(sessoes=1)
    assert done.returncode != 0
    assert issues(calls) == []
