import tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
import main, storage, auth, account, online, dishes, food_exchange as fx, food_plus
from test_web import browser, enter

API='/api/food-exchange'
class Exchange(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{}),(account,'_values',{}),(account,'hosted',False),(fx,'enabled',lambda:True)]:
            p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize()
        self.clients=[browser() for _ in range(3)]
        for i,c in enumerate(self.clients):
            enter(c,f'exchange{i}@example.org');self.addCleanup(c.close)
        self.a,self.b,self.c=self.clients
        self.day=str(fx.clock().date()+timedelta(days=1));self.name='عدس پلو';self.dish=dishes.key(self.name)
        for c in self.clients:self.seed(c)
    def principal(self,c):
        sid=auth.digest(c.cookies.get(auth.cookie));return online.principal(auth.lookup(sid)['uid'],sid)
    def seed(self,c,offer=False,venue='toranj'):
        with self.principal(c),storage.db() as db:
            db.execute('''INSERT INTO food_menu_items(source_ref,service_date,meal_type,restaurant_key,restaurant_name,restaurant_id,food_name,price_value,price_label,is_selectable,synced_at,reservation_id,person_group_id,wallet_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_ref) DO NOTHING''',('ref'+venue,self.day,'lunch',venue,'رستوران','1',self.name,10000,'1000',1,main.now_iso(),'r','1','1'))
            if offer:db.execute('''INSERT INTO food_selections(service_date,meal_type,item_ref,restaurant_key,restaurant_name,food_name,price_value,status,is_official_reserved,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)''',(self.day,'lunch','ref'+venue,venue,'رستوران',self.name,10000,'reserved',1,main.now_iso()))
    def post(self,c,kind,venue='toranj',**kw):
        return c.post(API+'/posts',json=dict(kind=kind,day=self.day,meal='lunch',venue=venue,dish=self.dish,**kw))
    def action(self,c,mid,action):return c.post(API+'/matches/'+mid+'/action',json={'action':action})
    def pair(self):
        self.seed(self.a,True);self.assertEqual(self.post(self.a,'offer').status_code,200);res=self.post(self.b,'request');self.assertEqual(res.status_code,200,res.text);return res.json()['match_id']
    def test_offer_ownership_and_request_eligibility(self):
        self.assertEqual(self.post(self.a,'offer').status_code,409)
        self.assertEqual(self.post(self.a,'request','klana').status_code,409)
        self.seed(self.a,True);self.assertEqual(self.post(self.a,'request').status_code,409)
        self.assertEqual(self.post(self.a,'offer').status_code,200);self.assertEqual(self.post(self.a,'offer').status_code,409)
    def test_board_no_identity_and_exact_match(self):
        self.seed(self.a,True);self.post(self.a,'offer');board=self.b.get(API).json()['board'];self.assertEqual(len(board),1);self.assertNotIn('owner',board[0]);self.assertNotIn('exchange0',str(board))
        self.seed(self.b,venue='klana');self.assertFalse(self.post(self.b,'request','klana').json()['matched']);self.assertTrue(self.post(self.c,'request').json()['matched']);self.assertEqual(self.a.get(API).json()['mine'][0]['state'],'matched')
    def test_fifo_same_second_and_no_duplicate(self):
        self.assertEqual(self.post(self.b,'request').status_code,200);self.assertEqual(self.post(self.c,'request').status_code,200);self.seed(self.a,True);self.assertTrue(self.post(self.a,'offer').json()['matched']);self.assertEqual(self.b.get(API).json()['mine'][0]['state'],'matched');self.assertEqual(self.c.get(API).json()['mine'][0]['state'],'open')
    def test_concurrent_claim(self):
        self.seed(self.a,True);self.post(self.a,'offer')
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda c:self.post(c,'request'),[self.b,self.c]))
        self.assertEqual([r.status_code for r in results],[200,200]);self.assertEqual(sum(r.json()['matched'] for r in results),1)
    def test_private_chat_confirm_no_university_write(self):
        mid=self.pair();url=API+'/matches/'+mid
        self.assertEqual(self.c.get(url).status_code,404);self.assertEqual(self.c.post(url+'/messages',json={'body':'spy'}).status_code,404);self.assertEqual(self.action(self.c,mid,'confirm').status_code,404)
        self.assertEqual(self.a.post(url+'/messages',json={'body':'سلام'}).status_code,200);self.assertEqual(self.b.get(url).json()['messages'][0]['body'],'سلام');self.assertFalse(self.b.get(url).json()['messages'][0]['mine']);self.assertEqual(self.a.post(url+'/messages',json={'body':'  '}).status_code,422)
        with patch.object(main,'confirm_food',side_effect=AssertionError('no official write')):
            self.assertEqual(self.action(self.a,mid,'confirm').json()['state'],'pending');self.assertEqual(self.action(self.a,mid,'confirm').json()['state'],'pending');self.assertEqual(self.action(self.b,mid,'confirm').json()['state'],'completed')
        self.assertEqual(self.a.get('/api/food/menu').json()['selections'][0]['is_official_reserved'],1);self.assertEqual(self.b.get('/api/food/menu').json()['selections'],[])
        self.assertEqual(self.b.post(url+'/messages',json={'body':'after'}).status_code,409);self.assertEqual(self.post(self.b,'request').status_code,409)
    def test_cancel_and_dispute(self):
        mid=self.pair();self.assertEqual(self.action(self.a,mid,'confirm').status_code,200);self.assertEqual(self.action(self.b,mid,'cancel').json()['state'],'disputed');self.assertEqual(self.post(self.a,'offer').status_code,409)
    def test_cancel_open_and_repost(self):
        p=self.post(self.b,'request').json()['id'];self.assertEqual(self.a.delete(API+'/posts/'+p).status_code,404);self.assertEqual(self.b.delete(API+'/posts/'+p).status_code,200);self.assertEqual(self.post(self.b,'request').status_code,200)
    def test_expiry_and_held_slots(self):
        self.post(self.b,'request');withheld=(self.day,'lunch')
        with self.principal(self.b):self.assertIn(withheld,fx.reserved_request_slots())
        with self.principal(self.c):self.assertNotIn(withheld,fx.reserved_request_slots())
        with patch.object(fx,'clock',return_value=fx.clock()+timedelta(days=3)):
            self.assertEqual(self.b.get(API).json()['mine'][0]['state'],'expired')
            with self.principal(self.b):self.assertNotIn(withheld,fx.reserved_request_slots())
    def test_stale_offer_not_matched(self):
        self.seed(self.a,True);self.post(self.a,'offer')
        with self.principal(self.a),storage.db() as c:c.execute('DELETE FROM food_selections')
        self.assertFalse(self.post(self.b,'request').json()['matched']);self.assertEqual(self.a.get(API).json()['mine'][0]['state'],'cancelled')
    def test_feature_flag_and_auth(self):
        self.assertEqual(browser().get(API).status_code,401)
        with patch.object(fx,'enabled',lambda:False):
            self.assertFalse(self.a.get(API).json()['enabled']);self.assertEqual(self.post(self.a,'request').status_code,403)
    def test_notification_and_plan(self):
        mid=self.pair()
        with self.principal(self.b),storage.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) AS n FROM notification_events WHERE kind='exchange'").fetchone()['n'],1)
        with self.principal(self.b):
            self.assertIn((self.day,'lunch'),fx.reserved_request_slots());p=food_plus.Rules(venues=['toranj'],foods=[self.dish],days=list(range(7)),meals=['lunch'],weekly_limit_rial=999999);self.assertEqual(food_plus.make_plan(p)['chosen'],[])
