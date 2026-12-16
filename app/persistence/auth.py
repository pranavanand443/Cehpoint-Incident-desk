"""Single local analyst account, hashed sessions and bounded login attempts."""
import hashlib
import hmac
import secrets
import time


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()


class Auth:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.executescript('''
CREATE TABLE IF NOT EXISTS analyst_account (id INTEGER PRIMARY KEY CHECK(id=1), salt TEXT NOT NULL, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analyst_sessions (token_hash TEXT PRIMARY KEY, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS login_attempts (client_hash TEXT PRIMARY KEY, failures INTEGER NOT NULL, window_start REAL NOT NULL);
''')

    def configure(self, password):
        if not 12 <= len(password) <= 256:
            raise ValueError('Use a password of 12–256 characters.')
        salt = secrets.token_hex(16)
        value = password_hash(password, salt)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT OR REPLACE INTO analyst_account VALUES (1,?,?)', (salt, value))
            db.execute('DELETE FROM analyst_sessions')

    def login(self, password, client):
        now = time.time()
        client = hashed(client)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM login_attempts WHERE window_start < ?', (now-900,))
            attempt = db.execute('SELECT failures FROM login_attempts WHERE client_hash=?', (client,)).fetchone()
            if attempt and attempt[0] >= 5:
                return None
            row = db.execute('SELECT salt,password_hash FROM analyst_account WHERE id=1').fetchone()
            salt, expected = row if row else ('00'*16, '00'*64)
            valid = len(password) <= 256 and hmac.compare_digest(password_hash(password, salt), expected)
            if not row or not valid:
                db.execute('INSERT INTO login_attempts VALUES (?,1,?) ON CONFLICT(client_hash) DO UPDATE SET failures=failures+1', (client, now))
                return None
            db.execute('DELETE FROM login_attempts WHERE client_hash=?', (client,))
            db.execute('DELETE FROM analyst_sessions WHERE expires < ?', (now,))
            token = secrets.token_hex(32)
            db.execute('INSERT INTO analyst_sessions VALUES (?,?)', (hashed(token), now+8*3600))
            return token

    def valid(self, token):
        if len(token) != 64:
            return False
        with self.store.connect() as db:
            return db.execute('SELECT 1 FROM analyst_sessions WHERE token_hash=? AND expires>?', (hashed(token), time.time())).fetchone() is not None

    def logout(self, token):
        with self.store.connect() as db:
            db.execute('DELETE FROM analyst_sessions WHERE token_hash=?', (hashed(token),))
