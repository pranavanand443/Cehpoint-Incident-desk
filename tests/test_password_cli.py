import os
import subprocess
import sys

from app.persistence.auth import Auth
from app.persistence.store import Store


def test_password_pipe(tmp_path):
    db = tmp_path / 'test.sqlite'
    secret = 'synthetic QA passphrase'
    for value, ok in [(secret + '\n', True), ('short', False), (secret + '\nextra', False)]:
        proc = subprocess.run(
            [sys.executable, '-m', 'scripts.set_analyst_password', '--stdin'],
            env={**os.environ, 'DESK_DATABASE': str(db)},
            text=True, input=value, capture_output=True, timeout=20)
        assert (proc.returncode == 0) == ok
        assert secret not in proc.stdout + proc.stderr
    assert Auth(Store(db)).login(secret, 'local')
