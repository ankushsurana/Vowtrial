"""Individual accounts, password hashing and revocable owner-bound sessions."""
import hashlib
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature
from pydantic import BaseModel, ConfigDict, Field, field_validator

LEGACY_ID = 'local-demo-user'
LEGACY_EMAIL = 'test123@gmail.com'
ITERATIONS = 600_000


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'


def verify_password(password, stored):
    try:
        algorithm, rounds, salt, digest = stored.split('$')
        if algorithm != 'pbkdf2_sha256': return False
        candidate = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(rounds)).hex()
        return secrets.compare_digest(candidate, digest)
    except (ValueError, TypeError): return False


class Login(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator('username')
    @classmethod
    def email(cls, value):
        value = value.strip().casefold()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('Use an email address as your username.')
        return value


class Signup(Login):
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=256)

    @field_validator('name')
    @classmethod
    def name_required(cls, value):
        if not value.strip(): raise ValueError('Name is required.')
        return value.strip()


def initialize(db):
    global _db, _dummy_hash
    _db = db
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(
            id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','admin')),
            active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS auth_sessions(
            token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS auth_session_owner ON auth_sessions(user_id);''')
        existing = c.execute('SELECT 1 FROM users WHERE id=?', (LEGACY_ID,)).fetchone()
    if not existing and os.getenv('VOWTRAIL_DEMO_PASSCODE'):
        if os.getenv('VOWTRAIL_ENV') == 'production' and len(os.environ['VOWTRAIL_DEMO_PASSCODE']) < 12:
            raise RuntimeError('Use a private bootstrap password with at least 12 characters.')
        password_hash = hash_password(os.environ['VOWTRAIL_DEMO_PASSCODE'])
        with db() as c:
            # Preserve the owner ID: all existing records and Calendar tokens remain attached.
            c.execute('INSERT OR IGNORE INTO users VALUES(?,?,?,?,?,1,?)',
                      (LEGACY_ID, 'Vowtrail Owner', LEGACY_EMAIL, password_hash, 'admin', datetime.now(timezone.utc).isoformat()))
    _dummy_hash = hash_password(secrets.token_urlsafe(32))


def session_hash(request):
    token = request.cookies.get(_cookie)
    try:
        payload = _serializer.loads(token or '', max_age=43200)
        sid = payload.get('sid')
        if not sid: raise ValueError('Legacy session')
        return hashlib.sha256(sid.encode()).hexdigest()
    except (BadSignature, ValueError, AttributeError, TypeError):
        raise HTTPException(401, 'Sign in with your email and password.')


def authenticated_uid(request):
    key = session_hash(request)
    with _db() as c:
        row = c.execute('SELECT u.id FROM auth_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.active=1', (key, time.time())).fetchone()
    if not row: raise HTTPException(401, 'Your session expired. Sign in again.')
    return row['id']


def profile(uid):
    with _db() as c:
        row = c.execute('SELECT id,name,email,role FROM users WHERE id=? AND active=1', (uid,)).fetchone()
    if not row: raise HTTPException(401, 'Account unavailable.')
    # Admin is an account role, never an exemption from record ownership.
    return dict(row) | {'authenticated': True, 'display_name': row['name']}


def throttle(request, category):
    host = request.client.host if request.client else 'unknown'
    key = hashlib.sha256((category + ':' + host).encode()).hexdigest()
    instant = time.time()
    with _db() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM login_attempts WHERE reset_at<?', (instant,))
        row = c.execute('SELECT attempts FROM login_attempts WHERE client=?', (key,)).fetchone()
        if row and row['attempts'] >= 10:
            raise HTTPException(429, 'Too many attempts. Try again in 15 minutes.')
        c.execute('INSERT INTO login_attempts VALUES(?,1,?) ON CONFLICT(client) DO UPDATE SET attempts=attempts+1', (key, instant+900))
    return key


def create_session(uid, request, response):
    sid = secrets.token_urlsafe(32)
    key = hashlib.sha256(sid.encode()).hexdigest()
    try: previous = session_hash(request)
    except HTTPException: previous = None
    with _db() as c:
        c.execute('DELETE FROM auth_sessions WHERE expires<?', (time.time(),))
        if previous: c.execute('DELETE FROM auth_sessions WHERE token_hash=?', (previous,))
        c.execute('INSERT INTO auth_sessions VALUES(?,?,?)', (key, uid, time.time()+43200))
    response.set_cookie(_cookie, _serializer.dumps({'sid': sid}), httponly=True, secure=_secure, samesite='lax', max_age=43200, path='/')
    return profile(uid)


def install_auth(app, db, user, serializer, cookie, secure, close_rooms):
    global _serializer, _cookie, _secure
    _serializer, _cookie, _secure = serializer, cookie, secure

    @app.post('/api/v1/auth/signup', status_code=201)
    def signup(body: Signup, request: Request, response: Response):
        throttle(request, 'signup')
        if body.username == LEGACY_EMAIL:
            raise HTTPException(409, 'This username is unavailable. Sign in instead.')
        uid = secrets.token_urlsafe(24)
        hashed = hash_password(body.password)
        try:
            with db() as c:
                c.execute('INSERT INTO users VALUES(?,?,?,?,?,1,?)', (uid, body.name, body.username, hashed, 'user', datetime.now(timezone.utc).isoformat()))
        except sqlite3.IntegrityError: raise HTTPException(409, 'This username is unavailable. Sign in instead.')
        return create_session(uid, request, response)

    @app.post('/api/v1/auth/login')
    def login(body: Login, request: Request, response: Response):
        key = throttle(request, 'login')
        with db() as c: row = c.execute('SELECT * FROM users WHERE email=?', (body.username,)).fetchone()
        valid = verify_password(body.password, row['password_hash'] if row else _dummy_hash)
        if not valid or not row or not row['active']:
            raise HTTPException(401, 'Email or password was not accepted.')
        with db() as c: c.execute('DELETE FROM login_attempts WHERE client=?', (key,))
        return create_session(row['id'], request, response)

    @app.post('/api/v1/auth/logout')
    async def logout(request: Request, response: Response):
        try: key = session_hash(request)
        except HTTPException: key = None
        with db() as c:
            rooms = [r['id'] for r in c.execute('SELECT id FROM conversation_sessions WHERE auth_session_hash=?', (key,))] if key else []
            if key:
                c.execute('DELETE FROM auth_sessions WHERE token_hash=?', (key,))
                c.execute('DELETE FROM conversation_sessions WHERE auth_session_hash=?', (key,))
        response.delete_cookie(_cookie, httponly=True, secure=_secure, samesite='lax', path='/')
        await close_rooms(rooms)
        return {'authenticated': False}

    @app.get('/api/v1/auth/me')
    def me(uid: str = Depends(user)): return profile(uid)


def authorized_voice(uid, room):
    with _db() as c:
        row = c.execute('''SELECT 1 FROM conversation_sessions v JOIN users u ON u.id=v.user_id
          JOIN auth_sessions s ON s.token_hash=v.auth_session_hash AND s.user_id=v.user_id
          WHERE v.id=? AND v.user_id=? AND v.expires_at>? AND s.expires>? AND u.active=1''',
          (room, uid, datetime.now(timezone.utc).isoformat(), time.time())).fetchone()
    return bool(row)
