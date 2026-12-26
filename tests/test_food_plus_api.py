"""Isolated contract tests; no connection to AUT or production databases."""
import importlib.util, sys, types, unittest, sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.testclient import TestClient

class APITest(unittest.TestCase):
    def setUp(self):
        # Notification persistence is covered separately with a real test account.
        events=patch.dict(sys.modules,{'notifications':unittest.mock.Mock(spec=['safe','track','auto'])})
        events.start()
        self.addCleanup(events.stop)
        self.conn=sqlite3.connect(':memory:',check_same_thread=False);self.conn.row_factory=sqlite3.Row
        self.conn.execute('PRAGMA foreign_keys=ON');self.conn.execute('CREATE TABLE users(uid TEXT PRIMARY KEY)');self.conn.executemany('INSERT INTO users VALUES(?)',[('u1',),('u2',)])
        self.conn.execute('''CREATE TABLE food_selections(service_date TEXT,meal_type TEXT,item_ref TEXT,restaurant_key TEXT,restaurant_name TEXT,meal_site TEXT,food_name TEXT,price_value INTEGER,status TEXT,is_official_reserved INTEGER,updated_at TEXT,PRIMARY KEY(service_date,meal_type))''');self.conn.commit()
        self.conn.execute('CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT)')
        self.uid=ContextVar('test_uid',default='u1'); self.settings={};self.calls=[]
        @contextmanager
        def conn():
            with self.conn:yield self.conn
        @contextmanager
        def lock():yield
        self.account=types.SimpleNamespace(enabled=True,read=lambda:('test','secret'))
        modules={'storage':types.SimpleNamespace(control=conn,db=conn,identity=self.uid),'dishes':types.SimpleNamespace(names=lambda c:{'x':'غذا','y':'غذای دیگر'}),'account':self.account}
        spec=importlib.util.spec_from_file_location('food_plus_test_module',Path(__file__).resolve().parents[1]/'food_plus.py');self.mod=importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules,modules):spec.loader.exec_module(self.mod)
        self.base=types.SimpleNamespace(FOOD_VENUES={'a':'اول','b':'دوم'},get_setting=lambda k,d='':self.settings.get(k,d),set_setting=lambda k,v:self.settings.update({k:v}),datetime=datetime,_tehran_timezone=lambda:timezone.utc,_food_change=lock,now_iso=lambda:'test',sync_food=lambda **k:{'venues_with_errors':0,'weeks_saved':2,'venues_synced':2,'accessible_venues':['a','b'],'fresh_errors':[],'fresh_ranges':[{'restaurant_key':v,'week_key':w} for v in ('a','b') for w in ('current','next')]},get_food_menu=self.menu,food_registration_preview=self.preview,ConfirmFood=lambda **k:k,confirm_food=self.confirm)
        self.app=FastAPI();self.mod.install(self.app,self.base);self.client=TestClient(self.app)
        self.settings.update({'account_menu_refs':'["ref"]','food_person_group_id':'g','food_wallet_id':'1'})
    def tearDown(self):self.client.close();self.conn.close()
    def menu(self):
        return {'items':[dict(source_ref='ref',dish_key='x',food_name='غذا',restaurant_key='a',restaurant_name='اول',meal_site='',restaurant_id='1',reservation_id='reservation1234',price_label='100',price_value=100,service_date=datetime.now(timezone.utc).date().isoformat(),meal_type='lunch',is_selectable=1,is_reserved=0,data_food_options='',data_precount=0,person_group_id='g',wallet_id='1')],'selections':[dict(x) for x in self.conn.execute('SELECT * FROM food_selections')]}
    def preview(self):return {'items':[dict(x,ready=True,person_group_id='g',wallet_id='1') for x in self.menu()['selections'] if not x['is_official_reserved']]}
    def confirm(self,body):
        self.calls.append(body)
        for ref in body['refs']:self.conn.execute('UPDATE food_selections SET is_official_reserved=1 WHERE item_ref=?',(ref,))
        self.conn.commit();return {'results':[{'item_ref':r,'success':True} for r in body['refs']]}
    def enable(self):
        p={'enabled':True,'venues':['a'],'foods':['x'],'days':list(range(7)),'meals':['lunch'],'weekly_limit_rial':1000}
        self.assertEqual(self.client.put('/api/food-plus/rules',json=p).status_code,200)
    def test_shared_and_pair(self):
        self.client.put('/api/food-plus/reviews/a/x',json={'score':5,'body':'test'})
        self.uid.set('u2'); self.client.put('/api/food-plus/reviews/a/x',json={'score':3,'body':'other'})
        self.client.put('/api/food-plus/reviews/b/x',json={'score':1})
        a=self.client.get('/api/food-plus/reviews/a/x').json();b=self.client.get('/api/food-plus/reviews/b/x').json()
        self.assertEqual((a['average'],a['count'],b['average']),(4,2,1));self.assertNotIn('author',a['comments'][0]);self.assertNotIn('u1',str(a))
    def test_update_delete_own(self):
        for s in [5,2]:self.client.put('/api/food-plus/reviews/a/x',json={'score':s})
        self.uid.set('u2');self.client.delete('/api/food-plus/reviews/a/x');self.assertEqual(self.client.get('/api/food-plus/reviews/a/x').json()['average'],2)
        self.uid.set('u1');self.client.delete('/api/food-plus/reviews/a/x');self.assertEqual(self.client.get('/api/food-plus/reviews/a/x').json()['count'],0)
    def test_bad_score(self):self.assertEqual(self.client.put('/api/food-plus/reviews/a/x',json={'score':6}).status_code,422)
    def test_disabled_default(self):self.assertTrue(self.client.post('/api/food-plus/run?manual=true').json()['skipped']);self.assertEqual(self.calls,[])
    def test_automatic_confirm_once(self):
        self.enable();r=self.client.post('/api/food-plus/run?manual=true').json();self.assertEqual(r['state'],'done',r);self.assertEqual(r['confirmed'],1);self.client.post('/api/food-plus/run?manual=true');self.assertEqual(len(self.calls),1)
    def test_partial_sync(self):
        self.enable();self.base.sync_food=lambda **k:{'venues_with_errors':1,'weeks_saved':2,'venues_synced':2};self.assertEqual(self.client.post('/api/food-plus/run?manual=true').json()['state'],'skipped');self.assertEqual(self.calls,[])
    def test_uncertain_pauses(self):
        self.enable()
        def fail(body):self.calls.append(body);raise RuntimeError('lost reply')
        self.base.confirm_food=fail
        self.assertEqual(self.client.post('/api/food-plus/run?manual=true').json()['state'],'review');self.assertTrue(self.client.post('/api/food-plus/run?manual=true').json()['skipped']);self.assertEqual(len(self.calls),1)
    def test_hosted_no_booking(self):
        self.account.enabled=False;p={'enabled':True,'venues':['a'],'foods':['x'],'days':[0],'meals':['lunch'],'weekly_limit_rial':1000};self.assertEqual(self.client.put('/api/food-plus/rules',json=p).status_code,422)
if __name__=='__main__':unittest.main()
