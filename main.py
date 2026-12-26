from __future__ import annotations

from typing import Literal
import html
import json
import mimetypes
import re
import secrets
import sqlite3
import threading
import university_sync
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
MAX_UPLOAD = 35 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".html", ".htm", ".csv", ".xlsx", ".png", ".jpg", ".jpeg", ".webp"}
RELEVANT_TERMS = ["تمرین", "تکلیف", "پروژه", "ددلاین", "deadline", "تحویل", "ارائه", "کلاس", "امتحان", "کوییز", "quiz", "assignment", "موعد", "جلسه", "لغو", "تعویق"]
APP_VERSION = (BASE_DIR / "static/version.txt").read_text(encoding="ascii").strip()
import dishes
import diagnostics
import auth, account, university, storage, management, mailer, time, food_booking_jobs
from storage import db, files, identity
from fastapi import Request
from contextlib import contextmanager

app = FastAPI(title="UniDesk Web", docs_url=None, redoc_url=None, openapi_url=None)
auth.install(app)
app.include_router(management.router)
import classroom
app.include_router(classroom.router)
import realtime
realtime.install(app)
app.include_router(dishes.router)
import food_plus, online, notifications, food_exchange, mobile_push
food_plus.install(app, __import__("sys").modules[__name__], hold_provider=food_exchange.reserved_request_slots)
online.install(app)
food_exchange.install(app, __import__("sys").modules[__name__])
notifications.install(app, __import__("sys").modules[__name__])
app.include_router(mobile_push.router)
import direct_transfer
direct_transfer.install(app, __import__("sys").modules[__name__])
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
_locks = {}
_guard = threading.Lock()

@contextmanager
def _food_change():
    user=identity.get()
    with _guard:
        if user in _locks:
            raise HTTPException(409, "درخواست قبلی هنوز تمام نشده است.")
        _locks[user]=True
    try:
        yield
    finally:
        with _guard:
            del _locks[user]

def insert_id(conn,query,params):
    return conn.execute(query+" RETURNING id",params).fetchone()["id"]

def now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def rowdict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row else None


def get_setting(key: str, default: str = "") -> str:
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if not row:
        return default
    return row["value"]


def set_setting(key: str, value: str) -> None:
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


class CourseIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    code: str = ""
    color: str = "#64748b"

class TaskIn(BaseModel):
    course_id: int | None = None
    title: str = Field(min_length=1, max_length=240)
    description: str = ""
    due_at: str | None = None
    status: str = "todo"

class TaskPatch(BaseModel):
    status: str | None = None
    title: str | None = None
    due_at: str | None = None
    course_id: int | None = None
    description: str | None = None

class NoteIn(BaseModel):
    course_id: int | None = None
    title: str = Field(min_length=1, max_length=240)
    kind: str = "note"
    content: str = ""

