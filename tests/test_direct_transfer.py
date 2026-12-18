import tempfile, unittest
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo
import main,storage,auth,account,online,direct_transfer as dt
from test_web import browser,enter
API='/api/direct-transfer'
class DirectTransfer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{}),(account,'hosted',False),(dt,'enabled',lambda:True)]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize();self.a,self.b=browser(),browser();self.addCleanup(self.a.close);self.addCleanup(self.b.close)
        enter(self.a,'direct1@example.org');enter(self.b,'direct2@example.org')
        self.person=dict(label='دوست آزمایشی',student_number='۰۱۲۳۴۵۶۷',national_code='۰۱۲۳۴۵۶۷۸۹',consent=True)
    def principal(self,c):
        sid=auth.digest(c.cookies.get(auth.cookie));return online.principal(auth.lookup(sid)['uid'],sid)
    def test_save_without_reservation_private_encrypted(self):
        r=self.a.post(API+'/recipients',json=self.person);self.assertEqual(r.status_code,200,r.text);rid=r.json()['id']
        a=self.a.get(API).json();self.assertEqual(a['reservations'],[]);self.assertEqual(a['contacts'][0]['national_code'],'••••6789');self.assertEqual(self.b.get(API).json()['contacts'],[])
        self.assertEqual(self.b.get(API+'/recipients/'+rid).status_code,404);self.assertEqual(self.b.delete(API+'/recipients/'+rid).status_code,404)
        self.assertEqual(self.a.get(API+'/recipients/'+rid).json()['student_number'],'01234567')
        with self.principal(self.a),storage.db() as c:
            row=dict(c.execute('SELECT * FROM transfer_recipients').fetchone());self.assertNotIn('0123456789',str(row));self.assertNotIn(self.person['label'],str(row))
        self.assertEqual(self.a.post(API+'/recipients',json={**self.person,'label':'نام جدید'}).json()['id'],rid)
        self.assertEqual(len(self.a.get(API).json()['contacts']),1);self.assertEqual(self.a.delete(API+'/recipients/'+rid).status_code,200);self.assertEqual(self.a.get(API).json()['contacts'],[])
    def test_consent_format_auth(self):
        self.assertEqual(browser().get(API).status_code,401)
        for p in ({**self.person,'consent':False},{**self.person,'national_code':'123'},{**self.person,'student_number':'abc'}):self.assertEqual(self.a.post(API+'/recipients',json=p).status_code,422)
    def test_preflight_never_finalizes(self):
        p={'item_ref':'fake','recipient':self.person,'authorized':True}
        with patch.object(dt,'check_live') as live:
            self.assertEqual(self.a.post(API+'/preflight',json=p).status_code,409);live.assert_not_called()
        day=str(datetime.now(ZoneInfo('Asia/Tehran')).date()+timedelta(days=1))
        with self.principal(self.a),storage.db() as c:
            c.execute('''INSERT INTO food_menu_items(source_ref,service_date,meal_type,restaurant_key,restaurant_name,restaurant_id,food_name,price_value,price_label,is_selectable,synced_at,reservation_id,person_group_id,wallet_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',('fake',day,'lunch','toranj','رستوران','1','غذا',10000,'1000',1,main.now_iso(),'12','1','1'))
            c.execute('''INSERT INTO food_selections(service_date,meal_type,item_ref,restaurant_key,restaurant_name,food_name,price_value,status,is_official_reserved,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',(day,'lunch','fake','toranj','رستوران','غذا',10000,'reserved',1,main.now_iso()))
        with patch.object(dt,'check_live',return_value={'state':'response_unverified','http_status':200}) as live:
            self.assertEqual(self.a.post(API+'/preflight',json={**p,'authorized':False}).status_code,422);live.assert_not_called()
            self.assertEqual(self.b.post(API+'/preflight',json=p).status_code,409);live.assert_not_called()
            r=self.a.post(API+'/preflight',json=p);self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['official_transfer']);self.assertFalse(r.json()['recipient_verified']);live.assert_called_once()
        self.assertEqual(self.a.get('/api/food/menu').json()['selections'][0]['is_official_reserved'],1)
