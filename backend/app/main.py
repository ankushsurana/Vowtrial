from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeTimedSerializer
from livekit import api
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
APP_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.getenv("VOWTRAIL_DB_PATH", str(APP_DIR / "vowtrail.db")))
if not DB_PATH.is_absolute():
    DB_PATH = APP_DIR / DB_PATH
USER_ID = "local-demo-user"
COOKIE = "vowtrail_session"
# A random per-process fallback keeps an unset local secret from making cookies forgeable.
serializer = URLSafeTimedSerializer(os.getenv("VOWTRAIL_SESSION_SECRET") or secrets.token_urlsafe(48), salt="vowtrail-session")
app = FastAPI(title="Vowtrail API", version="0.1.0")
PRODUCTION = os.getenv("VOWTRAIL_ENV") == "production"
FRONTEND_ORIGIN = os.getenv("FRONTEND_URL", "http://localhost:5175").rstrip("/")
ALLOWED_ORIGINS = [FRONTEND_ORIGIN] if PRODUCTION else [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 5174, 5175)]
if PRODUCTION:
    if not FRONTEND_ORIGIN.startswith("https://"):
        raise RuntimeError("Production requires an HTTPS FRONTEND_URL")
    if len(os.getenv("VOWTRAIL_SESSION_SECRET", "")) < 32 or len(os.getenv("VOWTRAIL_DEMO_PASSCODE", "")) < 16:
        raise RuntimeError("Production requires a private passcode (16+ characters) and session secret (32+ characters)")
    if not os.getenv("VOWTRAIL_DB_PATH", "").startswith("/"):
        raise RuntimeError("Production requires an absolute persistent database path")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])