class ConvertInboxIn(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    due_at: str | None = None
    course_id: int | None = None
    description: str = ""

class ScheduleSessionIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    course_id: int | None = None
    day_of_week: int = Field(ge=0, le=6)
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    instructor: str = ""
    location: str = ""
    session_type: str = "normal"
    notes: str = ""

class CalendarEventIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    course_id: int | None = None
    starts_at: str
    ends_at: str
    location: str = ""
    recurrence: str = "none"  # none, daily, weekly, monthly
    recurrence_until: str | None = None  # inclusive YYYY-MM-DD
    color: str = "#8b80f8"

    @staticmethod
    def _parse(value: str, field_name: str) -> datetime:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            raise ValueError(f"فرمت {field_name} معتبر نیست")

    @classmethod
    def validate_payload(cls, payload: "CalendarEventIn") -> None:
        start = cls._parse(payload.starts_at, "زمان شروع")
        end = cls._parse(payload.ends_at, "زمان پایان")
        if end <= start:
            raise ValueError("زمان پایان باید بعد از زمان شروع باشد")
        if payload.recurrence not in {"none", "daily", "weekly", "monthly"}:
            raise ValueError("الگوی تکرار معتبر نیست")
        if payload.recurrence != "none":
            if not payload.recurrence_until:
                raise ValueError("برای رویداد تکرارشونده، تاریخ پایان تکرار را مشخص کن")
            try:
                until = datetime.fromisoformat(payload.recurrence_until).date()
            except (TypeError, ValueError):
                raise ValueError("تاریخ پایان تکرار معتبر نیست")
            if until < start.date():
                raise ValueError("تاریخ پایان تکرار نمی‌تواند قبل از تاریخ شروع باشد")

class ReminderPrefsIn(BaseModel):
    offsets: list[int] = Field(default_factory=lambda: [7, 3, 1, 0])

class BrowserImportIn(BaseModel):
    platform: str
    page_url: str = ""
    page_title: str = ""
    captured_at: str = ""
    courses: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    resources: list[dict[str, Any]] = Field(default_factory=list)
    messages: list[dict[str, Any]] = Field(default_factory=list)

class FoodMenuImportIn(BaseModel):
    platform: str = "aut_food"
    page_url: str = ""
    captured_at: str = ""
    items: list[dict[str, Any]] = Field(default_factory=list)
    venues_checked: list[str] = Field(default_factory=list)
    venue_errors: list[dict[str, Any]] = Field(default_factory=list)
    accessible_venues: list[str] = Field(default_factory=list)
    # Per-restaurant, per-week successful reads. Failed weeks must never erase older cached menus.
    week_ranges: list[dict[str, Any]] = Field(default_factory=list)
    range_start: str = ""
    range_end: str = ""
    person_group_id: str = ""
    wallet_id: str = "1"
    protocol: str = "legacy"

class FoodSelectionIn(BaseModel):
    service_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    meal_type: str
    item_ref: str

class FoodPreferencesIn(BaseModel):
    visible_venues: list[str] = Field(default_factory=lambda: list(FOOD_VENUES.keys()))

class ProfileIn(BaseModel):
    display_name: str = Field(default="", max_length=80)

class FoodRegistrationResultsIn(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)


@app.on_event("startup")
def startup() -> None:
    storage.initialize()
    online.start()
    notifications.start()


@app.on_event("shutdown")
def shutdown() -> None:
    notifications.stop()
    online.stop()


class ExperienceIn(BaseModel):
    theme: Literal["light", "dark"] | None = None
    guide: Literal["open", "closed"] | None = None


@app.post("/api/experience")
def save_experience(payload: ExperienceIn):
    if payload.theme:
        set_setting("ui_theme", payload.theme)
    if payload.guide:
        set_setting("ui_guide", payload.guide)
    return {"ok": True}


@app.get("/api/experience/sync")
def sync_times():
    stamps = {key: get_setting("last_sync_" + key) for key in ("food", "courses")}
    for key in ("food","courses"):
        if stamps[key] and get_setting("sync_partial_"+key)=="1":
            stamps[key+"_partial"]=True
    return stamps


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    page=(BASE_DIR/"dashboard.html").read_text(encoding="utf-8")
    mode = "hosted" if auth.remote or storage.URL else getattr(app.state, "desktop_mode", "direct")
    page = page.replace("UD_DESKTOP_MODE", mode)
    try:
        notes = (BASE_DIR/"static/releases.json").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        notes = "[]"
    page = page.replace("UD_RELEASES",html.escape(notes))
    theme = "light" if get_setting("ui_theme") == "light" else "dark"
    guide = get_setting("ui_guide") or ("closed" if get_setting("profile_name") or get_setting("linked_aut") else "open")
    page = page.replace("UD_THEME", theme).replace("GUIDE_VISIBILITY", "hidden" if guide == "closed" else "")
    member=request.state.member
    page=page.replace("AUT_VISIBILITY","" if account.enabled else "hidden").replace("HOSTED_INFO","hidden" if account.enabled else "")
    page=page.replace("SERVER_CONSENT", "" if auth.remote else "hidden").replace("AUT_DURATION", "حداکثر تا پایان نشست (۱۲ ساعت) در حافظهٔ سرور" if auth.remote else "حداکثر یک ساعت در حافظهٔ همین دستگاه")
    page=page.replace("ROLE_VISIBILITY","" if member["admin_flag"] else "hidden")
    page=page.replace("MAIL_VISIBILITY","" if mailer.enabled and not member["verified"] else "hidden")
    page=page.replace("MAIL_STATUS","ایمیل تأیید شده" if member["verified"] else "ایمیل تأیید نشده")
    return HTMLResponse(page.replace("UD_APP_VERSION",html.escape(APP_VERSION)).replace("PAGE_TOKEN",auth.csrf(storage.session_id.get()))
        .replace("EMAIL_TEXT",html.escape(request.state.email)))

@app.get("/sw.js")
def worker():
    return FileResponse(BASE_DIR/"static/sw.js",media_type="application/javascript")

@contextmanager
def observe(kind):
    management.require_feature("book" if kind=="change" else kind)
    start=time.monotonic()
    counts=[0,0]
    status=200
    try:
        yield counts
    except HTTPException as error:
        status=error.status_code
        raise
    except Exception:
        status=500
        raise
    finally:
        management.record(kind,round(1000*(time.monotonic()-start)),status,*counts)

@app.get("/api/health")
def health():
    return {"ok":True,"version":APP_VERSION}

@app.get("/api/overview")
def overview():
    with db() as c:
        courses = c.execute("SELECT * FROM courses ORDER BY name").fetchall()
        tasks = c.execute("""SELECT t.*, c.name AS course_name FROM tasks t LEFT JOIN courses c ON c.id=t.course_id
            WHERE t.status != 'done' ORDER BY CASE WHEN t.due_at IS NULL THEN 1 ELSE 0 END, t.due_at LIMIT 8""").fetchall()
        counts = {
            "tasks": c.execute("SELECT COUNT(*) n FROM tasks WHERE status!='done'").fetchone()["n"],
            "materials": c.execute("SELECT COUNT(*) n FROM materials").fetchone()["n"],
            "notes": c.execute("SELECT COUNT(*) n FROM notes").fetchone()["n"],
            "inbox": c.execute("SELECT COUNT(*) n FROM inbox WHERE reviewed=0").fetchone()["n"],
        }
    return {"courses": [dict(x) for x in courses], "tasks": [dict(x) for x in tasks], "counts": counts}


@app.get("/api/schedule")
def list_schedule():
    with db() as c:
        rows = c.execute("""SELECT s.*, c.name AS course_name, c.color AS course_color
            FROM schedule_sessions s LEFT JOIN courses c ON c.id=s.course_id
            ORDER BY s.day_of_week, s.start_time, s.id""").fetchall()
    return [dict(x) for x in rows]

@app.post("/api/schedule")
def create_schedule_session(payload: ScheduleSessionIn):
    if payload.end_time <= payload.start_time:
        raise HTTPException(400, "ساعت پایان باید بعد از ساعت شروع باشد")
    if payload.session_type not in {"normal", "makeup", "other"}:
        raise HTTPException(400, "نوع جلسه نامعتبر است")
    with db() as c:
        new_id = insert_id(c,"""INSERT INTO schedule_sessions
            (title,course_id,day_of_week,start_time,end_time,instructor,location,session_type,notes,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (payload.title.strip(), payload.course_id, payload.day_of_week, payload.start_time, payload.end_time,
             payload.instructor.strip(), payload.location.strip(), payload.session_type, payload.notes.strip(), now_iso()))
        row = c.execute("""SELECT s.*, c.name AS course_name, c.color AS course_color
            FROM schedule_sessions s LEFT JOIN courses c ON c.id=s.course_id WHERE s.id=?""", (new_id,)).fetchone()
    return dict(row)

@app.delete("/api/schedule/{session_id}")
def delete_schedule_session(session_id: int):
    with db() as c:
        cur = c.execute("DELETE FROM schedule_sessions WHERE id=?", (session_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "جلسه پیدا نشد")
    return {"ok": True}

@app.get("/api/events")
def list_calendar_events():
    with db() as c:
        rows = c.execute("""SELECT e.*, c.name AS course_name, c.color AS course_color
            FROM calendar_events e LEFT JOIN courses c ON c.id=e.course_id
            ORDER BY e.starts_at, e.id""").fetchall()
    return [dict(x) for x in rows]

@app.post("/api/events")
def create_calendar_event(payload: CalendarEventIn):
    try:
        CalendarEventIn.validate_payload(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    start = CalendarEventIn._parse(payload.starts_at, "زمان شروع")
    end = CalendarEventIn._parse(payload.ends_at, "زمان پایان")
    # Keep naive datetime-local strings as local wall-clock time; timezone-aware input is normalized to local time.
    starts_at = start.astimezone().replace(tzinfo=None).isoformat(timespec="minutes") if start.tzinfo else start.isoformat(timespec="minutes")
    ends_at = end.astimezone().replace(tzinfo=None).isoformat(timespec="minutes") if end.tzinfo else end.isoformat(timespec="minutes")
    with db() as c:
        new_id = insert_id(c,"""INSERT INTO calendar_events
            (course_id,title,description,starts_at,ends_at,location,recurrence,recurrence_until,color,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (payload.course_id, payload.title.strip(), payload.description.strip(), starts_at, ends_at,
             payload.location.strip(), payload.recurrence, payload.recurrence_until if payload.recurrence != "none" else None,
             payload.color if re.fullmatch(r"#[0-9a-fA-F]{6}", payload.color or "") else "#8b80f8", now_iso()))
        row = c.execute("""SELECT e.*, c.name AS course_name, c.color AS course_color
            FROM calendar_events e LEFT JOIN courses c ON c.id=e.course_id WHERE e.id=?""", (new_id,)).fetchone()
    return dict(row)

@app.delete("/api/events/{event_id}")
def delete_calendar_event(event_id: int):
    with db() as c:
        cur = c.execute("DELETE FROM calendar_events WHERE id=?", (event_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "رویداد پیدا نشد")
    return {"ok": True}

@app.get("/api/reminder-settings")
def get_reminder_settings():
    raw = get_setting("reminder_offsets", "7,3,1,0")
    try:
        offsets = sorted({int(x) for x in raw.split(",") if x.strip()} & {0, 1, 3, 7}, reverse=True)
    except ValueError:
        offsets = [7, 3, 1, 0]
    return {"offsets": offsets}

@app.put("/api/reminder-settings")
def put_reminder_settings(payload: ReminderPrefsIn):
    offsets = sorted({int(x) for x in payload.offsets} & {0, 1, 3, 7}, reverse=True)
    set_setting("reminder_offsets", ",".join(map(str, offsets)))
    return {"offsets": offsets}

@app.post("/api/reminders/check")
def check_reminders():
    prefs=dishes.options()
    now = datetime.now(_tehran_timezone())
    today = now.date()
    raw = get_setting("reminder_offsets", "7,3,1,0")
    try:
        offsets = {int(x) for x in raw.split(",") if x.strip()} & {0, 1, 3, 7}
    except ValueError:
        offsets = {7, 3, 1, 0}
    created = 0
    with db() as c:
        enabled=notifications.prefs().kinds
        if "meal" in enabled:created+=dishes.alert(c,now,prefs)
        rows = c.execute("SELECT id,title,due_at FROM tasks WHERE status!='done' AND due_at IS NOT NULL").fetchall()
        for task in rows if "deadline" in enabled else []:
            try:
                due = datetime.fromisoformat(str(task["due_at"]).replace("Z", "+00:00"))
                if due.tzinfo:
                    due = due.astimezone(now.tzinfo)
                else:
                    due = due.replace(tzinfo=now.tzinfo)
                if due<=now:
                    continue
                days_left = (due.date() - today).days
            except (TypeError, ValueError, OverflowError):
                continue
            if prefs.urgent and due-now<=timedelta(hours=2):
                count=c.execute("""INSERT OR IGNORE INTO task_reminders
                    (task_id,due_at,days_before,reminder_date,title,body,created_at)
                    VALUES(?,?,-1,?,?,?,?)""",
                    (task["id"],task["due_at"],str(due.date()),"کمتر از دو ساعت تا تحویل",
                    f"{task['title']} · ساعت {due:%H:%M} به وقت تهران",now.isoformat()))
                created+=count.rowcount
                continue
            if days_left not in offsets:
                continue
            if days_left == 0:
                title = "موعد تحویل امروز است"
                body = f"{task['title']} · مهلت امروز است."
            else:
                title = f"{days_left} روز تا ددلاین باقی مانده"
                body = f"{task['title']} · موعد تحویل: {due.strftime('%H:%M')}"
            cur = c.execute("""INSERT OR IGNORE INTO task_reminders
                (task_id,due_at,days_before,reminder_date,title,body,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (task["id"], task["due_at"], days_left, today.isoformat(), title, body, now_iso()))
            created += cur.rowcount
    return {"created":created,"reminders":list_reminders()}

@app.get("/api/reminders")
def list_reminders():
    with db() as c:
        rows=c.execute("""SELECT r.id,r.title,r.body,r.created_at,r.read_at,t.status AS task_status
            FROM task_reminders r JOIN tasks t ON t.id=r.task_id
            WHERE t.status!='done' AND t.due_at=r.due_at
            UNION ALL SELECT -id,title,body,created_at,read_at,'food' FROM meal_alerts
            ORDER BY created_at DESC LIMIT 100""").fetchall()
        extra=c.execute("SELECT id,kind,title,body,created_at,read_at FROM notification_events ORDER BY created_at DESC LIMIT 100").fetchall()
    return sorted([dict(x) for x in rows]+[dict(x,task_status="event") for x in extra],key=lambda r: notifications.timestamp(r["created_at"]),reverse=True)[:100]

@app.post("/api/reminders/{reminder_id}/read")
def read_reminder(reminder_id:str):
    if re.fullmatch(r'n-[a-f0-9]{32}',reminder_id):
        with db() as c:
            if not c.execute('UPDATE notification_events SET read_at=COALESCE(read_at,?) WHERE id=?',(now_iso(),reminder_id)).rowcount:raise HTTPException(404,'اعلان پیدا نشد')
        return {'ok':True}
    try:reminder_id=int(reminder_id)
    except ValueError:raise HTTPException(422,'شناسه نامعتبر')
    table="meal_alerts" if reminder_id<0 else "task_reminders"
    with db() as c:
        if not c.execute(f"UPDATE {table} SET read_at=COALESCE(read_at,?) WHERE id=?",(now_iso(),abs(reminder_id))).rowcount:
            raise HTTPException(404,"اعلان پیدا نشد")
    return {"ok":True}

@app.post("/api/reminders/read-all")
def read_all_reminders():
    with db() as c:
        for table in ("meal_alerts","task_reminders","notification_events"):
            c.execute(f"UPDATE {table} SET read_at=? WHERE read_at IS NULL",(now_iso(),))
    return {"ok":True}

@app.post("/api/reminders/dispatch")
def dispatch_desktop_reminders():
    out=[]
    now=datetime.now(_tehran_timezone())
    with db() as c:
        for table in ("meal_alerts","task_reminders"):
            extra="" if table=="meal_alerts" else " AND EXISTS (SELECT 1 FROM tasks t WHERE t.id=task_id AND t.status!='done' AND t.due_at=task_reminders.due_at)"
            datefield="alert_date" if table=="meal_alerts" else "reminder_date"
            rows=c.execute(f"""SELECT id,title,body,created_at FROM {table}
                WHERE desktop_sent_at IS NULL AND read_at IS NULL AND {datefield}>=? {extra}
                ORDER BY created_at DESC LIMIT 20""",(str(now.date()),)).fetchall()
            for row in rows:
                if c.execute(f"UPDATE {table} SET desktop_sent_at=? WHERE id=? AND desktop_sent_at IS NULL",(now_iso(),row["id"])).rowcount:
                    out.append(dict(row,id=-row["id"] if table=="meal_alerts" else row["id"]))
        for row in c.execute("SELECT id,title,body,created_at FROM notification_events WHERE read_at IS NULL AND desktop_sent_at IS NULL ORDER BY created_at DESC LIMIT 20").fetchall():
            if notifications.timestamp(row['created_at'])>=time.time()-86400 and c.execute('UPDATE notification_events SET desktop_sent_at=? WHERE id=? AND desktop_sent_at IS NULL',(now_iso(),row['id'])).rowcount:out.append(dict(row))
    return {"items":out}

@app.get("/api/courses")
def list_courses():
    with db() as c:
        return [dict(x) for x in c.execute("SELECT * FROM courses ORDER BY name").fetchall()]

@app.post("/api/courses")
def create_course(payload: CourseIn):
    with db() as c:
        new_id = insert_id(c,"INSERT INTO courses(name,code,color,created_at) VALUES(?,?,?,?)", (payload.name.strip(), payload.code.strip(), payload.color, now_iso()))
        return dict(c.execute("SELECT * FROM courses WHERE id=?", (new_id,)).fetchone())

@app.delete("/api/courses/{course_id}")
def delete_course(course_id: int):
    with db() as c:
        c.execute("DELETE FROM courses WHERE id=?", (course_id,))
    return {"ok": True}


@app.get("/api/tasks")
def list_tasks():
    with db() as c:
        rows = c.execute("SELECT t.*, c.name AS course_name FROM tasks t LEFT JOIN courses c ON c.id=t.course_id ORDER BY CASE WHEN t.due_at IS NULL THEN 1 ELSE 0 END, t.due_at").fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["attachments"] = [dict(a) for a in c.execute(
                "SELECT id,title,url FROM task_attachments WHERE task_id=? ORDER BY title", (item["id"],)
            ).fetchall()]
            result.append(item)
    return result

@app.post("/api/tasks")
def create_task(payload: TaskIn):
    if payload.status not in {"todo", "doing", "done"}:
        raise HTTPException(400, "وضعیت نامعتبر است")
    with db() as c:
        new_id = insert_id(c,"INSERT INTO tasks(course_id,title,description,due_at,status,source,created_at) VALUES(?,?,?,?,?,'manual',?)",
                        (payload.course_id, payload.title.strip(), payload.description, payload.due_at or None, payload.status, now_iso()))
        return dict(c.execute("SELECT * FROM tasks WHERE id=?", (new_id,)).fetchone())

@app.patch("/api/tasks/{task_id}")
def patch_task(task_id: int, payload: TaskPatch):
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in {"todo", "doing", "done"}:
        raise HTTPException(400, "وضعیت نامعتبر است")
    if not data:
        return {"ok": True}
    with db() as c:
        exists = c.execute("SELECT id FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "تمرین پیدا نشد")
        sets = ",".join(f"{k}=?" for k in data)
        c.execute(f"UPDATE tasks SET {sets} WHERE id=?", (*data.values(), task_id))
    return {"ok": True}

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    with db() as c:
        c.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    return {"ok": True}


@app.get("/api/materials")
def list_materials():
    with db() as c:
        rows = c.execute("SELECT m.*, c.name AS course_name FROM materials m LEFT JOIN courses c ON c.id=m.course_id ORDER BY uploaded_at DESC").fetchall()
    return [dict(x) for x in rows]

@app.post("/api/materials")
async def upload_material(file: UploadFile = File(...), title: str = Form(""), kind: str = Form("other"), course_id: str = Form("")):
    original = Path(file.filename or "file")
    ext = original.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "این نوع فایل در نسخه فعلی پشتیبانی نمی‌شود")
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "حداکثر حجم فایل ۳۵ مگابایت است")
    safe_name = re.sub(r"[^\w.\-آ-ی]+", "_", original.name, flags=re.UNICODE)[:100] or "file" + ext
    stored = secrets.token_hex(12) + ext
    target = files() / stored
    if sum(f.stat().st_size for f in files().iterdir() if f.is_file())+len(content)>256*1024**2:
        raise HTTPException(413,"فضای ۲۵۶ مگابایتی فایل‌ها پر است.")
    target.write_bytes(content)
    extracted = ""
    cid = int(course_id) if course_id.isdigit() else None
    with db() as c:
        new_id = insert_id(c,"INSERT INTO materials(course_id,title,kind,filename,stored_name,mime,size,extracted_text,uploaded_at) VALUES(?,?,?,?,?,?,?,?,?)",
                        (cid, title.strip() or original.stem, kind, safe_name, stored, file.content_type or mimetypes.guess_type(safe_name)[0] or "application/octet-stream", len(content), extracted[:1_000_000], now_iso()))
        result = dict(c.execute("SELECT * FROM materials WHERE id=?", (new_id,)).fetchone())
    return result

@app.get("/files/{stored_name}")
def get_file(stored_name: str):
    if Path(stored_name).name != stored_name:
        raise HTTPException(400, "نام فایل نامعتبر است")
    with db() as c:
        row = c.execute("SELECT * FROM materials WHERE stored_name=?", (stored_name,)).fetchone()
    path = files() / stored_name
    if not row or not path.exists():
        raise HTTPException(404, "فایل پیدا نشد")
    return FileResponse(path, media_type="application/octet-stream", filename=row["filename"])

@app.get("/api/course-resources")
def list_course_resources():
    with db() as c:
        rows = c.execute("""SELECT r.*, c.name AS course_name FROM course_resources r
            LEFT JOIN courses c ON c.id=r.course_id ORDER BY c.name, r.title""").fetchall()
    return [dict(x) for x in rows]


@app.delete("/api/materials/{material_id}")
def delete_material(material_id: int):
    with db() as c:
        row = c.execute("SELECT stored_name FROM materials WHERE id=?", (material_id,)).fetchone()
        if not row:
            raise HTTPException(404, "فایل پیدا نشد")
        c.execute("DELETE FROM materials WHERE id=?", (material_id,))
    try:
        (files() / row["stored_name"]).unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True}


@app.get("/api/notes")
def list_notes():
    with db() as c:
        rows = c.execute("SELECT n.*, c.name AS course_name FROM notes n LEFT JOIN courses c ON c.id=n.course_id ORDER BY updated_at DESC").fetchall()
    return [dict(x) for x in rows]

@app.post("/api/notes")
def create_note(payload: NoteIn):
    if payload.kind not in {"note", "lesson_summary", "presentation_summary"}:
        raise HTTPException(400, "نوع یادداشت نامعتبر است")
    with db() as c:
        new_id = insert_id(c,"INSERT INTO notes(course_id,title,kind,content,updated_at) VALUES(?,?,?,?,?)", (payload.course_id, payload.title.strip(), payload.kind, payload.content, now_iso()))
        return dict(c.execute("SELECT * FROM notes WHERE id=?", (new_id,)).fetchone())

@app.put("/api/notes/{note_id}")
def update_note(note_id: int, payload: NoteIn):
    with db() as c:
        cur = c.execute("UPDATE notes SET course_id=?,title=?,kind=?,content=?,updated_at=? WHERE id=?", (payload.course_id, payload.title.strip(), payload.kind, payload.content, now_iso(), note_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "یادداشت پیدا نشد")
    return {"ok": True}

@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int):
    with db() as c:
        c.execute("DELETE FROM notes WHERE id=?", (note_id,))
    return {"ok": True}


@app.get("/api/inbox")
def list_inbox():
    with db() as c:
        rows = c.execute("SELECT * FROM inbox ORDER BY reviewed ASC, message_at DESC, id DESC LIMIT 300").fetchall()
    return [dict(x) for x in rows]

@app.patch("/api/inbox/{inbox_id}/review")
def review_inbox(inbox_id: int):
    with db() as c:
        c.execute("UPDATE inbox SET reviewed=1 WHERE id=?", (inbox_id,))
    return {"ok": True}

@app.post("/api/inbox/{inbox_id}/to-task")
def inbox_to_task(inbox_id: int, payload: ConvertInboxIn):
    with db() as c:
        msg = c.execute("SELECT * FROM inbox WHERE id=?", (inbox_id,)).fetchone()
        if not msg:
            raise HTTPException(404, "پیام پیدا نشد")
        new_id = insert_id(c,"INSERT INTO tasks(course_id,title,description,due_at,status,source,source_ref,created_at) VALUES(?,?,?,?,?,'group',?,?)",
                        (payload.course_id, payload.title.strip(), payload.description or msg["text"], payload.due_at or None, "todo", f"inbox:{inbox_id}", now_iso()))
        c.execute("UPDATE inbox SET reviewed=1 WHERE id=?", (inbox_id,))
        return dict(c.execute("SELECT * FROM tasks WHERE id=?", (new_id,)).fetchone())


@app.get("/api/settings")
def read_settings():
    return {}

def _save_browser(payload: BrowserImportIn):
    platform = (payload.platform or "").strip().lower()
    if platform not in {"aut_moodle", "telegram", "bale"}:
        raise HTTPException(400, "نوع صفحه پشتیبانی نمی‌شود")

    added_courses = 0
    imported_tasks = 0
    added_tasks = 0
    updated_tasks = 0
    imported_resources = 0
    imported_messages = 0
    course_ids: dict[str, int] = {}

    with db() as conn:
        # Courses are matched by Moodle's stable course id where available.
        for item in payload.courses[:100]:
            name = re.sub(r"\s+", " ", str(item.get("name") or "")).strip()[:160]
            external_id = str(item.get("external_id") or "").strip()[:80]
            if not name:
                continue
            code = f"AUT-{external_id}" if platform == "aut_moodle" and external_id.isdigit() else (f"EXT-{external_id}" if external_id else "")
            row = conn.execute("SELECT id FROM courses WHERE code=? AND code!='' LIMIT 1", (code,)).fetchone() if code else None
            if row:
                local_id = int(row["id"])
                conn.execute("UPDATE courses SET name=? WHERE id=?", (name, local_id))
            else:
                row = conn.execute("SELECT id FROM courses WHERE name=? AND (COALESCE(code,'')='' OR ?='') LIMIT 1", (name, code)).fetchone()
                if row:
                    local_id = int(row["id"])
                    if code:
                        conn.execute("UPDATE courses SET code=? WHERE id=?", (code, local_id))
                else:
                    new_id = insert_id(conn,"INSERT INTO courses(name,code,color,created_at) VALUES(?,?,?,?)", (name, code, "#64748b", now_iso()))
                    local_id = int(new_id)
                    added_courses += 1
            if external_id:
                course_ids[external_id] = local_id

        # A direct assignment-page capture may carry its course metadata only on that page.
        for task in payload.tasks[:250]:
            course_external_id = str(task.get("course_external_id") or "").strip()[:80]
            course_name = re.sub(r"\s+", " ", str(task.get("course_name") or "")).strip()[:160]
            course_id = course_ids.get(course_external_id)
            if course_id is None and course_name:
                row = conn.execute("SELECT id FROM courses WHERE name=? LIMIT 1", (course_name,)).fetchone()
                if row:
                    course_id = int(row["id"])
                else:
                    code = f"AUT-{course_external_id}" if platform == "aut_moodle" and course_external_id.isdigit() else ""
                    new_id = insert_id(conn,"INSERT INTO courses(name,code,color,created_at) VALUES(?,?,?,?)", (course_name, code, "#64748b", now_iso()))
                    course_id = int(new_id)
                    added_courses += 1
                if course_external_id:
                    course_ids[course_external_id] = course_id

            external_id = str(task.get("external_id") or "").strip()[:100]
            title = re.sub(r"\s+", " ", str(task.get("title") or "")).strip()[:240]
            if not external_id or not title:
                continue
            due_label = str(task.get("due_label") or "").strip()[:300]
            due_at = str(task.get("due_at") or "").strip() or None
            if not due_at and due_label:
                due_at, _ = _parse_aut_datetime([], f"مهلت: {due_label}")
            description = str(task.get("description") or "").strip()[:5000]
            source_url = str(task.get("url") or "").strip()[:1000]
            if source_url and source_url not in description:
                description = (description + "\n\n" if description else "") + "لینک در سامانه دانشگاه: " + source_url
            if due_label and due_label not in description:
                description = (description + "\n\n" if description else "") + "موعد درج‌شده در سایت: " + due_label

            source_ref = f"aut-moodle:{external_id}" if platform == "aut_moodle" else f"browser:{platform}:task:{external_id}"
            existing = conn.execute("SELECT id FROM tasks WHERE source_ref=?", (source_ref,)).fetchone()
            conn.execute(
                "INSERT INTO tasks(course_id,title,description,due_at,status,source,source_ref,created_at) VALUES(?,?,?,?,?,'aut_moodle',?,?) "
                "ON CONFLICT(source_ref) DO UPDATE SET course_id=COALESCE(excluded.course_id,tasks.course_id),title=excluded.title,description=excluded.description,due_at=COALESCE(excluded.due_at,tasks.due_at)",
                (course_id, title, description, due_at, "todo", source_ref, now_iso()),
            )
            if existing:
                updated_tasks += 1
            else:
                added_tasks += 1
            imported_tasks += 1

            # Keep assignment attachments attached to their own task (not only in the global resource list).
            saved_task = conn.execute("SELECT id FROM tasks WHERE source_ref=?", (source_ref,)).fetchone()
            if saved_task and platform == "aut_moodle":
                task_id = int(saved_task["id"])
                for file_item in (task.get("files") or [])[:40]:
                    file_url = str(file_item.get("url") or "").strip()[:1800]
                    file_title = re.sub(r"\s+", " ", str(file_item.get("title") or "")).strip()[:240]
                    # Moodle task files must stay on the university's own host.
                    if not file_title or not file_url.startswith("https://courses.aut.ac.ir/"):
                        continue
                    import hashlib
                    file_digest = hashlib.sha256(file_url.encode("utf-8")).hexdigest()[:20]
                    file_ref = f"{source_ref}:file:{file_digest}"
                    conn.execute(
                        "INSERT INTO task_attachments(task_id,title,url,source_ref,created_at) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(source_ref) DO UPDATE SET title=excluded.title,url=excluded.url",
                        (task_id, file_title, file_url, file_ref, now_iso()),
                    )

        # Save Moodle resource/lecture/presentation links separately from uploaded local files.
        for item in payload.resources[:500]:
            title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()[:240]
            url = str(item.get("url") or "").strip()[:1500]
            external_id = str(item.get("external_id") or "").strip()[:100]
            course_external_id = str(item.get("course_external_id") or "").strip()[:80]
            if not title or not url or not url.startswith("https://courses.aut.ac.ir/"):
                continue
            course_id = course_ids.get(course_external_id)
            kind = str(item.get("kind") or "resource")[:40]
            source_ref = f"aut-moodle-resource:{external_id}" if external_id else f"aut-moodle-resource-url:{secrets.token_hex(10)}"
            conn.execute(
                "INSERT INTO course_resources(course_id,title,kind,url,source_ref,updated_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(source_ref) DO UPDATE SET course_id=COALESCE(excluded.course_id,course_resources.course_id),title=excluded.title,kind=excluded.kind,url=excluded.url,updated_at=excluded.updated_at",
                (course_id, title, kind, url, source_ref, now_iso()),
            )
            imported_resources += 1

        # Only messages matching university/task keywords are stored in the inbox.
        if platform in {"telegram", "bale"}:
            for item in payload.messages[:500]:
                text_value = str(item.get("text") or "").strip()[:5000]
                if not text_value or not is_relevant(text_value):
                    continue
                chat_id = str(item.get("chat_id") or payload.page_url or "current-chat")[:240]
                message_id = str(item.get("message_id") or secrets.token_hex(12))[:160]
                chat_title = str(item.get("chat_title") or payload.page_title or "گفت‌وگوی باز")[:240]
                sender = str(item.get("sender") or "")[:160]
                message_at = str(item.get("message_at") or "")[:80] or None
                safe_raw = {"source": "chrome_extension", "page_url": payload.page_url[:1000]}
                cur = conn.execute(
                    "INSERT OR IGNORE INTO inbox(platform,chat_id,chat_title,sender,message_id,text,message_at,important,raw_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (platform, chat_id, chat_title, sender, message_id, text_value, message_at, 1, json.dumps(safe_raw, ensure_ascii=False), now_iso()),
                )
                imported_messages += cur.rowcount

    return {
        "ok": True,
        "courses_added": added_courses,
        "tasks_imported": imported_tasks,
        "tasks_added": added_tasks,
        "tasks_updated": updated_tasks,
        "resources_imported": imported_resources,
        "messages_imported": imported_messages,
        "message": f"ورود اطلاعات انجام شد: {added_courses} درس جدید، {added_tasks} تمرین جدید، {updated_tasks} تمرین به‌روزشده، {imported_resources} منبع و {imported_messages} پیام مرتبط.",
    }


# Catalog is based on the restaurant <select> captured from AUT Food.
# Restaurant availability is still account/person-group specific; the extension
# only imports options actually present in the currently loaded select element.
FOOD_VENUES = {
    "polyfood_brothers2": "پلی‌فود برادران ۲ (سلف بالای اساتید)",
    "polyfood_takeaway": "رستوران پلی‌فود - بیرون‌بر برادران",
    "polyfood_sisters_takeaway": "رستوران پلی‌فود - بیرون‌بر خواهران",
    "polyfood_sisters": "رستوران پلی‌فود - خواهران",
    "polyfood": "رستوران پلی‌فود - برادران",
    "klana": "رستوران کلانا (Klana)",
    "toranj": "سلف برادران دانشگاه",
    "brothers_west_takeaway": "سلف بیرون‌بر برادران (ضلع غربی دانشکده نساجی)",
    "sisters_takeaway": "سلف بیرون‌بر خواهران (جنب سلف مشاهیر)",
    "naser": "سلف خوابگاه موقوفه ناصرالاسلامی",
    "sisters_university": "سلف خواهران دانشگاه (وعده ناهار: سلف مشاهیر)",
    "sisters_naft": "سلف خواهران نفت",
    "brothers_dorm_dinner": "سلف شام خوابگاه برادران",
    "sisters_dorm_dinner": "سلف شام خوابگاه خواهران",
    "clean_food": "کلین فود (Clean Food)",
}
FOOD_RESTAURANT_IDS = {
    "polyfood_brothers2": "15", "polyfood_takeaway": "23", "polyfood_sisters_takeaway": "29",
    "polyfood_sisters": "28", "polyfood": "14", "klana": "30", "toranj": "1",
    "brothers_west_takeaway": "18", "sisters_takeaway": "19", "naser": "4",
    "sisters_university": "5", "sisters_naft": "22", "brothers_dorm_dinner": "3",
    "sisters_dorm_dinner": "9", "clean_food": "2",
}


def _tehran_timezone():
    """Return Tehran timezone; Windows may lack the IANA database unless tzdata is installed."""
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        return ZoneInfo("Asia/Tehran")
    except ZoneInfoNotFoundError:
        # Iran currently uses a fixed UTC+03:30 offset year-round. Keep the local
        # food-planning API usable on Windows even before tzdata can be installed.
        return timezone(timedelta(hours=3, minutes=30), name="IRST")


def _food_week_start(value: str) -> date | None:
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
        # Python weekday: Monday=0; Persian week starts Saturday.
        return day - timedelta(days=(day.weekday() + 2) % 7)
    except (TypeError, ValueError):
        return None


@app.get("/api/food/menu")
def get_food_menu():
    with db() as conn:
        items = [dict(r) for r in conn.execute(
            "SELECT * FROM food_menu_items ORDER BY service_date, CASE meal_type WHEN 'lunch' THEN 0 ELSE 1 END, restaurant_key, food_name"
        ).fetchall()]
        selections = [dict(r) for r in conn.execute(
            "SELECT * FROM food_selections ORDER BY service_date DESC, meal_type"
        ).fetchall()]
        changes = [dict(r) for r in conn.execute("SELECT * FROM food_changes")]
        syncs = [dict(r) for r in conn.execute(
            "SELECT * FROM food_sync_status ORDER BY restaurant_key"
        ).fetchall()]
    for row in items+selections:
        row["dish_key"]=dishes.key(row["food_name"])
    grouped: dict[str, dict[str, Any]] = {}
    for item in items:
        start = _food_week_start(item.get("service_date", ""))
        if not start:
            continue
        key = start.isoformat()
        current = grouped.setdefault(key, {"week_start": key, "week_end": (start + timedelta(days=6)).isoformat(), "item_count": 0, "dates": set()})
        current["item_count"] += 1
        current["dates"].add(item["service_date"])
    available_weeks = [
        {**week, "dates_count": len(week["dates"]), "dates": sorted(week["dates"])}
        for _, week in sorted(grouped.items())
    ]
    return {"token_edit":get_setting("food_portal_protocol")=="token","items": items, "selections": selections, "changes":changes, "syncs": syncs, "venues": {**FOOD_VENUES, **{i["restaurant_key"]: i["restaurant_name"] for i in items if i["restaurant_key"].startswith("aut_")}}, "available_weeks": available_weeks}


def _save_menu(payload: FoodMenuImportIn):
    page = urlparse(payload.page_url)
    if payload.platform != "aut_food" or page.scheme != "https" or page.hostname != "food.aut.ac.ir":
        raise HTTPException(400, "صفحه سامانه تغذیه دانشگاه شناسایی نشد")

    venue_names = dict(FOOD_VENUES)
    for row in payload.items:
        key = row.get("restaurant_key")
        expected = university_sync.restaurant_id(key, FOOD_RESTAURANT_IDS)
        if expected and expected == str(row.get("restaurant_id")):
            venue_names.setdefault(key, str(row.get("restaurant_name") or key)[:120])
    allowed_venues = set(venue_names)
    checked = [v for v in payload.venues_checked if v in allowed_venues]
    successful_ranges: list[dict[str, str]] = []
    for candidate in payload.week_ranges[:64]:
        venue = str(candidate.get("restaurant_key") or "").strip()
        start = str(candidate.get("range_start") or "").strip()
        end = str(candidate.get("range_end") or "").strip()
        if venue not in allowed_venues or not start or not end:
            continue
        try:
            start_date = datetime.strptime(start, "%Y-%m-%d").date()
            end_date = datetime.strptime(end, "%Y-%m-%d").date()
        except ValueError:
            continue
        if end_date < start_date or (end_date - start_date).days > 8:
            continue
        successful_ranges.append({
            "restaurant_key": venue,
            "week_key": str(candidate.get("week_key") or "")[:24],
            "week_label": str(candidate.get("week_label") or "")[:40],
            "range_start": start,
            "range_end": end,
        })
    if not checked and successful_ranges:
        checked = sorted({x["restaurant_key"] for x in successful_ranges})
    if not checked:
        raise HTTPException(400, "هیچ‌یک از رستوران‌های موردنظر از سامانه دریافت نشد")

    cleaned_items: list[dict[str, Any]] = []
    invalid_restaurant_keys: set[str] = set()
    for item in payload.items[:3000]:
        service_date = str(item.get("service_date") or "").strip()
        try:
            datetime.strptime(service_date, "%Y-%m-%d")
        except ValueError:
            continue
        meal_type = str(item.get("meal_type") or "").strip()
        restaurant_key = str(item.get("restaurant_key") or "").strip()
        food_name = re.sub(r"\s+", " ", str(item.get("food_name") or "")).strip()[:220]
        if meal_type not in {"lunch", "dinner"} or restaurant_key not in allowed_venues or not food_name:
            continue
        if str(item.get("restaurant_id") or "").strip() != university_sync.restaurant_id(restaurant_key, FOOD_RESTAURANT_IDS):
            invalid_restaurant_keys.add(restaurant_key)
            continue
        if successful_ranges and not any(
            r["restaurant_key"] == restaurant_key and r["range_start"] <= service_date <= r["range_end"]
            for r in successful_ranges
        ):
            continue
        try:
            price_value = max(0, int(item.get("price_value") or 0))
        except (TypeError, ValueError):
            price_value = 0
        cleaned_items.append({
            "service_date": service_date,
            "meal_type": meal_type,
            "restaurant_key": restaurant_key,
            "restaurant_name": re.sub(r"\s+", " ", str(item.get("restaurant_name") or venue_names[restaurant_key])).strip()[:180] or venue_names[restaurant_key],
            "meal_site": re.sub(r"\s+", " ", str(item.get("meal_site") or "")).strip()[:100],
            "restaurant_id": str(item.get("restaurant_id") or "")[:20],
            "food_name": food_name,
            "price_value": price_value,
            "price_label": str(item.get("price_label") or "").strip()[:40],
            "is_reserved": 1 if item.get("is_reserved") else 0,
            "is_selectable": 1 if item.get("is_selectable") else 0,
            # Only reservation item metadata is stored; browser cookies and auth tokens are never accepted.
            "reservation_id": str(item.get("reservation_id") or "")[:500],
            "data_precount": max(0, min(20, int(item.get("data_precount") or 0))) if str(item.get("data_precount") or "0").isdigit() else 0,
            "data_food_options": str(item.get("data_food_options") or "")[:1200],
            "diet_food_id": str(item.get("diet_food_id") or "")[:180],
            "person_group_id": str(payload.person_group_id or "")[:20],
            "wallet_id": str(payload.wallet_id or "1")[:20],
        })

    # Do not delete previously imported menus for a restaurant if the incoming
    # payload contains a mismatched restaurant ID/key pair.
    if invalid_restaurant_keys:
        successful_ranges = [r for r in successful_ranges if r["restaurant_key"] not in invalid_restaurant_keys]
        checked = [v for v in checked if v not in invalid_restaurant_keys]
        if not checked:
            raise HTTPException(400, "شناسه رستوران با نام آن هم‌خوانی ندارد؛ صفحه رزرو را دوباره از افزونه همگام‌سازی کن.")

    dates = [x["service_date"] for x in cleaned_items]
    range_start = payload.range_start or (min(dates) if dates else "")
    range_end = payload.range_end or (max(dates) if dates else "")
    if range_start and range_end:
        try:
            datetime.strptime(range_start, "%Y-%m-%d")
            datetime.strptime(range_end, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(400, "بازه زمانی منو معتبر نیست")

    import hashlib
    now = now_iso()
    added = 0
    official_count = 0
    # Store non-secret selectors used for later reservation requests. No login/session data is saved.
    set_setting("food_portal_protocol", "token" if payload.protocol == "token" else "legacy")
    if re.fullmatch(r"(?:[0-9]{1,20}|g[a-f0-9]{16})", payload.person_group_id):
        set_setting("food_person_group_id", str(payload.person_group_id)[:20])
    if re.fullmatch(r"(?:[0-9]{1,20}|w[a-f0-9]{16})", payload.wallet_id):
        set_setting("food_wallet_id", str(payload.wallet_id)[:20])
    with db() as conn:
        # Delete only date ranges that were successfully read for a specific restaurant.
        # This keeps next week's previously imported menu intact if that week's read fails.
        if successful_ranges:
            for loaded in successful_ranges:
                conn.execute(
                    "DELETE FROM food_menu_items WHERE restaurant_key=? AND service_date BETWEEN ? AND ?",
                    (loaded["restaurant_key"], loaded["range_start"], loaded["range_end"]),
                )
        elif range_start and range_end:
            # Backward compatibility for older 0.9 extensions.
            for venue in checked:
                conn.execute(
                    "DELETE FROM food_menu_items WHERE restaurant_key=? AND service_date BETWEEN ? AND ?",
                    (venue, range_start, range_end),
                )
        for item in cleaned_items:
            digest = hashlib.sha256(
                f"{item['service_date']}|{item['meal_type']}|{item['restaurant_key']}|{item['food_name']}|{item['price_value']}".encode("utf-8")
            ).hexdigest()[:24]
            source_ref = f"foodaut:{digest}"
            conn.execute(
                """INSERT INTO food_menu_items
                (source_ref,service_date,meal_type,restaurant_key,restaurant_name,meal_site,restaurant_id,food_name,price_value,price_label,is_reserved,is_selectable,synced_at,reservation_id,data_precount,data_food_options,diet_food_id,person_group_id,wallet_id)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_ref) DO UPDATE SET
                  restaurant_name=excluded.restaurant_name,meal_site=excluded.meal_site,restaurant_id=excluded.restaurant_id,
                  price_value=excluded.price_value,price_label=excluded.price_label,is_reserved=excluded.is_reserved,
                  is_selectable=excluded.is_selectable,synced_at=excluded.synced_at,
                  reservation_id=excluded.reservation_id,data_precount=excluded.data_precount,data_food_options=excluded.data_food_options,
                  diet_food_id=excluded.diet_food_id,person_group_id=excluded.person_group_id,wallet_id=excluded.wallet_id""",
                (source_ref,item["service_date"],item["meal_type"],item["restaurant_key"],item["restaurant_name"],item["meal_site"],item["restaurant_id"],item["food_name"],item["price_value"],item["price_label"],item["is_reserved"],item["is_selectable"],now,item["reservation_id"],item["data_precount"],item["data_food_options"],item["diet_food_id"],item["person_group_id"],item["wallet_id"]),
            )
            item["source_ref"] = source_ref
            added += 1

        # Reconcile the official checked state in the portal for each imported date/meal.
        meal_groups = {(x["service_date"], x["meal_type"]) for x in cleaned_items}
        for service_date, meal_type in meal_groups:
            reserved = [x for x in cleaned_items if x["service_date"] == service_date and x["meal_type"] == meal_type and x["is_reserved"]]
            existing = conn.execute(
                "SELECT * FROM food_selections WHERE service_date=? AND meal_type=?", (service_date, meal_type)
            ).fetchone()
            if reserved:
                # One official booking is expected per meal. Preserve the first if the page reports multiple.
                chosen = reserved[0]
                conn.execute(
                    """INSERT INTO food_selections
                    (service_date,meal_type,item_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,status,is_official_reserved,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,'reserved',1,?)
                    ON CONFLICT(service_date,meal_type) DO UPDATE SET
                    item_ref=excluded.item_ref,restaurant_key=excluded.restaurant_key,restaurant_name=excluded.restaurant_name,
                    meal_site=excluded.meal_site,food_name=excluded.food_name,price_value=excluded.price_value,
                    status='reserved',is_official_reserved=1,registration_message='',updated_at=excluded.updated_at""",
                    (service_date,meal_type,chosen["source_ref"],chosen["restaurant_key"],chosen["restaurant_name"],chosen["meal_site"],chosen["food_name"],chosen["price_value"],now),
                )
                conn.execute("DELETE FROM food_changes WHERE service_date=? AND meal_type=? AND original_ref<>?",
                             (service_date,meal_type,chosen["source_ref"]))
                official_count += 1
            elif existing and existing["is_official_reserved"] and any(
                x["service_date"] == service_date and x["meal_type"] == meal_type
                and x["restaurant_key"] == existing["restaurant_key"] and x["food_name"] == existing["food_name"]
                and (x["reservation_id"] or (payload.protocol=="token" and x["source_ref"]==existing["item_ref"])) for x in cleaned_items
            ):
                # A cancelled booking must never become an order for the old meal.
                change = conn.execute("SELECT item_ref FROM food_changes WHERE service_date=? AND meal_type=?", (service_date,meal_type)).fetchone()
                conn.execute("DELETE FROM food_changes WHERE service_date=? AND meal_type=?", (service_date,meal_type))
                conn.execute("DELETE FROM food_selections WHERE service_date=? AND meal_type=?", (service_date,meal_type))
                if change:
                    conn.execute("""INSERT INTO food_selections
                        (service_date,meal_type,item_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,status,is_official_reserved,updated_at)
                        SELECT service_date,meal_type,source_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,'planned',0,?
                        FROM food_menu_items WHERE source_ref=? AND is_reserved=0""",(now,change["item_ref"]))

        for venue in checked:
            count = sum(1 for x in cleaned_items if x["restaurant_key"] == venue)
            venue_ranges = [x for x in successful_ranges if x["restaurant_key"] == venue]
            venue_start = min((x["range_start"] for x in venue_ranges), default=range_start)
            venue_end = max((x["range_end"] for x in venue_ranges), default=range_end)
            errors = " | ".join(dict.fromkeys(str(e.get("error") or "") for e in payload.venue_errors if e.get("restaurant_key") == venue))
            conn.execute(
                """INSERT INTO food_sync_status(restaurant_key,synced_at,range_start,range_end,menu_count,error)
                VALUES(?,?,?,?,?,?) ON CONFLICT(restaurant_key) DO UPDATE SET
                synced_at=excluded.synced_at,range_start=excluded.range_start,range_end=excluded.range_end,
                menu_count=excluded.menu_count,error=excluded.error""",
                (venue,now,venue_start,venue_end,count,errors),
            )
        for err in payload.venue_errors[:20]:
            venue = str(err.get("restaurant_key") or "")
            if venue in allowed_venues:
                conn.execute(
                    """INSERT INTO food_sync_status(restaurant_key,synced_at,range_start,range_end,menu_count,error)
                    VALUES(?,?,?,?,0,?) ON CONFLICT(restaurant_key) DO UPDATE SET synced_at=excluded.synced_at,error=excluded.error""",
                    (venue,now,range_start,range_end,str(err.get("error") or "دریافت منو ناموفق بود")[:300]),
                )

    saved_weeks = sorted({x["week_key"] for x in successful_ranges if x["week_key"]})
    return {
        "ok": True,
        "items_imported": added,
        "official_reservations_detected": official_count,
        "venues_synced": len(checked),
        "weeks_saved": len(saved_weeks),
        "venues_with_errors": len(payload.venue_errors),
        "fresh_ranges": successful_ranges,
        "message": f"منوی غذا ذخیره شد: {added} گزینه از {len(checked)} رستوران در {len(saved_weeks) or 1} هفته؛ {official_count} رزرو ثبت‌شده در سامانه شناسایی شد.",
    }


@app.post("/api/food/selection")
def save_food_selection(payload: FoodSelectionIn):
    meal_type = payload.meal_type.strip()
    if meal_type not in {"lunch", "dinner"}:
        raise HTTPException(400, "وعده باید ناهار یا شام باشد")
    with _food_change(), db() as conn:
        item = conn.execute(
            "SELECT * FROM food_menu_items WHERE source_ref=? AND service_date=? AND meal_type=?",
            (payload.item_ref, payload.service_date, meal_type),
        ).fetchone()
        if not item:
            raise HTTPException(
                404,
                "این غذا در منوی ذخیره‌شده با این تاریخ و وعده پیدا نشد. منوی همان هفته را دوباره همگام‌سازی کن و سپس انتخاب را تکرار کن.",
            )
        existing = conn.execute(
            "SELECT * FROM food_selections WHERE service_date=? AND meal_type=?",
            (payload.service_date, meal_type),
        ).fetchone()
        if existing and existing["is_official_reserved"]:
            if existing["item_ref"] == payload.item_ref:
                return {"ok": True, "official_reserved": True, "message": "این غذا از قبل در سامانه رزرو شده است؛ وضعیت رزرو حفظ شد."}
            raise HTTPException(409, "برای این وعده یک رزرو رسمی ثبت شده است؛ UniDesk اجازه جایگزین کردن آن را نمی‌دهد.")
        if not item["is_selectable"] and not item["is_reserved"]:
            raise HTTPException(409,"دانشگاه این غذا را غیرفعال کرده است. منو را دوباره بگیر.")
        is_official = bool(item["is_reserved"])
        if payload.service_date < datetime.now(_tehran_timezone()).date().isoformat():
            raise HTTPException(409,"ویرایش وعده‌های گذشته ممکن نیست.")
        status = "reserved" if is_official else "planned"
        conn.execute(
            """INSERT INTO food_selections
            (service_date,meal_type,item_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,status,is_official_reserved,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(service_date,meal_type) DO UPDATE SET
            item_ref=excluded.item_ref,restaurant_key=excluded.restaurant_key,restaurant_name=excluded.restaurant_name,
            meal_site=excluded.meal_site,food_name=excluded.food_name,price_value=excluded.price_value,
            status=excluded.status,is_official_reserved=excluded.is_official_reserved,updated_at=excluded.updated_at,
            registration_message='',registered_at=''""",
            (payload.service_date, meal_type, payload.item_ref, item["restaurant_key"], item["restaurant_name"],
             item["meal_site"], item["food_name"], item["price_value"], status, 1 if is_official else 0, now_iso()),
        )
    if is_official:
        return {"ok": True, "official_reserved": True, "message": "این غذا از قبل در سامانه رزرو شده بود و به‌عنوان رزرو رسمی ذخیره شد."}
    return {"ok": True, "official_reserved": False, "message": "انتخاب غذا در برنامه هفتگی UniDesk ذخیره شد. وضعیت قابل رزرو بودن هنگام ثبت نهایی دوباره بررسی می‌شود."}


class FoodChange(FoodSelectionIn):
    original_ref: str
    allow_two_steps: bool = Field(False, strict=True)


@app.post("/api/food/change")
def save_change(payload: FoodChange):
    with _food_change(), db() as conn:
        key = (payload.service_date,payload.meal_type)
        old = conn.execute("SELECT * FROM food_selections WHERE service_date=? AND meal_type=? AND is_official_reserved=1",key).fetchone()
        new = conn.execute("SELECT * FROM food_menu_items WHERE service_date=? AND meal_type=? AND source_ref=?",(*key,payload.item_ref)).fetchone()
        if not old or old["item_ref"] != payload.original_ref or not new or new["is_reserved"] or payload.original_ref == payload.item_ref:
            raise HTTPException(409,"رزرو یا منو تغییر کرده است. دوباره دریافت کن.")
        if payload.service_date < datetime.now(_tehran_timezone()).date().isoformat():
            raise HTTPException(409,"این وعده گذشته است.")
        conn.execute("""INSERT INTO food_changes
            (service_date,meal_type,original_ref,item_ref,food_name,restaurant_name,price_value)
            VALUES(?,?,?,?,?,?,?) ON CONFLICT(service_date,meal_type) DO UPDATE SET
            original_ref=excluded.original_ref,item_ref=excluded.item_ref,food_name=excluded.food_name,
            restaurant_name=excluded.restaurant_name,price_value=excluded.price_value""",(*key,payload.original_ref,payload.item_ref,new["food_name"],new["meal_site"] or new["restaurant_name"],new["price_value"]))
    return {"ok":True}


class ReservationEdit(BaseModel):
    original_ref: str = Field(min_length=1,max_length=100)
    action: Literal["cancel","replace"]
    target_ref: str | None = None
    allow_two_steps: bool = Field(False,strict=True)


@app.post("/api/food/edit/start")
def start_reservation_edit(payload: ReservationEdit):
    if (payload.action=="replace") != bool(payload.target_ref) or payload.target_ref==payload.original_ref:
        raise HTTPException(422,"انتخاب جایگزین معتبر نیست.")
    return food_booking_jobs.start(lambda challenge:_edit_reservation(payload,challenge))


def _edit_reservation(payload,challenge):
    with diagnostics.track("change"), observe("change") as metric, _food_change():
        if get_setting("food_portal_protocol")!="token":
            raise HTTPException(409,"ابتدا منوی جدید دانشگاه را دریافت کن.")
        refs=json.loads(get_setting("account_menu_refs","[]"))
        group,wallet=get_setting("food_person_group_id"),get_setting("food_wallet_id")
        with db() as c:
            selected=c.execute("SELECT * FROM food_selections WHERE item_ref=? AND is_official_reserved=1",(payload.original_ref,)).fetchone()
            rows={x['source_ref']:dict(x) for x in c.execute("SELECT * FROM food_menu_items WHERE source_ref IN (?,?)",(payload.original_ref,payload.target_ref)).fetchall()}
        old,new=rows.get(payload.original_ref),rows.get(payload.target_ref)
        if (not selected or selected['registration_message']=='checking_change' or not old or not old['is_reserved']
                or (payload.action=='replace' and (not new or new['is_reserved'])) or not isinstance(refs,list)):
            raise HTTPException(409,"رزرو تغییر کرده یا وضعیت آن نامعلوم است. منو را دوباره بگیر.")
        key=selected['service_date'],selected['meal_type']
        today=datetime.now(_tehran_timezone()).date()
        start=_food_week_start(today.isoformat())
        week={start:'current',start+timedelta(days=7):'next'}.get(_food_week_start(key[0]))
        if not week or key[0]<today.isoformat():
            raise HTTPException(409,"این وعده خارج از بازه تغییر است.")
        for ref,row in rows.items():
            if (ref not in refs or (row['service_date'],row['meal_type'])!=key or not row['is_selectable']
                    or row['data_food_options'] or not row['price_value'] or not row['restaurant_id']
                    or row['person_group_id']!=group or row['wallet_id']!=wallet):
                raise HTTPException(409,"شرایط رزرو قابل تأیید نیست. منو را تازه کن یا از سامانه دانشگاه اقدام کن.")
            row.update(item_ref=ref,week_endpoint=week)
        if new and old['restaurant_key']!=new['restaurant_key'] and not payload.allow_two_steps:
            raise HTTPException(409,"تغییر رستوران به تأیید لغو رزرو قبلی نیاز دارد.")
        with db() as c:
            c.execute("UPDATE food_selections SET registration_message='checking_change' WHERE item_ref=?",(payload.original_ref,))
        request=dict(old=old,new=new,consent=payload.allow_two_steps)
        result=university.run(lambda:university.read(university.FOOD,{"tokenEdit":request},challenge=challenge))
        status=result.get('status')
        if status=='blocked':
            with db() as c:
                c.execute("UPDATE food_selections SET registration_message='' WHERE item_ref=?",(payload.original_ref,))
            raise HTTPException(409,result['message'])
        if status not in (('confirmed','partial') if new else ('cancelled',)):
            raise HTTPException(409,result.get('message') or 'نتیجه نامعلوم است. منو را دوباره بگیر.')
        stamp=now_iso()
        with db() as c:
            c.execute("DELETE FROM food_changes WHERE service_date=? AND meal_type=?",key)
            c.execute("UPDATE food_menu_items SET is_reserved=0,data_precount=0 WHERE source_ref=?",(payload.original_ref,))
            if status=='confirmed':
                c.execute("""UPDATE food_selections SET item_ref=?,restaurant_key=?,restaurant_name=?,meal_site=?,food_name=?,
                    price_value=?,registration_message='',registered_at=?,updated_at=? WHERE item_ref=?""",
                    (new['source_ref'],new['restaurant_key'],new['restaurant_name'],new['meal_site'],new['food_name'],new['price_value'],stamp,stamp,payload.original_ref))
                c.execute("UPDATE food_menu_items SET is_reserved=1,data_precount=1 WHERE source_ref=?",(new['source_ref'],))
            else:
                c.execute("DELETE FROM food_selections WHERE item_ref=?",(payload.original_ref,))
                c.execute("DELETE FROM settings WHERE key LIKE 'cancelled_slot:%' AND key<?",('cancelled_slot:'+today.isoformat(),))
                c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                          ('cancelled_slot:'+key[0]+':'+key[1],'1'))
        if status=='partial':
            metric[1]=1
            raise HTTPException(409,result['message'])
        metric[0]=1
        return {'message':result['message'],'outcome':status}


@app.post("/api/food/apply-change")
def apply_food_change(payload: FoodChange):
    key = (payload.service_date,payload.meal_type)
    today = datetime.now(_tehran_timezone()).date()
    current = _food_week_start(today.isoformat())
    start = _food_week_start(payload.service_date)
    if payload.service_date < today.isoformat() or start not in (current,current+timedelta(days=7)):
        raise HTTPException(409,"این تاریخ در بازهٔ رزرو نیست.")
    with diagnostics.track("change") as started, observe("change") as metric, _food_change():
        if get_setting("food_portal_protocol") == "token":
            raise HTTPException(409,"سامانه دانشگاه فرایند تأیید رزرو را تغییر داده است. برای ثبت یا تغییر رزرو فعلاً از «باز کردن تغذیه» استفاده کن.")
        with db() as conn:
            selected = conn.execute("SELECT * FROM food_selections WHERE service_date=? AND meal_type=? AND is_official_reserved=1",key).fetchone()
            rows = conn.execute("""SELECT * FROM food_menu_items WHERE service_date=? AND meal_type=?
                                 AND source_ref IN (?,?)""",(*key,payload.original_ref,payload.item_ref)).fetchall()
        lookup = {r["source_ref"]:dict(r) for r in rows}
        old,new = lookup.get(payload.original_ref),lookup.get(payload.item_ref)
        synced = json.loads(get_setting("account_menu_refs","null"))
        if (not selected or selected["item_ref"] != payload.original_ref or not old or not new
                or not old["is_reserved"] or new["is_reserved"] or len(lookup)!=2
                or (synced is not None and not set(lookup).issubset(synced))):
            raise HTTPException(409,"رزرو یا منو تغییر کرده است. ابتدا منوی دو هفته را دوباره بگیر.")
        if selected["registration_message"]=="checking_change" or not new["is_selectable"]:
            raise HTTPException(409,"این وعده قابل تغییر نیست یا وضعیت آن نامعلوم است. منو را دوباره بگیر.")
        if old["restaurant_key"]!=new["restaurant_key"] and payload.allow_two_steps is not True:
            raise HTTPException(409,"برای تغییر بین دو رستوران، سامانه درخواست جداگانه می‌خواهد. رزرو قبلی لغو نشد.")
        if any(not x["price_value"] or x["data_food_options"] or not x["reservation_id"]
               or x["person_group_id"]!=get_setting("food_person_group_id")
               or x["wallet_id"]!=(get_setting("food_wallet_id") or "1") for x in (old,new)):
            raise HTTPException(409,"قیمت، گروه یا نوع غذا برای تغییر مستقیم معتبر نیست. منو را دوباره بگیر.")
        swap={"old":old,"next":new,"allowTwoSteps":payload.allow_two_steps,"week":"current" if start==current else "next"}
        # A lost response must not leave the UI claiming the old reservation is certain.
        with db() as conn:
            conn.execute("UPDATE food_selections SET registration_message='checking_change' WHERE item_ref=?", (payload.original_ref,))
        result=university.run(lambda: university.read(university.FOOD,{"replace":swap}))
        if result.get("status")=="blocked":
            with db() as conn:
                conn.execute("UPDATE food_selections SET registration_message='' WHERE item_ref=?", (payload.original_ref,))
        if result.get("status")!="confirmed":
            raise HTTPException(409,result.get("message") or "تغییر تأیید نشد. وضعیت منو را دوباره بررسی کن.")
        stamp=now_iso()
        with db() as conn:
            conn.execute("""UPDATE food_selections SET item_ref=?,restaurant_key=?,restaurant_name=?,meal_site=?,food_name=?,
                          price_value=?,status='reserved',is_official_reserved=1,registration_message=?,registered_at=?,updated_at=?
                          WHERE service_date=? AND meal_type=? AND item_ref=?""",
                         (payload.item_ref,new["restaurant_key"],new["restaurant_name"],new["meal_site"],new["food_name"],
                          new["price_value"],result["message"],stamp,stamp,*key,payload.original_ref))
            conn.execute("UPDATE food_menu_items SET is_reserved=0,data_precount=0 WHERE source_ref=?",(payload.original_ref,))
            conn.execute("UPDATE food_menu_items SET is_reserved=1,data_precount=1 WHERE source_ref=?",(payload.item_ref,))
            conn.execute("DELETE FROM food_changes WHERE service_date=? AND meal_type=?",key)
        metric[0]=1
        return {"ok":True,"message":result["message"]}


@app.post("/api/food/discard-change")
def discard_change(payload: FoodChange):
    with _food_change(), db() as conn:
        conn.execute("DELETE FROM food_changes WHERE service_date=? AND meal_type=? AND original_ref=? AND item_ref=?",
                     (payload.service_date,payload.meal_type,payload.original_ref,payload.item_ref))
    return {"ok":True}


@app.delete("/api/food/selection/{service_date}/{meal_type}")
def delete_food_selection(service_date: str, meal_type: str):
    if meal_type not in {"lunch", "dinner"}:
        raise HTTPException(400, "وعده معتبر نیست")
    with _food_change(), db() as conn:
        existing = conn.execute("SELECT is_official_reserved FROM food_selections WHERE service_date=? AND meal_type=?", (service_date,meal_type)).fetchone()
        if existing and existing["is_official_reserved"]:
            raise HTTPException(409, "این وعده در سامانه غذا رزرو شده است؛ حذف انتخاب محلی رزرو رسمی را لغو نمی‌کند.")
        conn.execute("DELETE FROM food_selections WHERE service_date=? AND meal_type=?", (service_date,meal_type))
    return {"ok": True}


def _extra_venues():
    with db() as conn:
        return [r["restaurant_key"] for r in conn.execute(
            "SELECT DISTINCT restaurant_key FROM food_menu_items ORDER BY restaurant_key")
            if r["restaurant_key"].startswith("aut_") and
            university_sync.restaurant_id(r["restaurant_key"], FOOD_RESTAURANT_IDS)]


@app.get("/api/food/preferences")
def get_food_preferences():
    try:
        venues = json.loads(get_setting("food_visible_venues") or "null")
    except Exception:
        venues = None
    if not isinstance(venues, list):
        venues = list(FOOD_VENUES.keys())
    extra = _extra_venues()
    venues = [v for v in venues if v in FOOD_VENUES or v in extra]
    known = json.loads(get_setting("food_known_extra") or "[]")
    venues.extend(v for v in extra if v not in known and v not in venues)
    # Expand older saved views to the full AUT restaurant catalog once.
    # Existing preferences are preserved; newly-supported locations are appended.
    if get_setting("food_venue_catalog_version") != "3":
        for new_key in FOOD_VENUES:
            if new_key not in venues:
                venues.append(new_key)
        set_setting("food_visible_venues", json.dumps(venues, ensure_ascii=False))
        set_setting("food_venue_catalog_version", "3")
    return {"visible_venues": venues or list(FOOD_VENUES.keys())}


@app.put("/api/food/preferences")
def put_food_preferences(payload: FoodPreferencesIn):
    extra = _extra_venues()
    venues = list(dict.fromkeys(v for v in payload.visible_venues if v in FOOD_VENUES or v in extra))
    if not venues:
        raise HTTPException(400, "حداقل یک رستوران را برای نمایش انتخاب کن")
    set_setting("food_visible_venues", json.dumps(venues, ensure_ascii=False))
    set_setting("food_known_extra", json.dumps(extra))
    return {"visible_venues": venues}


@app.get("/api/profile")
def get_profile():
    return {"display_name": get_setting("profile_name")}


@app.put("/api/profile")
def put_profile(payload: ProfileIn):
    name = re.sub(r"\s+", " ", payload.display_name or "").strip()[:80]
    set_setting("profile_name", name)
    return {"display_name": name}


@app.get("/api/food/registration-preview")
def food_registration_preview():
    now_tehran = datetime.now(_tehran_timezone())
    synced = json.loads(get_setting("account_menu_refs","null"))
    person_group_id = get_setting("food_person_group_id")
    wallet_id = get_setting("food_wallet_id") or "1"
    with db() as conn:
        rows = conn.execute("""SELECT s.*,m.restaurant_id,m.price_label,m.is_selectable,m.is_reserved,m.reservation_id,m.data_precount,
            m.data_food_options,m.diet_food_id,m.person_group_id AS menu_person_group_id,m.wallet_id AS menu_wallet_id
            FROM food_selections s LEFT JOIN food_menu_items m ON m.source_ref=s.item_ref
            WHERE s.is_official_reserved=0 ORDER BY s.service_date,s.meal_type""").fetchall()
    items=[]
    for row in rows:
        x=dict(row)
        reason=""
        token_portal = get_setting("food_portal_protocol") == "token"
        if synced is not None and x["item_ref"] not in synced:
            reason="بعد از تغییر اطلاعات ورود، منوی این وعده را از دانشگاه دوباره بگیر."
        elif not x.get("restaurant_id") or (not token_portal and not x.get("reservation_id")):
            reason="شناسه رزرو این غذا در آخرین همگام‌سازی موجود نیست؛ منوی همین هفته را دوباره از دانشگاه دریافت کن."
        elif token_portal and (not re.fullmatch(r"g[0-9a-f]{16}", x.get("menu_person_group_id") or "") or not re.fullmatch(r"w[0-9a-f]{16}", x.get("menu_wallet_id") or "")):
            reason="گروه یا کیف پول جدید هنوز همگام نشده است. منو را دوباره بگیر."
        elif not x.get("price_label") or not x.get("price_value"):
            reason="مبلغ مشخص نیست. منو را دوباره بگیر یا از سامانه ثبت کن."
        elif not x.get("is_selectable"):
            reason="این گزینه در سامانه فعلاً قابل رزرو نیست."
        elif x.get("is_reserved"):
            reason="این غذا در صفحه سامانه از قبل رزرو شده است؛ ابتدا وضعیت را همگام‌سازی کن."
        elif x.get("data_food_options"):
            reason="این غذا گزینه جانبی/ترکیبی دارد و هنوز اطلاعات انتخاب جانبی آن به‌طور کامل وارد UniDesk نشده است؛ برای جلوگیری از ثبت اشتباه از سامانه ثبتش کن."
        elif not (person_group_id or x.get("menu_person_group_id")):
            reason="گروه دانشجویی از صفحه سامانه دریافت نشده است؛ صفحه رزرو را در Chrome همگام‌سازی کن."
        elif x.get("menu_person_group_id") and person_group_id and str(x.get("menu_person_group_id")) != str(person_group_id):
            reason="این انتخاب با گروه دانشجویی دیگری همگام‌سازی شده است؛ منوی رستوران و هفته مربوط را با گروه فعلی دوباره دریافت کن."
        elif x.get("menu_wallet_id") and wallet_id and str(x.get("menu_wallet_id")) != str(wallet_id):
            reason="کیف پول این انتخاب با کیف پول فعال فرق دارد؛ منو را با کیف پول فعلی دوباره همگام‌سازی کن."
        elif x["service_date"] < now_tehran.date().isoformat():
            reason="مهلت رزرو این وعده در سامانه گذشته است."
        x["ready"] = not bool(reason)
        x["reason"] = reason
        x["person_group_id"] = person_group_id or x.get("menu_person_group_id") or ""
        x["wallet_id"] = wallet_id or x.get("menu_wallet_id") or "1"
        x["data_count"] = 1
        x["data_precount"] = max(0, int(x.get("data_precount") or 0))
        x["data_food_options"] = x.get("data_food_options") or ""
        x["diet_selected"] = False
        today_start = _food_week_start(now_tehran.date().isoformat())
        target_start = _food_week_start(x["service_date"])
        if today_start and target_start == today_start:
            x["week_endpoint"] = "current"
        elif today_start and target_start == today_start + timedelta(days=7):
            x["week_endpoint"] = "next"
        else:
            x["week_endpoint"] = ""
            if not reason:
                x["ready"] = False
                x["reason"] = "سامانه در این اتصال فقط منوی هفته جاری و هفته بعد را ارائه کرده است؛ منوی تاریخ این وعده را دوباره دریافت کن."
        items.append(x)
    return {"items":items,"ready_count":sum(1 for x in items if x["ready"]),"blocked_count":sum(1 for x in items if not x["ready"]),"person_group_id":person_group_id}


def _save_results(payload: FoodRegistrationResultsIn):
    updated=[]
    with db() as conn:
        for item in payload.items[:100]:
            ref=str(item.get("item_ref") or "")[:100]
            success=item.get("success") is True
            message=re.sub(r"\s+", " ", str(item.get("message") or "")).strip()[:500]
            selection=conn.execute("SELECT * FROM food_selections WHERE item_ref=? AND is_official_reserved=0", (ref,)).fetchone()
            if not selection:
                continue
            if success:
                conn.execute("UPDATE food_selections SET status='reserved',is_official_reserved=1,registration_message=?,registered_at=?,updated_at=? WHERE item_ref=?",
                    (message or "رزرو در سامانه تأیید شد",now_iso(),now_iso(),ref))
                conn.execute("UPDATE food_menu_items SET is_reserved=1,data_precount=1 WHERE source_ref=?",(ref,))
            else:
                conn.execute("UPDATE food_selections SET registration_message=?,updated_at=? WHERE item_ref=?",
                    (message or "ثبت در سامانه تأیید نشد",now_iso(),ref))
            updated.append({"item_ref":ref,"success":success,"message":message})
    return {"ok":True,"updated":len(updated),"items":updated}


@app.post("/api/profile/university/status")
def university_status():
    return account.status()


@app.post("/api/profile/university/save")
async def save_university(request: Request):
    with diagnostics.track("login"):
        return await _save_university(request)

async def _save_university(request: Request):
    if not account.enabled:
        raise HTTPException(403,"اتصال دانشگاه در این محیط فعال نیست.")
    # Parse privately so validation errors cannot echo submitted secrets.
    try:
        body = await request.json()
        name = body["username"].strip()
        password = body["password"]
        valid = isinstance(password,str) and 0 < len(password) <= 512 and 0 < len(name) <= 128

    except Exception:
        valid = False
    if not valid:
        raise HTTPException(400,"نام کاربری و رمز عبور دانشگاه را وارد کن.")
    if auth.remote and body.get("consent") is not True:
        raise HTTPException(403,"برای اتصال سروری، رضایت صریح لازم است.")
    with _food_change():
        if not account.enabled:
            raise HTTPException(403,"اتصال دانشگاه غیرفعال است.")
        previous=get_setting("linked_aut")
        if previous and not account.matches(previous,name):
            raise HTTPException(409,"این حساب به نام کاربری دیگری متصل است.")
        account.update(name,password,request.state.expires)
        set_setting("account_menu_refs","[]")
        return account.status()


@app.post("/api/profile/university/forget")
def forget_university():
    with _food_change():
        account.update()
        set_setting("account_menu_refs","[]")
        return {"ok":True}


@app.post("/api/connectors/aut/sync")
def sync_aut_moodle(guided:bool=False):
    if guided and (auth.remote or storage.URL):
        raise HTTPException(403,"ورود در پنجره فقط در اجرای شخصی ممکن است.")
    with diagnostics.track("courses") as started, observe("courses") as metric, _food_change():
        return _sync_courses(guided)

def _sync_courses(guided=False):
    snapshot, complete, incomplete = university_sync.courses(BrowserImportIn, guided)
    result = _save_browser(snapshot)
    if not auth.remote and not storage.URL:
        classroom.local_sync(snapshot.courses, complete=complete)
    result["partial"] = not complete or incomplete
    set_setting("sync_partial_courses", "1" if result["partial"] else "0")
    if not complete:
        result["message"] += " فهرست از صفحهٔ مودل خوانده شد و ممکن است کامل نباشد."
    set_setting("last_sync_courses", str(int(time.time())))
    notifications.safe(notifications.moodle,result)
    if incomplete:
        result["message"] += " بعضی درس‌ها یا جزئیات تکالیف کامل دریافت نشدند."
    return result


@app.post("/api/food/sync")
def sync_food(auto:bool=False):
    with _food_change():
        if auto:
            if not dishes.options().sync or not account.read():
                return {"skipped":True,"retry_after":60}
            wait=1800+int(get_setting("menu_attempt_v22","0"))-int(time.time())
            if wait>0:
                return {"skipped":True,"retry_after":min(1800,wait)}
        return _refresh_menu()

def _refresh_menu():
    with diagnostics.track("menu") as started, observe("menu"):
        set_setting("menu_attempt_v22",str(int(time.time())))
        menu, credit = university_sync.menu(FoodMenuImportIn, FOOD_RESTAURANT_IDS)
        result = _save_menu(menu)
        if type(credit) is int:
            result["credit_rial"] = credit
        loaded_weeks = {(r["restaurant_key"],r["week_key"]) for r in result["fresh_ranges"]}
        result["partial"] = bool(menu.venue_errors) or any(
            (v,w) not in loaded_weeks for v in set(menu.accessible_venues+menu.venues_checked)
            for w in ("current","next"))
        set_setting("sync_partial_food", "1" if result["partial"] else "0")
        loaded = {(x.get("restaurant_key"),x.get("service_date"),x.get("reservation_id")) for x in menu.items}
        refs = [x["source_ref"] for x in get_food_menu()["items"]
                if (x["restaurant_key"],x["service_date"],x["reservation_id"]) in loaded]
        set_setting("account_menu_refs",json.dumps(refs))
        set_setting("last_sync_food", str(int(time.time())))
        result["captcha_possible"] = menu.protocol == "token"
        result["accessible_venues"] = menu.accessible_venues
        result["fresh_errors"] = menu.venue_errors
        if result["partial"]:
            ticket=diagnostics.report("menu","PARTIAL",started)
            result["message"]+=diagnostics.suffix(ticket)
        notifications.safe(notifications.menu,result)
        return result


class ConfirmFood(BaseModel):
    refs: list[str] = Field(min_length=1, max_length=14)
    week: str
    group: str
    wallet: str
    expected_auto_prices: dict[str, int] | None = None


@app.post("/api/food/confirm")
def confirm_food(payload: ConfirmFood):
    return _confirm_food(payload)


@app.post("/api/food/confirm/start")
def start_food_confirm(payload: ConfirmFood):
    if payload.expected_auto_prices is not None:
        raise HTTPException(400,"درخواست نامعتبر است.")
    return food_booking_jobs.start(lambda challenge:_confirm_food(payload,challenge=challenge))


@app.post("/api/food/confirm/status")
def food_confirm_status(payload: dict):
    return food_booking_jobs.get(payload.get("job")).snapshot()


@app.post("/api/food/confirm/answer")
def food_confirm_answer(payload: dict):
    if not account.read():
        raise HTTPException(409,"اتصال دانشگاه قطع شده است.")
    job=food_booking_jobs.get(payload.get("job"))
    if not isinstance(payload.get("code"),str):
        raise HTTPException(422,"کد تأیید را وارد کن.")
    job.respond(payload.get("challenge_id"),payload["code"])
    return {"ok":True}


@app.post("/api/food/confirm/cancel")
def food_confirm_cancel(payload: dict):
    food_booking_jobs.get(payload.get("job")).respond(payload.get("challenge_id"),None)
    return {"ok":True}


def _confirm_food(payload: ConfirmFood,challenge=None):
    with diagnostics.track("book") as started, observe("book") as metric, _food_change():
        rows = [x for x in food_registration_preview()["items"] if x["item_ref"] in payload.refs]
        if len(rows) != len(payload.refs) or any(
            not x["ready"] or str(_food_week_start(x["service_date"])) != payload.week
            or x["person_group_id"] != payload.group or x["wallet_id"] != payload.wallet
            for x in rows
        ):
            raise HTTPException(409, "انتخاب یا شرایط رزرو تغییر کرده است. دوباره مرور کن.")
        food_plus.check_auto_confirmation(payload, rows)
        result = university.run(lambda: university.read(university.FOOD, {"reservations": rows}, **({"challenge":challenge} if challenge is not None else {})))
        results = result.get("results", [])
        if sorted(x.get("item_ref","") for x in results) != sorted(payload.refs):
            raise HTTPException(502, "نتیجه کامل دریافت نشد. قبل از تکرار، وضعیت سامانه را همگام کن.")
        tickets={}
        for item in results:
            if item.get("success") is not True:
                reason=diagnostics.classify(item.get("message"))
                if reason=="ERROR":reason="VERIFY"
                if reason not in tickets:
                    tickets[reason]=diagnostics.report("book",reason,started)
                item["message"]=(item.get("message") or "ثبت تأیید نشد.")+diagnostics.suffix(tickets[reason])
        _save_results(FoodRegistrationResultsIn(items=results))
        metric[0]=sum(item.get("success") is True for item in results)
        metric[1]=len(results)-metric[0]
        return {"results": results}


def _normalize_digits(value: str) -> str:
    return value.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


def _parse_aut_datetime(candidates: list[dict[str, str]], body_text: str) -> tuple[str | None, str]:
    due_label = ""
    due_pattern = re.compile(r"(?:due\s*date|زمان\s*تحویل|موعد(?:\s*تحویل)?|مهلت(?:\s*تحویل)?|آخرین\s*مهلت|تحویل\s*تا)\s*[:：]?\s*([^\n]{1,180})", re.I)
    match = due_pattern.search(body_text)
    if match:
        due_label = match.group(1).strip(" \t:：-–")

    # Prefer machine-readable timestamps explicitly located beside a due-date label.
    for candidate in candidates:
        parent = candidate.get("parent", "")
        if not re.search(r"due|زمان\s*تحویل|موعد\s*تحویل|مهلت\s*تحویل|آخرین\s*مهلت", parent, re.I):
            continue
        raw = candidate.get("datetime") or candidate.get("timestamp") or ""
        if not raw:
            continue
        try:
            if raw.isdigit():
                stamp = int(raw)
                if stamp > 10_000_000_000:
                    stamp //= 1000
                parsed = datetime.fromtimestamp(stamp).astimezone()
            else:
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.astimezone()
                else:
                    parsed = parsed.astimezone()
            return parsed.replace(microsecond=0).isoformat(), due_label or candidate.get("text", "")
        except (ValueError, OSError, OverflowError):
            continue

    # Fall back to Gregorian or Jalali numeric / Persian month-name dates.
    normalized = _normalize_digits(due_label or body_text)
    time_match = re.search(r"(\d{1,2}):(\d{2})", normalized)
    hour, minute = (int(time_match.group(1)), int(time_match.group(2))) if time_match else (23, 59)
    if re.search(r"ب\.?ظ|بعد\s*از\s*ظهر|بعدازظهر|عصر", normalized) and 1 <= hour <= 11:
        hour += 12
    elif re.search(r"ق\.?ظ|قبل\s*از\s*ظهر|صبح", normalized) and hour == 12:
        hour = 0

    date_match = re.search(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", normalized)
    if date_match:
        y, m, d = map(int, date_match.group(1, 2, 3))
        try:
            parsed = datetime(y, m, d, hour, minute).astimezone()
            return parsed.replace(microsecond=0).isoformat(), due_label
        except ValueError:
            pass

    jalali_numeric = re.search(r"\b(1[34]\d{2})[-/](\d{1,2})[-/](\d{1,2})", normalized)
    month_names = {
        "فروردین": 1, "اردیبهشت": 2, "خرداد": 3, "تیر": 4, "مرداد": 5, "شهریور": 6,
        "مهر": 7, "آبان": 8, "آذر": 9, "دی": 10, "بهمن": 11, "اسفند": 12,
    }
    jalali_named = re.search(r"(\d{1,2})\s+(فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)\s+(1[34]\d{2})", normalized)
    jy = jm = jd = None
    if jalali_numeric:
        jy, jm, jd = map(int, jalali_numeric.group(1, 2, 3))
    elif jalali_named:
        jd, month_name, jy = jalali_named.group(1, 2, 3)
        jy, jm, jd = int(jy), month_names[month_name], int(jd)
    if jy is not None:
        try:
            try:
                import jdatetime
                gregorian = jdatetime.date(jy, jm, jd).togregorian()
                gy, gm, gd = gregorian.year, gregorian.month, gregorian.day
            except ImportError:
                # Small arithmetic fallback so Jalali deadlines still work if the optional
                # jdatetime package has not been installed yet.
                jy2 = jy + 1595
                days = -355668 + (365 * jy2) + ((jy2 // 33) * 8) + (((jy2 % 33) + 3) // 4) + jd
                days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186
                gy = 400 * (days // 146097)
                days %= 146097
                if days > 36524:
                    gy += 100 * ((days - 1) // 36524)
                    days = (days - 1) % 36524
                    if days >= 365:
                        days += 1
                gy += 4 * (days // 1461)
                days %= 1461
                if days > 365:
                    gy += (days - 1) // 365
                    days = (days - 1) % 365
                gd = days + 1
                leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
                month_days = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
                gm = 1
                while gm <= 12 and gd > month_days[gm]:
                    gd -= month_days[gm]
                    gm += 1
            parsed = datetime(gy, gm, gd, hour, minute).astimezone()
            return parsed.replace(microsecond=0).isoformat(), due_label
        except (ValueError, OverflowError):
            pass
    return None, due_label


def is_relevant(text: str) -> bool:
    low = text.lower()
    return any(term.lower() in low for term in RELEVANT_TERMS)


if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8766)
