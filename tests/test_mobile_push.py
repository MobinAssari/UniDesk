import base64,tempfile,time,unittest
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
import auth, storage, online, mobile_push as push, notifications as n, main
from test_web import browser,enter

enc=lambda b:base64.urlsafe_b64encode(b).decode().rstrip('=')
def payload(endpoint='https://fcm.googleapis.com/fcm/send/example-token'):
    return {'endpoint':endpoint,'keys':{'p256dh':enc(b'\x04'+b'a'*64),'auth':enc(b'b'*16)}}
class MobilePush(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{})]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize();self.a,self.b=browser(),browser()
        for c,name in [(self.a,'one@example.org'),(self.b,'two@example.org')]:
            enter(c,name);self.addCleanup(c.close)
        self.sid=auth.digest(self.a.cookies.get(auth.cookie));self.uid=auth.lookup(self.sid)['uid']
    def test_disabled_and_public_shell(self):
        with patch.object(push,'configured',return_value=False):
            self.assertFalse(self.a.get('/api/mobile-push').json()['available'])
            self.assertEqual(self.a.put('/api/mobile-push',json=payload()).status_code,503)
        for path in ['/static/offline.html','/static/offline-crypto.js','/static/offline-view.js','/sw.js','/static/ud-maskable.png']:
            res=browser().get(path);self.assertEqual(res.status_code,200,path);self.assertEqual(res.headers['cache-control'],'no-store')
        self.assertEqual(browser().get('/api/mobile-push').status_code,401)
    def test_endpoint_validation(self):
        with patch.object(push,'configured',return_value=True):
            for url in ['http://fcm.googleapis.com/fcm/send/a','https://127.0.0.1/a','https://fcm.googleapis.com.evil.test/fcm/send/a','https://fcm.googleapis.com:443/fcm/send/a','https://fcm.googleapis.com/fcm/send/a?x=1','https://fcm.googleapis.com/fcm/send/../a','https://fcm.googleapis.com/fcm/send/%2e%2e/a','https://fcm.googleapis.com@evil.test/fcm/send/a','https://fcm.googleapis.com/other/a']:
                self.assertEqual(self.a.put('/api/mobile-push',json=payload(url)).status_code,422,url)
            self.assertEqual(self.a.put('/api/mobile-push',json=payload()).status_code,200)
            self.assertTrue(self.a.get('/api/mobile-push').json()['enabled']);self.assertFalse(self.b.get('/api/mobile-push').json()['enabled'])
            self.b.delete('/api/mobile-push');self.assertTrue(self.a.get('/api/mobile-push').json()['enabled'])
    def test_delivery_generic_dedup_and_logout(self):
        with patch.object(push,'configured',return_value=True),patch.object(push,'send',return_value=201) as send:
            self.a.put('/api/mobile-push',json=payload())
            now=datetime.now(main._tehran_timezone())
            with online.principal(self.uid,self.sid):
                with storage.control() as c:c.execute('UPDATE mobile_push_subscriptions SET created=? WHERE sid=?',(int(time.time())-100,self.sid))
                e={'id':'new','kind':'menu','title':'private','body':'secret','created_at':now.isoformat(),'read_at':None}
                p=n.Prefs(quiet_start=now.hour,quiet_end=(now.hour+1)%24)
                push.deliver(p,now,[e]);send.assert_not_called()
                p=n.Prefs(quiet_start=0,quiet_end=0)
                push.deliver(p,now,[e]);push.deliver(p,now,[e]);self.assertEqual(send.call_count,1)
                self.assertNotIn('secret',str(send.call_args));self.assertNotIn('private',str(send.call_args))
            self.a.post('/auth/logout')
            with storage.control() as c:self.assertFalse(c.execute('SELECT sid FROM mobile_push_subscriptions WHERE sid=?',(self.sid,)).fetchone())
    def test_gone_and_expired_session(self):
        with patch.object(push,'configured',return_value=True),patch.object(push,'send',return_value=410) as send:
            self.a.put('/api/mobile-push',json=payload());now=datetime.now(main._tehran_timezone())
            with online.principal(self.uid,self.sid):
                with storage.control() as c:c.execute('UPDATE mobile_push_subscriptions SET created=? WHERE sid=?',(int(time.time())-100,self.sid))
                push.deliver(n.Prefs(quiet_start=0,quiet_end=0),now,[{'id':'a','kind':'menu','created_at':now.isoformat()}]);self.assertEqual(send.call_count,1)
            self.assertFalse(self.a.get('/api/mobile-push').json()['enabled'])
