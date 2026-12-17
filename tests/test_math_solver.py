"""Tests for the Deterministic Mathematics Question Solver & Validator."""

from __future__ import annotations

from services.math_solver_service import QUICK_EXAMPLES, solve_math_question


def test_all_quick_examples_solve_and_validate_cleanly():
    for _label, question in QUICK_EXAMPLES:
        sol = solve_math_question(question)
        assert sol.is_valid is True, f"Failed on quick example: {question} -> {sol.error_message}"
        assert sol.verified_answer
        assert "✓" in sol.validation_check
        assert len(sol.steps) >= 3
        assert sol.sim_type != "none"


def test_specific_verified_answers_for_all_categories():
    # Linear equation
    s1 = solve_math_question("Solve 2x + 4 = 12")
    assert s1.verified_answer == "x = 4"
    assert s1.sim_type == "linear_equation"
    assert s1.sim_params == {"a": 2.0, "b": 4.0, "c": 12.0}

    # Percentage
    s2 = solve_math_question("Calculate 25% of 200")
    assert s2.verified_answer == "50"
    assert s2.sim_type == "percentage"

    # Rectangle area
    s3 = solve_math_question("Find the area of a rectangle with length 8 and width 5")
    assert "40" in s3.verified_answer
    assert s3.sim_type == "geometry_rect"

    # Fractions
    s4 = solve_math_question("Calculate 1/2 + 1/4")
    assert "3/4" in s4.verified_answer
    assert s4.sim_type == "fraction"

    # Quadratic
    s5 = solve_math_question("Solve x² - 5x + 6 = 0")
    assert "x = 2" in s5.verified_answer and "x = 3" in s5.verified_answer
    assert s5.sim_type == "quadratic"

    # Trigonometry
    s6 = solve_math_question("Find the value of sin 30°")
    assert "0.5" in s6.verified_answer
    assert s6.sim_type == "trig"

    # Graph of y = 2x + 1
    s7 = solve_math_question("Draw the graph of y = 2x + 1")
    assert "m = 2" in s7.verified_answer and "1" in s7.verified_answer
    assert s7.sim_type == "linear_graph"

    # Arithmetic with symbols
    s8 = solve_math_question("√144 + 3²")
    assert s8.verified_answer == "21"
    assert s8.sim_type == "arithmetic"


def test_invalid_inputs_are_handled_gracefully():
    assert solve_math_question("").is_valid is False
    assert solve_math_question("1/0 + 1/2").is_valid is False


def test_media_extraction_auto_upgrades_deprecated_gemini_and_falls_back_to_groq():
    from types import SimpleNamespace
    from config import load_settings
    from services.math_solver_service import extract_math_question_from_media

    base = load_settings()
    settings = SimpleNamespace(
        **{
            **base.__dict__,
            "gemini_api_key": "fake-gem-key",
            "gemini_model": "gemini-2.5-flash",
            "groq_api_key": "fake-groq-key",
        }
    )
    called_urls: list[str] = []

    class FakeResp:
        def __init__(self, code: int, payload: dict):
            self.status_code = code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    class FakeClient:
        def post(self, url, **kwargs):
            called_urls.append(url)
            if "generativelanguage.googleapis.com" in url:
                return FakeResp(404, {"error": {"code": 404, "message": "not found"}})
            return FakeResp(200, {"choices": [{"message": {"content": "3/5 + 2/3"}}]})

    text, err = extract_math_question_from_media(b"fake-jpg", "image/jpeg", settings, http_client=FakeClient())
    assert err is None
    assert text == "3/5 + 2/3"
    # Deprecated gemini-2.5-flash should never be called
    assert all("gemini-2.5-flash:" not in u for u in called_urls)
    assert any("gemini-3.5-flash-lite" in u for u in called_urls)
    assert any("api.groq.com" in u for u in called_urls)

    # And solving the extracted question works cleanly!
    sol = solve_math_question(text)
    assert sol.is_valid is True
    assert "19/15" in sol.verified_answer
