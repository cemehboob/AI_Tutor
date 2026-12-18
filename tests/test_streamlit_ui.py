"""Streamlit AppTest smoke tests for English, Urdu RTL, and Guest Mode rendering."""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_renders_welcome_and_switches_to_urdu_rtl(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_TUTOR_STORAGE_MODE", "local_sqlite")
    monkeypatch.setenv("LOCAL_SQLITE_PATH", str(tmp_path / "ui_test.db"))

    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception

    # Switch to Urdu RTL via sidebar segmented control
    lang_ctrl = [c for c in at.sidebar.get("button_group") if c.key == "lang_segmented_ctrl"][0]
    lang_ctrl.set_value("ur").run()
    assert not at.exception
    assert at.session_state["lang"] == "ur"


def test_guest_mode_navigation_to_subjects(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_TUTOR_STORAGE_MODE", "local_sqlite")
    monkeypatch.setenv("LOCAL_SQLITE_PATH", str(tmp_path / "ui_guest.db"))

    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception

    # Click "Continue as Guest"
    guest_btn = [b for b in at.button if b.key == "btn_enter_guest"][0]
    guest_btn.click().run()
    assert not at.exception
    assert at.session_state["is_guest"] is True
    assert at.session_state["current_page"] == "subjects"
