import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timedelta
import main,storage,auth,account,online,dishes
from food_insights import insights,quality
from test_web import browser,enter

V={'a':'اول','b':'دوم'}
P={'foods':['x'],'venues':['a','b'],'days':list(range(7)),'meals':['lunch','dinner']}
T='2026-12-17'

def item(d='x',v='a',day=T,m='lunch',**kw):
    return dict(dish_key=d,restaurant_key=v,service_date=day,meal_type=m,food_name=d,source_ref=d+v+day+m,price_value=10000,price_label='1000',is_selectable=1,reservation_id='r',restaurant_id='v',**kw)
def selection(d='x',v='a',day=T,m='lunch',official=1,**kw):
    return dict(dish_key=d,restaurant_key=v,service_date=day,meal_type=m,food_name=d,price_value=10000,is_official_reserved=official,**kw)
def rating(d='x',v='a',avg=4,n=5):return dict(dish=d,venue=v,name=d,average=avg,count=n)
def own(d='x',v='a',s=5):return dict(dish=d,venue=v,score=s)
def run(items=(),selections=(),reviews=(),mine=(),prefs=P,days=30):return insights({'items':items,'selections':selections},reviews,mine,prefs,V,T,days)

class Rules(unittest.TestCase):
    def test_small_sample(self):self.assertGreater(quality(4.6,30),quality(5,1))
    def test_preferences_and_dislike(self):
        d=run([item(),item('y'),item('x','b')],mine=[own('x','a',1),own('x','b',5)])
        self.assertEqual(d['recommendations'][0]['venue'],'b')
    def test_exclude_occupied_unavailable_and_venues(self):
        d=run([item(),item(day='2026-12-18',data_food_options='x'),item(v='b',day='2026-12-19'),item(day='2026-12-20',is_reserved=1),item(day='2026-12-21')],[selection(official=0)],prefs={**P,'venues':['a']})
        self.assertEqual([x['service_date'] for x in d['recommendations']],['2026-12-21'])
    def test_history(self):
        d=run(selections=[selection(day='2026-12-10'),selection(day='2026-12-16',official=0),selection(day='2026-12-15',registration_message='checking_change'),selection(day='2026-12-18'),selection(day='2026-10-01')],days=30)['history']
        self.assertEqual((d['past']['count'],d['past']['total_rial'],d['future']['count']),(1,10000,1))
    def test_comparison_and_popular(self):
        d=run(reviews=[rating(avg=5,n=1),rating('y',avg=4.6,n=30),rating(v='b',avg=3,n=10)])
        self.assertEqual(d['popular'][0]['foods'][0]['dish'],'y');self.assertEqual(len(d['comparisons'][0]['venues']),2)
    def test_additions_not_mutating(self):
        prefs={**P,'foods':['x']};d=run(reviews=[rating('y')],mine=[own('y',s=4)],prefs=prefs)
        self.assertEqual(d['additions'][0]['dish'],'y');self.assertEqual(prefs['foods'],['x'])
    def test_unknown_and_no_data(self):
        d=run([item('z')],prefs={**P,'foods':[],'venues':[]});self.assertIn('هنوز اطلاعات کافی',d['recommendations'][0]['reasons'][0]);self.assertEqual(d['history']['past']['count'],0)

class Integration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        for o,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{}),(account,'_values',{})]:
            p=patch.object(o,k,v);p.start();self.addCleanup(p.stop)
        storage.initialize();self.a,self.b=browser(),browser()
        for c,email in [(self.a,'first@example.org'),(self.b,'second@example.org')]:enter(c,email);self.addCleanup(c.close)
    def test_private_history_shared_ratings_and_no_writes(self):
        sid=auth.digest(self.a.cookies.get(auth.cookie));uid=auth.lookup(sid)['uid'];today=datetime.now(main._tehran_timezone()).date().isoformat();name='عدس پلو';key=dishes.key(name)
        with online.principal(uid,sid):
            with storage.db() as c:c.execute("INSERT INTO food_selections(service_date,meal_type,item_ref,restaurant_key,restaurant_name,meal_site,food_name,price_value,status,is_official_reserved,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(today,'lunch','test','toranj','سلف','','عدس پلو',10000,'reserved',1,main.now_iso()))
        self.assertEqual(self.a.put('/api/food-plus/reviews/toranj/'+key,json={'score':5}).status_code,200)
        before=self.a.get('/api/food-plus/rules').json();a=self.a.get('/api/food-plus/insights').json();b=self.b.get('/api/food-plus/insights').json()
        self.assertEqual(a['history']['past']['total_rial'],10000);self.assertEqual(b['history']['past']['total_rial'],0)
        self.assertEqual(a['popular'],b['popular']);self.assertEqual(len(a['additions']),1);self.assertEqual(b['additions'],[]);self.assertEqual(before,self.a.get('/api/food-plus/rules').json())
    def test_validation_and_auth(self):
        self.assertEqual(self.a.get('/api/food-plus/insights?days=1').status_code,422)
        c=browser();self.addCleanup(c.close);self.assertEqual(c.get('/api/food-plus/insights').status_code,401)
