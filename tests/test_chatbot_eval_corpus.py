"""Corpus-shape tests for scripts/chatbot_eval.py.

These pass standalone (no backend.chatbot_experience required): generation,
determinism, coverage, and JSONL round-trip are checked directly, and
run_eval/CLI are checked for graceful backend_missing reporting when the
backend module is absent.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import chatbot_eval as ev  # noqa: E402


@pytest.fixture(scope="module")
def scenarios():
    return ev.generate_scenarios()


def test_exactly_1000_unique_ids_100_per_area(scenarios):
    assert len(scenarios) == 1000
    assert len({s["id"] for s in scenarios}) == 1000
    assert Counter(s["area"] for s in scenarios) == {area: 100 for area in ev.AREAS}
    assert len(ev.AREAS) == 10


def test_scenario_schema_and_no_timestamps(scenarios):
    for s in scenarios:
        assert set(s) == {"id", "area", "input", "expect"}
        assert isinstance(s["input"], dict) and s["input"]["kind"]
        assert s["expect"]["invariants"], s["id"]
        blob = json.dumps(s, ensure_ascii=False)
        assert not re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", blob), s["id"]
        assert not re.search(r'"(timestamp|created_at|generated_at|updated_at)"', blob), s["id"]


def test_determinism_two_generations_equal(scenarios):
    again = ev.generate_scenarios()
    assert again == scenarios
    assert json.dumps(again, ensure_ascii=False, sort_keys=True) == \
        json.dumps(scenarios, ensure_ascii=False, sort_keys=True)


def test_count_parameter_balanced_and_bounded():
    hundred = ev.generate_scenarios(100)
    assert len(hundred) == 100
    assert Counter(s["area"] for s in hundred) == {area: 10 for area in ev.AREAS}
    assert ev.generate_scenarios(0) == []
    with pytest.raises(ValueError):
        ev.generate_scenarios(1001)


def test_hindi_telugu_hinglish_coverage(scenarios):
    blob = [json.dumps(s, ensure_ascii=False) for s in scenarios]
    hindi_script = sum(1 for b in blob if re.search(r"[\u0900-\u097f]", b))
    telugu_script = sum(1 for b in blob if re.search(r"[\u0c00-\u0c7f]", b))
    declared = Counter(
        s["input"].get("declared_language") or s["input"].get("language")
        or (s["input"].get("state") or {}).get("language")
        for s in scenarios)
    assert hindi_script > 0 and telugu_script > 0
    assert declared["hi"] >= 10
    assert declared["te"] >= 10
    assert declared["hinglish"] >= 5
    voice = [s for s in scenarios if s["area"] == "voice_image_confidence"
             and s["input"].get("modality") == "voice"]
    assert Counter(s["input"]["declared_language"] for s in voice) == {
        "hi": 15, "te": 15, "hinglish": 10, "en": 10}


def test_jsonl_roundtrip_via_tmp_path(scenarios, tmp_path):
    path = tmp_path / "nested" / "eval" / "chatbot_scenarios_1000.jsonl"
    written = ev.write_corpus(path, scenarios)
    assert written == path and path.exists()  # parent dirs created
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1000
    assert [json.loads(line) for line in lines] == scenarios
    assert ev.read_corpus(path) == scenarios


def test_run_eval_metrics_shape_and_graceful_backend_missing(scenarios):
    metrics = ev.run_eval(scenarios[:20], max_failures=5)
    assert metrics["total"] == 20
    assert metrics["passed"] + metrics["failed"] == 20
    assert 0.0 <= metrics["pass_rate"] <= 1.0
    assert sum(b["total"] for b in metrics["by_area"].values()) == 20
    assert len(metrics["failures"]) <= 5
    for failure in metrics["failures"]:
        assert set(failure) == {"id", "area", "reason"}
    if not metrics["backend_available"]:
        # Absent backend is reported per-scenario, never a crash; only the
        # labelled streaming payload-logic scenarios may pass.
        assert metrics["failed"] > 0
        assert any("backend_missing" in f["reason"] for f in metrics["failures"])
        assert any("backend_missing" in note for note in metrics["notes"])


def test_run_eval_against_backend_if_present(scenarios):
    try:
        from backend import chatbot_experience  # noqa: F401
    except Exception:
        pytest.skip("backend.chatbot_experience not implemented yet")
    metrics = ev.run_eval(scenarios)
    assert metrics["backend_available"] is True
    assert metrics["total"] == 1000
    assert set(metrics["by_area"]) == set(ev.AREAS)
    assert all(b["total"] == 100 for b in metrics["by_area"].values())


def test_cli_writes_corpus_and_reports(tmp_path):
    corpus = tmp_path / "tests" / "eval" / "chatbot_scenarios_1000.jsonl"
    report_json = tmp_path / "docs" / "CHATBOT_EVAL_2026-12-31.json"
    report_md = tmp_path / "docs" / "CHATBOT_EVAL_2026-12-31.md"
    exit_code = ev.main(["--write-corpus", str(corpus),
                         "--report-json", str(report_json),
                         "--report-md", str(report_md)])
    assert exit_code in (0, 1)  # 1 = failures reported, not a crash
    assert len(corpus.read_text(encoding="utf-8").splitlines()) == 1000
    metrics = json.loads(report_json.read_text(encoding="utf-8"))
    assert metrics["total"] == 1000
    assert metrics["passed"] + metrics["failed"] == 1000
    md = report_md.read_text(encoding="utf-8")
    assert "# Chatbot Eval Report" in md
    for area in ev.AREAS:
        assert area in md
