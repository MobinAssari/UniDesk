import tempfile,unittest,time
from pathlib import Path
from unittest.mock import patch
import main,storage,auth,account,online,food_plus,management
from test_web import browser,enter

class Online(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{}),(account,'_values',{}),(account,'enabled',True)]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize()
        self.a,self.b=browser(),browser()
        for c,name in [(self.a,'first@example.org'),(self.b,'second@example.org')]:
            enter(c,name);self.addCleanup(c.close)
        self.aid=auth.digest(self.a.cookies.get(auth.cookie));self.bid=auth.digest(self.b.cookies.get(auth.cookie))
    def connect(self,c,name='student'):
        return c.post('/api/profile/university/save',json={'username':name,'password':'fake-only','consent':True})
    def test_hosted_opt_in(self):
        with patch.object(auth,'remote',True),patch.object(account,'hosted',True),patch.object(account,'claim_key','testkey'*8):
            self.assertEqual(self.a.post('/api/profile/university/save',json={'username':'student','password':'test'}).status_code,403)
            self.assertEqual(self.connect(self.a).status_code,200)
            self.assertGreater(self.a.post('/api/profile/university/status').json()['expires_at'],time.time()+3600)
            self.assertEqual(self.b.post('/api/profile/university/status').json()['username'],'')
            self.assertEqual(self.a.post('/api/connectors/aut/sync?guided=true').status_code,403)
    def test_schedule_isolates_and_revokes(self):
        self.connect(self.a,'one');self.connect(self.b,'two');seen=[]
        def run():seen.append((storage.identity.get(),storage.session_id.get(),account.read()[0]))
        with patch.object(food_plus,'run',side_effect=run):
            online.tick();self.assertEqual({x[2] for x in seen},{'one','two'})
            self.assertEqual(len({x[0] for x in seen}),2)
            self.assertIsNone(storage.identity.get(None))
            self.a.post('/auth/logout');seen.clear();online.tick();self.assertEqual([x[2] for x in seen],['two'])
            with storage.control() as c:
                uid=c.execute('SELECT uid FROM sessions WHERE sid=?',(self.bid,)).fetchone()['uid']
                management.state_update(c,uid,'blocked',1)
            seen.clear();online.tick();self.assertEqual(seen,[])
    def test_device_reconnect_and_shared_reviews(self):
        self.connect(self.a)
        with browser() as other:
            enter(other,'first@example.org','login')
            self.a.post('/api/experience',json={'theme':'light'})
            self.assertIn('data-theme="light"',other.get('/').text)
            self.connect(other)
            self.assertFalse(self.a.post('/api/profile/university/status').json()['username'])
        key=self.a.get('/api/food-plus/catalog').json()['foods'][0]['key']
        venue=next(iter(main.FOOD_VENUES));path=f'/api/food-plus/reviews/{venue}/{key}'
        self.assertEqual(self.a.put(path,json={'score':5,'body':'good'}).status_code,200)
        self.assertEqual(self.b.put(path,json={'score':3,'body':'okay'}).status_code,200)
        self.assertEqual(self.b.get(path).json()['average'],4)
        self.assertNotIn('first@example.org',str(self.b.get(path).json()))
        self.b.delete(path);self.assertEqual(self.a.get(path).json()['count'],1)
    def test_expired_and_restart(self):
        self.connect(self.a)
        with account._lock:
            n,p,_,uid=account._values[self.aid];account._values[self.aid]=(n,p,time.time()-1,uid)
        self.assertFalse(account.candidates());self.assertFalse(self.a.post('/api/profile/university/status').json()['username'])
        self.connect(self.a);account._values.clear()
        self.assertFalse(self.a.post('/api/profile/university/status').json()['username'])
    def test_claim_after_verified_login(self):
        with patch.object(account,'hosted',True),patch.object(account,'claim_key','testkey'*8):
            self.connect(self.a)
            with storage.control() as c:
                uid=c.execute('SELECT uid FROM sessions WHERE sid=?',(self.aid,)).fetchone()['uid']
            with online.principal(uid,self.aid):account.ensure_claim('student',verified=True)
            self.assertEqual(self.connect(self.b).status_code,409)
            with storage.control() as c:
                row=c.execute('SELECT * FROM aut_claims').fetchone();self.assertNotIn('student',row['fingerprint'])
    def test_background_full_flow(self):
        from datetime import datetime,timedelta
        import dishes
        day=main._food_week_start(datetime.now(main._tehran_timezone()).date().isoformat())
        dates=[datetime.now(main._tehran_timezone()).date(),day+timedelta(days=7)]
        venue='toranj';name='عدس پلو';writes=[];reserved=set()
        def fake(url,payload=None):
            if payload:
                for x in payload['reservations']:
                    writes.append(x['item_ref']);reserved.add(x['service_date'])
                return {'results':[{'item_ref':x['item_ref'],'success':True} for x in payload['reservations']]}
            return dict(page_url='https://food.aut.ac.ir/Reserves',accessible_venues=[venue],venues_checked=[venue],person_group_id='3',wallet_id='1',
                items=[dict(service_date=str(d),meal_type='lunch',restaurant_key=venue,restaurant_id=main.FOOD_RESTAURANT_IDS[venue],food_name=name,price_value=100000,price_label='100000',reservation_id='testreservation123'+str(i),is_selectable=True,is_reserved=str(d) in reserved) for i,d in enumerate(dates)],
                week_ranges=[dict(restaurant_key=venue,range_start=str(d),range_end=str(d),week_key=w) for d,w in zip(dates,['current','next'])])
        self.connect(self.a)
        with patch.object(main.university,'read',side_effect=fake):
            self.assertEqual(self.a.post('/api/food/sync').status_code,200)
            self.assertEqual(self.a.put('/api/food-plus/rules',json=dict(enabled=True,venues=[venue],foods=[dishes.key(name)],days=list(range(7)),meals=['lunch'],weekly_limit_rial=200000)).status_code,200)
            online.tick() # no HTTP run call and no browser JS timer
            result=self.a.get('/api/food-plus/rules').json()['last']
            self.assertEqual(result['state'],'done',result)
            self.assertEqual(len(writes),2)
            online.tick();self.assertEqual(len(writes),2)
            self.assertEqual(len(self.a.get('/api/food/menu').json()['selections']),2)
            self.assertFalse(self.b.get('/api/food/menu').json()['selections'])
    def test_startup_status(self):
        online.start()
        try:self.assertTrue(self.a.get('/api/online/status').json()['scheduler_running'])
        finally:online.stop()
        self.assertFalse(self.a.get('/api/online/status').json()['scheduler_running'])

if __name__=='__main__':unittest.main()
