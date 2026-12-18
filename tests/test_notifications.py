import unittest,tempfile,time
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
import main,storage,auth,account,online,notifications as n,management
from test_web import browser,enter

class Notifications(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{}),(account,'_values',{}),(n,'TOKEN','12345:fake_token'),(n,'BOT','unidesk_test_bot'),(n,'_cursor','')]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize();self.a,self.b=browser(),browser()
        for c,name in [(self.a,'first@example.org'),(self.b,'second@example.org')]:
            enter(c,name);self.addCleanup(c.close)
        self.sid=auth.digest(self.a.cookies.get(auth.cookie));self.uid=auth.lookup(self.sid)['uid']
    def context(self):return online.principal(self.uid,self.sid)
    def settings(self,**kw):
        result=self.a.put('/api/notifications/preferences',json=kw);self.assertEqual(result.status_code,200,result.text)
    def test_isolation_dedup_read(self):
        with self.context():
            self.assertTrue(n.emit('menu','2027-01-01','منوی تازه','secret'))
            self.assertFalse(n.emit('menu','2027-01-01','منوی تازه','secret'))
        a=self.a.get('/api/reminders').json();self.assertEqual(len(a),1);self.assertEqual(self.b.get('/api/reminders').json(),[])
        self.assertEqual(self.b.post('/api/reminders/'+a[0]['id']+'/read').status_code,404)
        self.assertEqual(self.a.post('/api/reminders/'+a[0]['id']+'/read').status_code,200)
        self.assertTrue(self.a.get('/api/reminders').json()[0]['read_at'])
    def test_background_reminder(self):
        due=(datetime.now(main._tehran_timezone())+timedelta(minutes=30)).isoformat()
        self.a.post('/api/tasks',json={'title':'private assignment','due_at':due})
        n.scan();a=self.a.get('/api/reminders').json();self.assertTrue(a,a);self.assertFalse(self.b.get('/api/reminders').json())
        with self.context():n.scan_user(None)
        self.assertEqual(len(self.a.get('/api/reminders').json()),len(a))
    def test_analytics_consent_admin(self):
        self.a.post('/api/notifications/usage/food');self.settings(analytics=True)
        for i in range(2):self.assertEqual(self.a.post('/api/notifications/usage/food').status_code,200)
        self.assertEqual(self.a.get('/api/notifications/analytics').status_code,403)
        with storage.control() as c:management.state_update(c,self.uid,'admin_flag',1)
        out=self.a.get('/api/notifications/analytics').json();self.assertEqual(out['events'],[{'event':'food','users':1,'user_days':1}])
        self.settings(analytics=False);self.assertEqual(self.a.get('/api/notifications/analytics').json()['events'],[])
    def test_telegram_link_replay_quiet_and_dedup(self):
        self.settings(telegram=True,quiet_start=0,quiet_end=0)
        r=self.a.post('/api/notifications/telegram/link').json();code=r['url'].split('=')[1]
        def update(chat,kind='private'):
            return {'message':{'chat':{'id':chat,'type':kind},'from':{'id':chat},'text':'/start '+code}}
        with patch.object(n,'send',return_value=True) as send:
            n.accept(update(5,'group'));self.assertFalse(self.a.get('/api/notifications/preferences').json()['linked'])
            n.accept(update(10));n.accept(update(20));self.assertTrue(self.a.get('/api/notifications/preferences').json()['linked'])
            with self.context():
                n.emit('moodle','1','private title','private body')
                send.reset_mock();now=datetime.now(main._tehran_timezone())
                n.deliver(n.Prefs(telegram=True,quiet_start=now.hour,quiet_end=(now.hour+1)%24),now);send.assert_not_called()
                n.deliver(n.prefs(),now);n.deliver(n.prefs(),now)
                self.assertEqual(send.call_count,1);self.assertEqual(send.call_args.args[0],'10');self.assertNotIn('private',send.call_args.args[1])
        self.a.post('/api/notifications/telegram/unlink');self.assertFalse(self.a.get('/api/notifications/preferences').json()['linked'])
    def test_menu_and_moodle_events(self):
        with self.context():
            day=str(main._food_week_start(str(datetime.now(main._tehran_timezone()).date()))+timedelta(days=7));venue='toranj'
            item=dict(service_date=day,meal_type='lunch',restaurant_key=venue,restaurant_id=main.FOOD_RESTAURANT_IDS[venue],food_name='عدس پلو',price_value=10000,is_selectable=True)
            payload=main.FoodMenuImportIn(page_url='https://food.aut.ac.ir/Reserves',items=[item],venues_checked=[venue],week_ranges=[dict(restaurant_key=venue,range_start=day,range_end=day,week_key='next')])
            result=main._save_menu(payload);n.menu(result);n.menu(result)
            n.moodle({})
            with storage.db() as c:c.execute("INSERT INTO tasks(title,source,source_ref,created_at) VALUES('new','aut_moodle','aut-moodle:99',?)",(main.now_iso(),))
            n.moodle({});n.moodle({});n.auto({'state':'done','at':123,'message':'confirmed'})
        self.assertEqual(sorted(x['kind'] for x in self.a.get('/api/reminders').json()),['auto','menu','moodle'])
    def test_disabled(self):
        self.settings(kinds=[])
        with self.context():self.assertFalse(n.emit('auto','x','test','test'))
        self.assertEqual(self.a.get('/api/reminders').json(),[])
