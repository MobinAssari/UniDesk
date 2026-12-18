"""Focused SQLite transport tests; no university connection or main.py dependencies."""
import tempfile, unittest, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import patch
from fastapi import HTTPException
import storage, classroom as chat, food_exchange as fx

class ChatTransport(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(storage,'URL',''),(fx,'enabled',lambda:True),(fx.account,'hosted',False),(fx,'clock',lambda:datetime.now(timezone.utc))]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize();self.a='a'*32;self.b='b'*32;self.c='c'*32
        self.now=int(time.time())
        with storage.control() as c:
            for uid in (self.a,self.b,self.c):c.execute('INSERT INTO users VALUES(?,?,?,?)',(uid,uid,'unused',self.now))
            for pid,uid,kind in [('o',self.a,'offer'),('r',self.b,'request')]:
                c.execute('INSERT INTO exchange_posts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(pid,uid,kind,'2027-01-01','lunch','venue','dish','meal','matched',self.now,self.now+86400,1,'m'))
            c.execute('INSERT INTO exchange_matches VALUES(?,?,?,?,?,?,?,?,?,?,?)',('m','o','r',self.a,self.b,'pending',0,0,self.now,self.now,self.now+86400))
            chat.create(c,'room','Class');chat.add(c,'room',self.a,'manual');chat.add(c,'room',self.b,'manual')
        for uid in (self.a,self.b):self.as_user(uid,chat.act,'room',chat.Action(op='profile',text='Student',values=['Alias'],target='X',num=1))
    def as_user(self,uid,fn,*args):
        token=storage.identity.set(uid)
        try:return fn(*args)
        finally:storage.identity.reset(token)
    def send(self,uid,body='hello',nonce='nonce-123456789'):
        return self.as_user(uid,fx.message,'m',fx.Message(body=body,nonce=nonce))
    def get(self,uid):return self.as_user(uid,fx.detail,'m')
    def test_duplicate_and_conflict(self):
        self.assertEqual(self.send(self.a),self.send(self.a));self.assertEqual(len(self.get(self.b)['messages']),1)
        with self.assertRaises(HTTPException) as e:self.send(self.a,'different')
        self.assertEqual(e.exception.status_code,409)
    def test_concurrent_retry(self):
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:self.send(self.a),range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(len(self.get(self.a)['messages']),1)
    def test_private_and_author_scoped(self):
        self.send(self.a);self.send(self.b)
        self.assertEqual([x['mine'] for x in self.get(self.b)['messages']],[False,True])
        for call in (lambda:self.get(self.c),lambda:self.send(self.c)):
            with self.assertRaises(HTTPException) as e:call()
            self.assertEqual(e.exception.status_code,404)
    def test_polling_does_not_write(self):
        with storage.control() as c:before=c.execute('SELECT revision FROM exchange_guard').fetchone()[0]
        for _ in range(3):self.get(self.a)
        with storage.control() as c:self.assertEqual(before,c.execute('SELECT revision FROM exchange_guard').fetchone()[0])
    def test_rate_and_ack_after_close(self):
        for n in range(6):self.send(self.a,nonce='nonce-12345678'+str(n))
        with self.assertRaises(HTTPException) as e:self.send(self.a,nonce='nonce-1234567890')
        self.assertEqual(e.exception.status_code,429)
        with storage.control() as c:c.execute("UPDATE exchange_matches SET state='completed' WHERE id='m'")
        self.assertEqual(self.send(self.a,nonce='nonce-123456780')['seq'],1)
    def test_classroom_retry_and_access(self):
        a=chat.Action(op='send',text='hello',nonce='class-123456789')
        r=self.as_user(self.a,chat.act,'room',a)
        self.assertEqual(r,self.as_user(self.a,chat.act,'room',a))
        self.assertEqual(len(self.as_user(self.b,chat.feed,'room')['messages']),1)
        with self.assertRaises(HTTPException) as e:self.as_user(self.c,chat.feed,'room')
        self.assertEqual(e.exception.status_code,403)

if __name__=='__main__':unittest.main()
