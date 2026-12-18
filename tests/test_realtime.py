"""Authenticated socket + actual HTTP route tests, using SQLite and ASGI clients."""
import time
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import auth
import classroom as chat
import food_exchange as fx
import realtime
import storage
import test_chat_transport as fixtures

BASE = 'http://127.0.0.1:8766'
RID = 'd' * 32
MID = 'e' * 32


class Realtime(unittest.TestCase):
    def setUp(self):
        fixture = fixtures.ChatTransport()
        # Reuse the isolated database setup without running those tests twice.
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.a, self.b, self.c = fixture.a, fixture.b, fixture.c
        self.raw = {uid: 'test-token-' + uid for uid in (self.a, self.b, self.c)}
        with storage.control() as c:
            chat.create(c, RID, 'Socket room')
            for uid in (self.a, self.b):
                chat.add(c, RID, uid, 'manual')
            for uid, raw in self.raw.items():
                c.execute('INSERT INTO sessions VALUES(?,?,?)', (auth.digest(raw), uid, int(time.time()) + 600))
            for pid,uid,kind in [('o2',self.a,'offer'),('r2',self.b,'request')]:
                c.execute('INSERT INTO exchange_posts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(pid,uid,kind,'2027-01-02','lunch','venue','dish','meal','matched',fixture.now,fixture.now+86400,1,MID))
            c.execute('INSERT INTO exchange_matches VALUES(?,?,?,?,?,?,?,?,?,?,?)',(MID,'o2','r2',self.a,self.b,'pending',0,0,fixture.now,fixture.now,fixture.now+86400))
        for uid in (self.a,self.b):
            fixture.as_user(uid,chat.act,RID,chat.Action(op='profile',text='Student',values=['Alias'],target='X',num=1))
        app = FastAPI()
        auth.install(app)
        app.include_router(chat.router)
        app.include_router(fx.router)
        realtime.install(app)
        self.app = app
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.clients = {
            uid: self.stack.enter_context(TestClient(app, base_url=BASE, headers={
                'Origin': BASE, 'X-UD-Page': self.token(uid)
            }, cookies={auth.cookie: self.raw[uid]}))
            for uid in self.raw
        }

    def token(self, uid):
        return auth.csrf(auth.digest(self.raw[uid]))

    def connect(self, uid, kind='class', key=RID, **kwargs):
        return self.clients[uid].websocket_connect(f'ws://127.0.0.1:8766/api/realtime/{kind}/{key}', **kwargs)

    def ready(self, sock, uid):
        sock.send_text(self.token(uid))
        self.assertEqual(sock.receive_json(), {'type':'ready'})

    def test_class_committed_signal_only(self):
        a,b = self.clients[self.a], self.clients[self.b]
        with self.connect(self.b) as sock:
            self.ready(sock, self.b)
            r=a.post(f'/api/chat/{RID}/act',json={'op':'send','text':'socket message','nonce':'nonce-1234567890'})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(sock.receive_json(),{'type':'changed'})
            self.assertEqual(b.get(f'/api/chat/{RID}/feed').json()['messages'][0]['text'],'socket message')
            # Retry acknowledged, no duplicate DB message.
            self.assertEqual(a.post(f'/api/chat/{RID}/act',json={'op':'send','text':'socket message','nonce':'nonce-1234567890'}).json(),r.json())
            self.assertEqual(len(b.get(f'/api/chat/{RID}/feed').json()['messages']),1)

    def test_exchange_committed_signal_only(self):
        with self.connect(self.b,'exchange',MID) as sock:
            self.ready(sock,self.b)
            r=self.clients[self.a].post(f'/api/food-exchange/matches/{MID}/messages',json={'body':'private','nonce':'nonce-1234567890'})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(sock.receive_json(),{'type':'changed'})
            self.assertEqual(self.clients[self.b].get(f'/api/food-exchange/matches/{MID}').json()['messages'][0]['body'],'private')
            self.assertEqual(self.clients[self.c].get(f'/api/food-exchange/matches/{MID}').status_code,404)

    def test_origin_session_token_and_membership(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.connect(self.a,headers={'Origin':'https://evil.example'}):
                pass
        for kind,key in [('class',RID),('exchange',MID)]:
            with self.assertRaises(WebSocketDisconnect) as cm:
                with self.connect(self.c,kind,key) as sock:
                    sock.send_text(self.token(self.c))
                    sock.receive_json()
            self.assertEqual(cm.exception.code,1008)
        with self.assertRaises(WebSocketDisconnect) as cm:
            with self.connect(self.a) as sock:
                sock.send_text('x'*64);sock.receive_json()
        self.assertEqual(cm.exception.code,1008)
        with self.assertRaises(WebSocketDisconnect):
            with self.connect(self.a,headers={'Cookie': 'unrelated=none'}):
                pass

    def test_revocation_and_heartbeat(self):
        with patch.object(realtime,'HEARTBEAT',.1):
            with self.connect(self.b) as sock:
                self.ready(sock,self.b)
                self.assertEqual(sock.receive_json(),{'type':'ping'})
                with storage.control() as c:
                    c.execute('DELETE FROM sessions WHERE uid=?',(self.b,))
                with self.assertRaises(WebSocketDisconnect) as cm:
                    sock.receive_json()
                self.assertEqual(cm.exception.code,1008)

    def test_member_revocation_on_change(self):
        with self.connect(self.b) as sock:
            self.ready(sock,self.b)
            with storage.control() as c:
                c.execute("UPDATE chat_members SET role='banned' WHERE rid=? AND uid=?",(RID,self.b))
            realtime.publish('class',RID)
            with self.assertRaises(WebSocketDisconnect) as cm:
                sock.receive_json()
            self.assertEqual(cm.exception.code,1008)

    def test_limit_and_no_client_mutations(self):
        with patch.object(realtime,'MAX_PER_USER',1):
            with self.connect(self.a) as sock:
                self.ready(sock,self.a)
                with self.assertRaises(WebSocketDisconnect) as cm:
                    with self.connect(self.a) as extra:
                        extra.send_text(self.token(self.a));extra.receive_json()
                self.assertEqual(cm.exception.code,1013)
                sock.send_text('{"type":"send","body":"not allowed"}')
                with self.assertRaises(WebSocketDisconnect) as cm:
                    sock.receive_json()
                self.assertEqual(cm.exception.code,1008)
        self.assertEqual(self.clients[self.a].get(f'/api/chat/{RID}/feed').json()['messages'],[])

    def test_no_signal_for_private_read_or_failed_write(self):
        a=self.clients[self.a]
        with patch.object(realtime,'publish') as publish:
            self.assertEqual(a.post(f'/api/chat/{RID}/act',json={'op':'read','num':1}).status_code,200)
            self.assertEqual(a.post(f'/api/chat/{RID}/act',json={'op':'send','text':'invalid','nonce':''}).status_code,422)
            publish.assert_not_called()

    def test_topic_isolation_and_cleanup(self):
        # Subscribers from different topics cannot be awakened by the wrong signal.
        with self.connect(self.a) as s1,self.connect(self.b,'exchange',MID) as s2:
            self.ready(s1,self.a);self.ready(s2,self.b)
            self.assertEqual(len(realtime._subscriptions[('class',RID)]),1)
            self.assertEqual(len(realtime._subscriptions[('exchange',MID)]),1)
            realtime.publish('class',RID)
            self.assertEqual(s1.receive_json(),{'type':'changed'})
            realtime.publish('exchange',MID)
            self.assertEqual(s2.receive_json(),{'type':'changed'})
        self.assertFalse(realtime._subscriptions)
        self.assertEqual(realtime._connections,0)

if __name__ == '__main__':
    unittest.main()
