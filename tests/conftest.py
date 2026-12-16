import pytest

@pytest.fixture(autouse=True)
def disable_heavy_inference_by_default(monkeypatch):
    # Domain/HTTP tests exercise explicit injected inference when needed.
    monkeypatch.setenv('DESK_INFERENCE','0')
