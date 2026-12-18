"""Single-process pilot scheduler. Uses the existing per-user reservation path.
Durable preferences and uncertain outcomes live in workspace DBs. Credentials remain volatile.
"""
import logging, threading, os
from contextlib import contextmanager
import account, storage, food_plus
from fastapi import APIRouter

router=APIRouter(prefix='/api/online')
_thread=None
_stop=threading.Event()
_guard=threading.Lock()
_leader=None

@contextmanager
def principal(uid,sid):
    a=storage.identity.set(uid);b=storage.session_id.set(sid)
    try: yield
    finally:
        storage.session_id.reset(b);storage.identity.reset(a)

def tick(stop=None):
    for uid,sid in account.candidates():
        if stop is not None and stop.is_set():return
        try:
            with principal(uid,sid):
                if not account.read():continue
                food_plus.run()
        except Exception:
            # Never include exceptions containing university or account data in logs.
            logging.warning('UniDesk auto-reservation job skipped or failed')

def loop():
    while not _stop.wait(30):
        try:tick(_stop)
        except Exception:logging.warning('UniDesk scheduler tick failed')

def start():
    global _thread,_leader
    with _guard:
        if _thread and _thread.is_alive():return
        if storage.URL:
            import psycopg
            # Fail startup if another web process uses this DB. In-memory connection leases
            # and mutation locks deliberately require exactly one process/replica.
            leader=psycopg.connect(storage.URL,autocommit=True,connect_timeout=6)
            if not leader.execute('SELECT pg_try_advisory_lock(320004216)').fetchone()[0]:
                leader.close();raise RuntimeError('UniDesk supports one web process per database')
            _leader=leader
        try:
            with storage.control() as c:food_plus.review_schema(c)
            _stop.clear()
            _thread=threading.Thread(target=loop,daemon=True,name='unidesk-reservation-scheduler')
            _thread.start()
        except Exception:
            if _leader:_leader.close();_leader=None
            raise

def stop():
    global _leader
    _stop.set()
    if _thread:_thread.join(timeout=5)
    # A running job may still be in an external call; do not release leadership early.
    if _leader and (not _thread or not _thread.is_alive()):_leader.close();_leader=None

@router.get('/status')
def status():
    connection=account.status()
    return {'mode':'hosted' if account.hosted else 'local','database':'postgresql' if storage.URL else 'sqlite',
            'scheduler_running':bool(_thread and _thread.is_alive()),'university_available':connection['available'],
            'connection_expires_at':connection['expires_at'],'credentials_persisted':False}

def install(app):app.include_router(router)
