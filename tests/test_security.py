import pytest
from fastapi.testclient import TestClient
from app.main import app


def test_browser_errors_and_headers(tmp_path, monkeypatch):
    monkeypatch.setenv('DESK_DATABASE',str(tmp_path/'desk.sqlite'))
    with TestClient(app) as client:
        response = client.get('/analyst',headers={'accept':'text/html'})
        assert response.status_code == 401
        assert 'Sign in' in response.text
        assert 'frame-ancestors' in response.headers['content-security-policy']
        assert response.headers['x-content-type-options'] == 'nosniff'
        assert client.get('/intake').headers['cache-control'] == 'no-store'