@app.middleware("http")
async def protect_browser_requests(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and origin not in ALLOWED_ORIGINS:
        return JSONResponse(status_code=403, content={"detail": "Untrusted request origin."})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response



def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize() -> None:
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS login_attempts(client TEXT PRIMARY KEY,attempts INTEGER NOT NULL,reset_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS people(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,display_name TEXT NOT NULL,aliases TEXT NOT NULL DEFAULT '[]',relationship_type TEXT,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,name TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'active',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS commitments(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,person_id TEXT REFERENCES people(id) ON DELETE SET NULL,project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,title TEXT NOT NULL,due_at TEXT,timezone TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'open',modality TEXT NOT NULL DEFAULT 'firm',source_text TEXT NOT NULL,confirmation_state TEXT NOT NULL DEFAULT 'confirmed',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS graph_edges(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,source_type TEXT NOT NULL,source_id TEXT NOT NULL,relation_type TEXT NOT NULL,target_type TEXT NOT NULL,target_id TEXT NOT NULL,provenance TEXT NOT NULL,confidence_state TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(user_id,source_type,source_id,relation_type,target_type,target_id));
        CREATE TABLE IF NOT EXISTS activity_logs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,entity_type TEXT,entity_id TEXT,action TEXT NOT NULL,source TEXT NOT NULL,actor TEXT NOT NULL,details_json TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS pending_actions(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,action_type TEXT NOT NULL,payload_hash TEXT NOT NULL,payload_json TEXT NOT NULL,expires_at TEXT NOT NULL,confirmation_status TEXT NOT NULL DEFAULT 'pending',idempotency_key TEXT NOT NULL UNIQUE,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reminder_jobs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,commitment_id TEXT NOT NULL REFERENCES commitments(id) ON DELETE CASCADE,scheduled_at TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'scheduled',idempotency_key TEXT NOT NULL UNIQUE,attempts INTEGER NOT NULL DEFAULT 0,delivered_at TEXT);
        CREATE TABLE IF NOT EXISTS notifications(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,commitment_id TEXT,body TEXT NOT NULL,created_at TEXT NOT NULL,read_at TEXT);
        CREATE TABLE IF NOT EXISTS conversation_sessions(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,created_at TEXT NOT NULL,expires_at TEXT NOT NULL);
        """)


initialize()


def user(request: Request) -> str:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in to Vowtrail.")
    try:
        data = serializer.loads(token, max_age=60 * 60 * 12)
    except BadSignature:
        raise HTTPException(401, "Your session expired. Sign in again.")
    if data.get("uid") != USER_ID:
        raise HTTPException(401, "Invalid session.")
    return USER_ID


class Login(BaseModel):
    passcode: str = Field(min_length=1, max_length=256)


class CommitmentInput(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    due_at: datetime | None = None
    person_id: str | None = None
    project_id: str | None = None
    source_text: str = Field(min_length=1, max_length=2000)
    modality: str = Field(default="firm", pattern="^(firm|tentative)$")


class ActionInput(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    due_at: datetime | None = None
    person_id: str | None = None
    project_id: str | None = None
    source_text: str = Field(min_length=1, max_length=2000)


class CompleteInput(BaseModel):
    source: str = Field(default="voice", max_length=30)


class CommitmentPatch(BaseModel):
    title: str = Field(min_length=2, max_length=300)


class PersonInput(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    aliases: list[str] = Field(default_factory=list, max_length=20)
    relationship_type: str | None = Field(default=None, max_length=80)


class ProjectInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)


def record_activity(c: sqlite3.Connection, uid: str, entity_type: str, entity_id: str, action: str, details: dict[str, Any]) -> None:
    c.execute("INSERT INTO activity_logs VALUES(?,?,?,?,?,?,?,?,?)", (secrets.token_urlsafe(14), uid, entity_type, entity_id, action, "app", "user", json.dumps(details), now()))


@app.get("/api/v1/health")
def health():
    configured = all(os.getenv(key) for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"))
    return {"status": "ok", "voice_configured": configured, "timezone": os.getenv("VOWTRAIL_TIMEZONE", "Asia/Kolkata")}


@app.post("/api/v1/auth/login")
def login(body: Login, response: Response, request: Request):
    client = hashlib.sha256((request.client.host if request.client else "unknown").encode()).hexdigest()
    instant = time.time()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM login_attempts WHERE reset_at<?", (instant,))
        previous = c.execute("SELECT attempts FROM login_attempts WHERE client=?", (client,)).fetchone()
        if previous and previous["attempts"] >= 10:
            raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
        c.execute("INSERT INTO login_attempts VALUES(?,1,?) ON CONFLICT(client) DO UPDATE SET attempts=attempts+1", (client, instant+900))
    expected = os.getenv("VOWTRAIL_DEMO_PASSCODE", "")
    if not expected or not secrets.compare_digest(body.passcode, expected):
        raise HTTPException(401, "That passcode was not accepted.")
    with db() as c:
        c.execute("DELETE FROM login_attempts WHERE client=?", (client,))
    secure = PRODUCTION or os.getenv("VOWTRAIL_COOKIE_SECURE", "false").lower() == "true"
    response.set_cookie(COOKIE, serializer.dumps({"uid": USER_ID}), httponly=True, secure=secure, samesite="lax", max_age=43200, path="/")
    return {"authenticated": True}


@app.post("/api/v1/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, httponly=True, samesite="lax", path="/")
    return {"authenticated": False}


@app.get("/api/v1/auth/me")
def me(uid: str = Depends(user)):
    return {"authenticated": True, "display_name": "You", "timezone": os.getenv("VOWTRAIL_TIMEZONE", "Asia/Kolkata")}


@app.post("/api/v1/voice/sessions")
async def voice_session(uid: str = Depends(user)):
    if not all(os.getenv(k) for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")):
        raise HTTPException(503, "Voice service is not configured yet. Text mode is available.")
    sid = secrets.token_urlsafe(18)
    with db() as c:
        c.execute("INSERT INTO conversation_sessions VALUES(?,?,?,?)", (sid, uid, now(), (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
    token = api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"]).with_identity(uid).with_name("You").with_ttl(timedelta(hours=1)).with_grants(api.VideoGrants(room_join=True, room=sid, can_publish=True, can_subscribe=True))
    # Named agents require explicit dispatch. Dispatch before returning so the UI joins an assigned room.
    try:
        async with api.LiveKitAPI() as lk:
            await lk.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(agent_name="vowtrail", room=sid, metadata=json.dumps({"user_id": uid})))
    except Exception:
        with db() as c:
            c.execute("DELETE FROM conversation_sessions WHERE id=? AND user_id=?", (sid, uid))
        raise HTTPException(503, "The voice agent could not be reached. Please use text mode or try again.")
    return {"session_id": sid, "server_url": os.environ["LIVEKIT_URL"], "token": token.to_jwt(), "expires_in": 3600}


@app.delete("/api/v1/voice/sessions/{sid}")
async def close_voice_session(sid: str, uid: str = Depends(user)):
    with db() as c:
        row = c.execute("SELECT id FROM conversation_sessions WHERE id=? AND user_id=?", (sid, uid)).fetchone()
        if not row:
            return {"closed": True}
        c.execute("DELETE FROM conversation_sessions WHERE id=? AND user_id=?", (sid, uid))
    try:
        async with api.LiveKitAPI() as lk:
            await lk.room.delete_room(api.DeleteRoomRequest(room=sid))
    except Exception:
        # Session expiry on LiveKit still ends access if cleanup races a disconnect.
        pass
    return {"closed": True}


@app.get("/api/v1/commitments")
def commitments(uid: str = Depends(user)):
    with db() as c:
        rows = c.execute("SELECT c.*,p.display_name AS person_name,r.name AS project_name FROM commitments c LEFT JOIN people p ON p.id=c.person_id AND p.user_id=c.user_id LEFT JOIN projects r ON r.id=c.project_id AND r.user_id=c.user_id WHERE c.user_id=? ORDER BY CASE WHEN c.due_at IS NULL THEN 1 ELSE 0 END,c.due_at", (uid,)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/v1/commitments")
def create_commitment(body: CommitmentInput, uid: str = Depends(user)):
    raise HTTPException(409, "Direct commitment creation is disabled. Prepare the action and confirm its details first.")


def edge(c: sqlite3.Connection, uid: str, st: str, si: str, relation: str, tt: str, ti: str, provenance: str):
    c.execute("INSERT OR IGNORE INTO graph_edges VALUES(?,?,?,?,?,?,?,?,?,?)", (secrets.token_urlsafe(14), uid, st, si, relation, tt, ti, provenance[:500], "user_confirmed", now()))


@app.post("/api/v1/actions/commitments/prepare")
def prepare_action(body: ActionInput, uid: str = Depends(user)):
    return prepare_voice_candidate(uid, body)


def prepare_voice_candidate(uid: str, body: ActionInput) -> dict[str, Any]:
    # Conservative lexical guard for common uncertainty and negation markers. This is a safety backstop,
    # not a substitute for semantic interpretation; unclear cases must be reviewed by the user.
    if re.search(r"\b(maybe|might|perhaps|possibly|not sure|don't|do not|not yet|won't|will not|shouldn't|should not)\b", body.source_text, re.IGNORECASE):
        raise HTTPException(422, "This sounds tentative or negated. Clarify the intent before saving it as a commitment.")
    labels: dict[str, str | None] = {"person_name": None, "project_name": None}
    with db() as c:
        if body.person_id:
            person = c.execute("SELECT display_name FROM people WHERE id=? AND user_id=?", (body.person_id, uid)).fetchone()
            if not person:
                raise HTTPException(404, "Person not found.")
            labels["person_name"] = person["display_name"]
        if body.project_id:
            project = c.execute("SELECT name FROM projects WHERE id=? AND user_id=?", (body.project_id, uid)).fetchone()
            if not project:
                raise HTTPException(404, "Project not found.")
            labels["project_name"] = project["name"]
    payload = body.model_dump(mode="json")
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    aid = secrets.token_urlsafe(18)
    with db() as c:
        c.execute("INSERT INTO pending_actions VALUES(?,?,?,?,?,?,?,?,?)", (aid, uid, "create_commitment", digest, json.dumps(payload), (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(), "pending", secrets.token_urlsafe(24), now()))
    return {"action_id": aid, "payload_hash": digest, "expires_in": 300, "confirmation_required": True, "summary": payload | labels}


@app.post("/api/v1/actions/{action_id}/confirm")
def confirm_action(action_id: str, uid: str = Depends(user)):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT * FROM pending_actions WHERE id=? AND user_id=?", (action_id, uid)).fetchone()
        if not row or row["confirmation_status"] != "pending":
            raise HTTPException(409, "This action is unavailable or already used.")
        if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            c.execute("UPDATE pending_actions SET confirmation_status='expired' WHERE id=?", (action_id,))
            raise HTTPException(410, "This confirmation expired. Please review the action again.")
        payload = json.loads(row["payload_json"])
        if hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest() != row["payload_hash"]:
            raise HTTPException(409, "Action details changed. Please review them again.")
        c.execute("UPDATE pending_actions SET confirmation_status='confirmed' WHERE id=? AND confirmation_status='pending'", (action_id,))
        cid = secrets.token_urlsafe(14)
        c.execute("INSERT INTO commitments VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (cid, uid, payload.get("person_id"), payload.get("project_id"), payload["title"], payload.get("due_at"), os.getenv("VOWTRAIL_TIMEZONE", "Asia/Kolkata"), "open", "firm", payload["source_text"], "confirmed", now(), now()))
        record_activity(c, uid, "commitment", cid, "created", {"title": payload["title"], "confirmed": True})
        if payload.get("person_id"):
            edge(c, uid, "commitment", cid, "PROMISED_TO", "person", payload["person_id"], payload["source_text"])
        if payload.get("project_id"):
            edge(c, uid, "commitment", cid, "RELATED_TO", "project", payload["project_id"], payload["source_text"])
    return {"verified": True, "commitment_id": cid, "title": payload["title"], "status": "open"}


@app.post("/api/v1/commitments/{cid}/complete")
def complete(cid: str, body: CompleteInput, uid: str = Depends(user)):
    with db() as c:
        row = c.execute("SELECT id FROM commitments WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        if not row:
            raise HTTPException(404, "Commitment not found.")
        c.execute("UPDATE commitments SET status='completed_user_reported',updated_at=? WHERE id=? AND user_id=?", (now(), cid, uid))
        record_activity(c, uid, "commitment", cid, "completed_user_reported", {"source": body.source})
    return {"id": cid, "status": "completed_user_reported"}


@app.get("/api/v1/people")
def people(uid: str = Depends(user)):
    with db() as c:
        return [dict(x) | {"aliases": json.loads(x["aliases"])} for x in c.execute("SELECT * FROM people WHERE user_id=? ORDER BY display_name", (uid,)).fetchall()]


@app.post("/api/v1/people")
def add_person(body: PersonInput, uid: str = Depends(user)):
    pid = secrets.token_urlsafe(14)
    with db() as c:
        c.execute("INSERT INTO people VALUES(?,?,?,?,?,?)", (pid, uid, body.display_name.strip(), json.dumps(body.aliases), body.relationship_type, now()))
        record_activity(c, uid, "person", pid, "created", {"display_name": body.display_name})
    return {"id": pid, "display_name": body.display_name}


@app.get("/api/v1/projects")
def projects(uid: str = Depends(user)):
    with db() as c:
        return [dict(x) for x in c.execute("SELECT * FROM projects WHERE user_id=? ORDER BY name", (uid,)).fetchall()]


@app.post("/api/v1/projects")
def add_project(body: ProjectInput, uid: str = Depends(user)):
    pid = secrets.token_urlsafe(14)
    with db() as c:
        c.execute("INSERT INTO projects VALUES(?,?,?,?,?)", (pid, uid, body.name.strip(), "active", now()))
        record_activity(c, uid, "project", pid, "created", {"name": body.name})
    return {"id": pid, "name": body.name}


@app.get("/api/v1/graph/{entity_type}/{entity_id}")
def graph(entity_type: str, entity_id: str, uid: str = Depends(user)):
    if entity_type not in {"commitment", "person", "project"}:
        raise HTTPException(422, "Unknown graph entity type.")
    table = {"commitment": "commitments", "person": "people", "project": "projects"}[entity_type]
    with db() as c:
        if not c.execute(f"SELECT 1 FROM {table} WHERE id=? AND user_id=?", (entity_id, uid)).fetchone():
            raise HTTPException(404, "Record not found.")
        edges = c.execute("SELECT * FROM graph_edges WHERE user_id=? AND ((source_type=? AND source_id=?) OR (target_type=? AND target_id=?)) LIMIT 100", (uid, entity_type, entity_id, entity_type, entity_id)).fetchall()
    return [dict(x) for x in edges]


@app.get("/api/v1/activity")
def activity(uid: str = Depends(user)):
    with db() as c:
        rows = c.execute("SELECT * FROM activity_logs WHERE user_id=? ORDER BY created_at DESC LIMIT 100", (uid,)).fetchall()
    return [dict(x) | {"details": json.loads(x["details_json"])} for x in rows]


@app.get("/api/v1/memory")
def memory(uid: str = Depends(user)):
    with db() as c:
        return [dict(x) for x in c.execute("SELECT id,title,due_at,timezone,status,modality,source_text,confirmation_state,created_at FROM commitments WHERE user_id=? ORDER BY created_at DESC", (uid,)).fetchall()]


@app.patch("/api/v1/memory/{cid}")
def update_memory(cid: str, body: CommitmentPatch, uid: str = Depends(user)):
    with db() as c:
        row = c.execute("SELECT id,title FROM commitments WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        if not row:
            raise HTTPException(404, "Memory item not found.")
        c.execute("UPDATE commitments SET title=?,updated_at=? WHERE id=? AND user_id=?", (body.title.strip(), now(), cid, uid))
        record_activity(c, uid, "commitment", cid, "corrected", {"previous_title": row["title"], "title": body.title.strip()})
    return {"id": cid, "title": body.title.strip()}


@app.delete("/api/v1/memory/{cid}")
def delete_memory(cid: str, uid: str = Depends(user)):
    with db() as c:
        row = c.execute("SELECT id,title FROM commitments WHERE id=? AND user_id=?", (cid, uid)).fetchone()
        if not row:
            raise HTTPException(404, "Memory item not found.")
        c.execute("DELETE FROM graph_edges WHERE user_id=? AND ((source_type='commitment' AND source_id=?) OR (target_type='commitment' AND target_id=?))", (uid, cid, cid))
        c.execute("DELETE FROM commitments WHERE id=? AND user_id=?", (cid, uid))
        record_activity(c, uid, "commitment", cid, "deleted", {"title": row["title"]})
    return {"deleted": True}


@app.get("/api/v1/notifications")
def notifications(uid: str = Depends(user)):
    with db() as c:
        return [dict(x) for x in c.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 50", (uid,)).fetchall()]


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "The request could not be completed."})


from app.workspace import install_workspace
install_workspace(app, db, user, now, record_activity)

from app.relationships import install
install(app,db,user,now,record_activity,edge)

from app.recall import install as install_recall
install_recall(app,db,user)

@app.post('/api/v1/notifications/{nid}/read')
def read_notification(nid:str,uid:str=Depends(user)):
    with db() as c:
        if not c.execute('UPDATE notifications SET read_at=? WHERE id=? AND user_id=?',(now(),nid,uid)).rowcount:raise HTTPException(404,'Notification not found')
    return {'read':True}

from app.calendar import install_calendar
install_calendar(app, db, user, now, record_activity)

# Serve the built UI on the API origin in the deployment image.
static_dir = Path(os.getenv("VOWTRAIL_STATIC_DIR", str(APP_DIR.parent / "frontend" / "dist")))
if static_dir.is_dir():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="frontend")
