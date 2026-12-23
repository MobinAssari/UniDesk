"""Short-lived, session-scoped reservation jobs; CAPTCHA answers never persisted."""
from contextvars import copy_context
from threading import Condition, Lock, Thread
import re
import secrets
import time
from fastapi import HTTPException
import storage

_registry = {}
_lock = Lock()
CHALLENGE_SECONDS = 120

def owner():
    return (storage.identity.get(), storage.session_id.get())

class Job:
    def __init__(self, principal):
        self.principal = principal
        self.condition = Condition()
        self.state = 'running'
        self.payload = {}
        self.answer = None
        self.expires = 0
        self.finished = 0

    def snapshot(self):
        with self.condition:
            return dict(state=self.state, **self.payload)

    def challenge(self, image, count, venue):
        with self.condition:
            self.answer = None
            self.expires = time.monotonic()+CHALLENGE_SECONDS
            self.payload = dict(challenge_id=secrets.token_urlsafe(24), image=image,
                                count=count, venue=venue, seconds=CHALLENGE_SECONDS)
            self.state = 'challenge'
            self.condition.wait_for(lambda: self.state != 'challenge',
                                    timeout=CHALLENGE_SECONDS)
            answer = self.answer
            self.answer = None
            self.payload = {}
            self.state = 'running'
            return answer

    def respond(self, challenge_id, answer):
        with self.condition:
            if self.state != 'challenge' or self.payload.get('challenge_id') != challenge_id or time.monotonic() >= self.expires:
                raise HTTPException(409, 'این کد تأیید منقضی شده یا قبلاً ارسال شده است.')
            if answer is not None and (not isinstance(answer,str) or not re.fullmatch(r'[A-Za-z0-9]{6}',answer)):
                raise HTTPException(422, 'شش نویسه داخل تصویر را وارد کن.')
            self.answer = answer
            self.payload = {}
            self.state = 'running'
            self.condition.notify_all()

    def finish(self, state, payload):
        with self.condition:
            self.state, self.payload = state, payload
            self.finished = time.monotonic()

def start(work):
    principal = owner()
    with _lock:
        for key, job in list(_registry.items()):
            if job.finished and time.monotonic()-job.finished>600:
                del _registry[key]
        active = [job for job in _registry.values() if not job.finished]
        if len(active)>=3 or any(job.principal[0]==principal[0] for job in active):
            raise HTTPException(409, 'درخواست رزرو دیگری در حال انجام است؛ کمی صبر کن.')
        key = secrets.token_urlsafe(24)
        job = Job(principal)
        _registry[key] = job
    def execute():
        try:
            job.finish('done', work(job.challenge))
        except HTTPException as e:
            job.finish('error', {'message':str(e.detail)})
        except Exception:
            job.finish('error', {'message':'نتیجه رزرو دریافت نشد؛ قبل از تکرار، منو را دوباره بگیر.'})
    Thread(target=copy_context().run, args=(execute,), daemon=True).start()
    return {'job':key}

def get(key):
    with _lock:
        job = _registry.get(key) if isinstance(key,str) else None
        if not job or job.principal != owner() or (job.finished and time.monotonic()-job.finished>600):
            raise HTTPException(404, 'درخواست رزرو پیدا نشد یا منقضی شده است.')
        return job
