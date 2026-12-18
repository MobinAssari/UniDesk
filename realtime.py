"""Authenticated, bounded, in-process chat invalidation. HTTP/DB remain authoritative.

Only generic change signals travel over WebSocket; no chat text or identifiers are
broadcast. The current deployment uses one Uvicorn worker. Periodic HTTP
reconciliation remains necessary for missed events and external writers.
"""
import asyncio
import logging
import re
import secrets
import threading
from collections import Counter, defaultdict

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

import auth
import storage

HEARTBEAT = 18
MAX_CONNECTIONS = 256
MAX_PER_USER = 4
_lock = threading.Lock()
_subscriptions = defaultdict(set)
_users = Counter()
_connections = 0


def publish(kind, key):
    """Call only after a committed and successful mutation."""
    with _lock:
        listeners = tuple(_subscriptions.get((kind, key), ()))
    for loop, event in listeners:
        try:
            loop.call_soon_threadsafe(event.set)
        except RuntimeError:
            pass  # The subscriber's event loop has already stopped.


def authorized(sid, kind, key):
    # Revalidate both session and membership, not only the cookie at handshake.
    user = auth.lookup(sid)
    if not user:
        return None
    uid = user['uid']
    with storage.control() as c:
        if kind == 'class':
            member = c.execute(
                "SELECT role FROM chat_members WHERE rid=? AND uid=? AND role IN ('member','mod')",
                (key, uid),
            ).fetchone()
            if not member:
                return None
        else:
            import food_exchange
            try:
                food_exchange.require(c, uid)
                food_exchange.participant(c, key, uid)
            except HTTPException:
                return None
    return uid


async def send(ws, kind):
    await asyncio.wait_for(ws.send_json({'type': kind}), timeout=5)


def install(app):
    @app.websocket('/api/realtime/{kind}/{key}')
    async def socket(ws: WebSocket, kind: str, key: str):
        global _connections
        expected = auth.origin or 'http://' + ws.headers.get('host', '')
        raw = ws.cookies.get(auth.cookie)
        if (kind not in ('class', 'exchange') or not re.fullmatch('[a-f0-9]{32}', key)
                or ws.headers.get('origin') != expected or not raw or len(raw) > 256):
            await ws.close(code=1008)
            return
        with _lock:
            admitted = _connections < MAX_CONNECTIONS
            if admitted:
                _connections += 1
        if not admitted:
            await ws.close(code=1013)
            return
        uid = None
        listener = None
        receiver = waiter = None
        topic = (kind, key)
        try:
            sid = auth.digest(raw)
            await ws.accept()
            # Page token is sent in the first frame, never in the URL or logs.
            msg = await asyncio.wait_for(ws.receive_text(), timeout=5)
            if len(msg) != 64 or not secrets.compare_digest(msg.encode(), auth.csrf(sid).encode()):
                await ws.close(code=1008)
                return
            candidate = await run_in_threadpool(authorized, sid, kind, key)
            if not candidate:
                await ws.close(code=1008)
                return
            event = asyncio.Event()
            listener = (asyncio.get_running_loop(), event)
            with _lock:
                if _users[candidate] < MAX_PER_USER:
                    uid = candidate
                    _users[uid] += 1
                    _subscriptions[topic].add(listener)
            if not uid:
                await ws.close(code=1013)
                return
            await send(ws, 'ready')
            receiver = asyncio.create_task(ws.receive())
            while True:
                waiter = asyncio.create_task(event.wait())
                done, _ = await asyncio.wait((receiver, waiter), timeout=HEARTBEAT,
                                             return_when=asyncio.FIRST_COMPLETED)
                if receiver in done:
                    packet = receiver.result()
                    if packet['type'] != 'websocket.disconnect':
                        await ws.close(code=1008)
                    break
                changed = waiter in done
                if not changed:
                    waiter.cancel()
                    await asyncio.gather(waiter, return_exceptions=True)
                else:
                    # Coalesce bursts rather than refreshing for each action.
                    await asyncio.sleep(.15)
                    event.clear()
                if await run_in_threadpool(authorized, sid, kind, key) != uid:
                    await ws.close(code=1008)
                    break
                await send(ws, 'changed' if changed else 'ping')
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError, KeyError):
            try:
                await ws.close(code=1001)
            except (RuntimeError, WebSocketDisconnect):
                pass
        except Exception:
            logging.warning('Chat realtime connection failed', exc_info=False)
            try:
                await ws.close(code=1011)
            except (RuntimeError, WebSocketDisconnect):
                pass
        finally:
            for task in (receiver, waiter):
                if task is not None and not task.done():
                    task.cancel()
            with _lock:
                if uid:
                    _subscriptions[topic].discard(listener)
                    if not _subscriptions[topic]:
                        del _subscriptions[topic]
                    _users[uid] -= 1
                    if not _users[uid]:
                        del _users[uid]
                _connections -= 1
            await asyncio.gather(*(t for t in (receiver, waiter) if t is not None), return_exceptions=True)
