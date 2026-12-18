# Keeps the project folder on the import path so tests can import "skipcheck".

import pytest


@pytest.fixture(autouse=True)
def _temp_gemini_request_log(tmp_path, monkeypatch):
    """Tests never read or write the real Gemini request counter file."""
    from skipcheck import meaning_check

    monkeypatch.setattr(
        meaning_check, "REQUEST_LOG", tmp_path / "gemini_requests.json"
    )
