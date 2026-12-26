import os,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import os
if os.getenv("DATABASE_URL") or os.getenv("PUBLIC_ORIGIN"):
    raise RuntimeError("Run local tests without server environment variables")
import main, storage, account, auth

BASE="http://127.0.0.1:8766"
PWD="fake-long-example-918"
def browser():
    return TestClient(main.app,base_url=BASE,headers={"Origin":BASE})

def enter(c,email,mode="register"):
    res=c.post("/auth/"+mode,json=dict(email=email,password=PWD))
    assert res.status_code==200,res.text
    html=c.get("/").text
    c.headers["x-ud-page"]=re.search('name="ud-page" content="(.*?)"',html)[1]

class Web(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj,key,value in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(account,'enabled',True),(auth,'attempts',{})]:
            p=patch.object(obj,key,value)
            p.start()
            self.addCleanup(p.stop)
        storage.initialize()
        self.a,self.b=browser(),browser()
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        enter(self.a,"one@example.org")
        enter(self.b,"two@example.org")

    def test_experience(self):
        self.assertIn('id="welcomeGuide"  aria', self.a.get('/').text)
        self.assertEqual(self.a.post('/api/experience',json={'theme':'light','guide':'closed'}).status_code,200)
        a,b=self.a.get('/').text,self.b.get('/').text
        self.assertIn('data-theme="light"',a)
        self.assertIn('id="welcomeGuide" hidden',a)
        self.assertIn('data-theme="dark"',b)
        self.assertNotIn('id="welcomeGuide" hidden',b)
        self.assertEqual(self.b.get('/api/experience/sync').json(),dict(food='',courses=''))
        self.assertEqual(self.a.post('/api/experience',json={'theme':'bad'}).status_code,422)
        self.assertEqual(self.a.post('/api/experience',json={'guide':'open'}).status_code,200)
        self.assertNotIn('id="welcomeGuide" hidden',self.a.get('/').text)

    def test_isolation(self):
        a,b=self.a,self.b
        for path in ["courses","schedule","events","tasks","materials","notes","course-resources","reminders","inbox"]:
            self.assertEqual(a.get('/api/'+path).json(),[],path)
        for path in ["overview","food/menu","food/registration-preview","food/preferences","profile","health","settings","reminder-settings"]:
            self.assertEqual(a.get('/api/'+path).status_code,200,path)
        a.put('/api/profile',json={'display_name':'یک'})
        self.assertEqual(b.get('/api/profile').json()['display_name'],'')
        for c,title in [(a,"alpha"),(b,"beta")]:
            course=c.post("/api/courses",json={"name":title}).json()
            self.assertEqual(course["id"],1)
            self.assertEqual(c.post("/api/tasks",json={"title":title,"course_id":1}).status_code,200)
        b.delete("/api/tasks/1")
        self.assertEqual(a.get("/api/tasks").json()[0]["title"],"alpha")
        self.assertEqual(b.get("/api/tasks").json(),[])
        m=a.post("/api/materials",files={"file":("a.txt",b"sample")}).json()
        path="/files/"+m["stored_name"]
        self.assertEqual(a.get(path).content,b"sample")
        self.assertEqual(b.get(path).status_code,404)
        self.assertEqual(browser().get(path).status_code,401)

    def test_sessions(self):
        a,b=self.a,self.b
        self.assertEqual(browser().get('/api/tasks').status_code,401)
        self.assertEqual(a.post('/api/courses',json={'name':'x'},headers={'Origin':'https://other.invalid'}).status_code,403)
        self.assertEqual(a.get('/api/tasks',headers={'x-ud-page':b.headers['x-ud-page']}).status_code,403)
        url='/api/profile/university/'
        self.assertEqual(a.post(url+'save',json={'username':'demo','password':'sample'}).status_code,200)
        self.assertEqual(a.post(url+'status').json()['username'],'demo')
        self.assertEqual(b.post(url+'status').json()['username'],'')
        raw=a.cookies.get(auth.cookie)
        self.assertEqual(a.post('/auth/logout').status_code,200)
        self.assertNotIn(auth.digest(raw),account._values)
        a.cookies.set(auth.cookie,raw)
        self.assertEqual(a.get('/api/tasks').status_code,401)
        a.cookies.clear()
        enter(a,'one@example.org','login')
        self.assertEqual(a.post(url+'status').json()['username'],'')
        self.assertEqual(b.get('/api/tasks').status_code,200)

    def test_food(self):
        a,b=self.a,self.b
        from datetime import timedelta,datetime
        day=str(main._food_week_start(datetime.now(main._tehran_timezone()).date().isoformat())+timedelta(days=7))
        def fake(url):
            user=account.read()[0]
            item=dict(service_date=day,meal_type='lunch',restaurant_key='toranj',restaurant_id='1',
                food_name=user,price_value=350000,price_label='350000',reservation_id='testreservation123',is_selectable=True)
            return dict(page_url='https://food.aut.ac.ir/Reserves',items=[item],venues_checked=['toranj'],person_group_id='3',wallet_id='1',
                week_ranges=[dict(restaurant_key='toranj',range_start=day,range_end=day,week_key='next')])
        with patch.object(main.university,'read',fake):
            for c,who in [(a,'one'),(b,'two')]:
                c.post('/api/profile/university/save',json=dict(username=who,password='example'))
                self.assertEqual(c.post('/api/food/sync').status_code,200)
                item=c.get('/api/food/menu').json()['items'][0]
                self.assertEqual(item['food_name'],who)
                self.assertEqual(c.post('/api/food/selection',json=dict(service_date=day,meal_type='lunch',item_ref=item['source_ref'])).status_code,200)
        for c,who in [(a,'one'),(b,'two')]:
            self.assertEqual(c.get('/api/food/menu').json()['selections'][0]['food_name'],who)

    def test_invite_and_revocation(self):
        a,b=self.a,self.b
        with patch.object(auth,'invite','abc-private-1234'):
            with browser() as guest:
                self.assertEqual(guest.post('/auth/register',json={'email':'unknown@example.org','password':PWD}).status_code,403)
                self.assertEqual(guest.post('/auth/login',json={'email':'one@example.org','password':PWD+'no'}).status_code,401)
                enter(guest,'one@example.org','login')
                self.assertEqual(a.post('/api/me/logout-all').status_code,200)
                self.assertEqual(guest.get('/api/tasks').status_code,401)
                self.assertEqual(a.get('/api/tasks').status_code,401)
                self.assertEqual(b.get('/api/tasks').status_code,200)

    def test_private_incidents(self):
        import management,diagnostics,time
        path='/api/admin/incidents'
        self.assertEqual(self.b.get(path).status_code,403)
        with storage.control() as c:
            uid=c.execute('SELECT uid FROM users WHERE login=?',('one@example.org',)).fetchone()['uid']
            management.state_update(c,uid,'admin_flag',1)
        with patch.object(main.university_sync,'menu',side_effect=main.HTTPException(422,'(MENU_LOADING)')):
            result=self.b.post('/api/food/sync')
        self.assertEqual(result.status_code,422)
        ticket=re.search('[A-F0-9]{12}',result.json()['detail'])[0]
        self.assertEqual(self.b.get(path+'?ticket='+ticket).status_code,403)
        rows=self.a.get(path+'?ticket='+ticket.lower()).json()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['reason'],'MENU_LOADING')
        self.assertEqual(rows[0]['kind'],'menu')
        self.assertEqual(self.a.get(path+'?ticket=invalid').status_code,422)
        with self.assertRaises(main.HTTPException):
            with diagnostics.track('book'):
                raise ValueError('private-test-token')
        self.assertNotIn('private-test-token',self.a.get(path).text)
        self.assertNotIn('example.org',self.a.get(path).text)
        with storage.control() as c:
            c.execute('UPDATE university_incidents SET happened=0')
        self.assertEqual(self.a.get(path).json(),[])
        diagnostics.report('book','VERIFY',time.monotonic())
        with storage.control() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) AS n FROM university_incidents').fetchone()['n'],1)
        with patch.object(diagnostics,'control',side_effect=RuntimeError('offline')):
            with self.assertRaises(main.HTTPException) as exc:
                with diagnostics.track('menu'):
                    raise main.HTTPException(422,'original')
            self.assertEqual(exc.exception.detail,'original')

    def test_admin(self):
        import management
        a,b=self.a,self.b
        paths=['/api/admin/summary','/api/admin/members']
        for path in paths:
            self.assertEqual(a.get(path).status_code,403)
        with storage.control() as c:
            uid=c.execute('SELECT uid FROM users WHERE login=?',('one@example.org',)).fetchone()['uid']
            management.state_update(c,uid,'admin_flag',1)
        for client,hidden in [(b,True),(a,False)]:
            buttons=re.findall(r'<button\b[^>]*data-go="admin"[^>]*>',client.get('/').text)
            self.assertEqual(len(buttons),1)
            self.assertEqual(bool(re.search(r'\bhidden\b',buttons[0])),hidden)
        summary=a.get(paths[0]).json()
        self.assertEqual(summary['counts']['daily'],2)
        members=a.get(paths[1]+'?q=two').json()['items']
        self.assertEqual(len(members),1)
        self.assertNotIn('password_hash',members[0])
        target=paths[1]+'/'+members[0]['uid']
        self.assertEqual(b.put(target,json={'enabled':False}).status_code,403)
        self.assertEqual(a.put(paths[1]+'/'+uid,json={'enabled':False}).status_code,409)
        self.assertEqual(a.put(target,json={'enabled':False}).status_code,200)
        self.assertEqual(b.get('/api/tasks').status_code,401)
        self.assertEqual(b.post('/auth/login',json=dict(email='two@example.org',password=PWD)).status_code,403)
        self.assertEqual(a.put(target,json={'enabled':True}).status_code,200)
        enter(b,'two@example.org','login')
        flag='/api/admin/features/menu'
        self.assertEqual(b.put(flag,json={'enabled':False}).status_code,403)
        self.assertEqual(a.put(flag,json={'enabled':False}).status_code,200)
        self.assertEqual(b.post('/api/food/sync').status_code,503)
        self.assertEqual(a.put(flag,json={'enabled':True}).status_code,200)
        self.assertEqual(b.post('/api/food/sync').status_code,409)
        self.assertEqual(a.get(paths[0]).json()['errors'][0]['status'],409)
        self.assertEqual(a.put('/api/admin/features/signup',json={'enabled':False}).status_code,200)
        self.assertEqual(a.post('/auth/register',json=dict(email="c@example.org",password=PWD)).status_code,503)

    def test_reset(self):
        import mailer
        a=self.a
        email='one@example.org'
        with patch.object(mailer,'enabled',True),patch.object(mailer,'send') as send:
            with browser() as guest:
                req=dict(email=email,purpose='reset')
                self.assertEqual(guest.post('/auth/request-code',json=req).status_code,200)
                send.assert_not_called()
                self.assertEqual(a.post('/api/me/send-code').status_code,200)
                token=send.call_args.args[1]
                self.assertEqual(a.post('/api/me/verify',json={'code':token}).status_code,200)
                self.assertEqual(a.post('/api/me/verify',json={'code':token}).status_code,400)
                self.assertEqual(guest.post('/auth/request-code',json=req).status_code,200)
                reset=dict(email=email,password=PWD+'new',code=send.call_args.args[1])
                self.assertNotEqual(token,reset['code'])
                self.assertEqual(guest.post('/auth/reset',json=reset).status_code,200)
                self.assertEqual(guest.post('/auth/reset',json=reset).status_code,400)
                self.assertEqual(a.get('/api/courses').status_code,401)
                self.assertEqual(guest.post('/auth/login',json=dict(email=email,password=PWD)).status_code,401)
                self.assertEqual(guest.post('/auth/login',json=reset).status_code,200)
                req=dict(email='fresh@example.org',purpose='register')
                self.assertEqual(guest.post('/auth/request-code',json=req).status_code,200)
                self.assertEqual(guest.post('/auth/register',json=dict(**req,password=PWD,code='bad')).status_code,400)
                self.assertEqual(guest.post('/auth/register',json=dict(**req,password=PWD,code=send.call_args.args[1])).status_code,200)
                self.assertIn('ایمیل تأیید شده',guest.get('/').text)

    def test_pwa(self):
        with browser() as guest:
            manifest=guest.get('/static/manifest.webmanifest').json()
            for icon in manifest['icons']:
                self.assertEqual(guest.get(icon['src']).status_code,200)
            worker=guest.get('/sw.js')
            self.assertEqual(worker.status_code,200)
            # 3.6 deliberately caches only a public offline shell; behavioral allowlist is tested in mobile.cjs.
            self.assertIn('ud-public-offline-v36',worker.text)
            self.assertIn("r.method!=='GET'",worker.text)
            self.assertIn("credentials:'omit'",worker.text)
            self.assertIn('no-store',self.a.get('/').headers['cache-control'])

    def test_private_comments(self):
        import dishes
        a,b=self.a,self.b
        url='/api/food/catalog'
        foods=a.get(url).json()['foods']
        self.assertEqual(len(foods),112)
        self.assertEqual(len({x['key'] for x in foods}),112)
        self.assertEqual(a.get('/api/food/menu').json()['items'],[])
        k=dishes.key('لوبياپلو+ ماست')
        self.assertEqual(k,dishes.key('لوبیا پلو +ماست'))
        self.assertTrue(any(f['key']==k for f in foods))
        path=url+'/'+k+'/comments'
        first=a.post(path,json={'body':'خصوصی من'}).json()['id']
        a.post(path,json={'body':'نظر دوم'})
        self.assertEqual(a.post(path,json={'body':'   '}).status_code,422)
        self.assertEqual(a.post(path,json={'body':'x'*1001}).status_code,422)
        self.assertEqual(a.post(url+'/invalid/comments',json={'body':'text'}).status_code,404)
        item='/api/food/comments/'+first
        self.assertEqual(b.put(item,json={'body':'sample'}).status_code,404)
        self.assertEqual(b.delete(item).status_code,404)
        self.assertFalse(any(f['comments'] for f in b.get(url).json()['foods']))
        self.assertEqual(a.put(item,json={'body':'ویرایش'}).status_code,200)
        def read():
            return [c['body'] for f in a.get(url).json()['foods'] for c in f['comments']]
        self.assertCountEqual(read(),['نظر دوم','ویرایش'])
        self.assertEqual(a.delete(item).status_code,200)
        self.assertEqual(read(),['نظر دوم'])

    def test_new_menu_persists(self):
        from datetime import datetime,timedelta
        a=self.a
        day=str(main._food_week_start(datetime.now(main._tehran_timezone()).date().isoformat())+timedelta(days=7))
        def fake(url):
            item=dict(service_date=day,meal_type='lunch',restaurant_key='toranj',restaurant_id='1',
                food_name='غذای نمونه',price_value=350000,price_label='350000',reservation_id='testreservation123',is_selectable=False)
            return dict(page_url='https://food.aut.ac.ir/Reserves',items=[item],venues_checked=['toranj'],person_group_id='3',wallet_id='1',
                week_ranges=[dict(restaurant_key='toranj',range_start=day,range_end=day,week_key='next')])
        auto='/api/food/sync?auto=true'
        with patch.object(main.university,'read',side_effect=fake) as read:
            self.assertTrue(a.post(auto).json()['skipped'])
            a.put('/api/food/options',json={'sync':True})
            self.assertTrue(a.post(auto).json()['skipped'])
            a.post('/api/profile/university/save',json=dict(username='sample',password='fake'))
            self.assertEqual(a.post(auto).status_code,200)
            item=a.get('/api/food/menu').json()['items'][0]
            key=item['dish_key']
            self.assertEqual(a.post('/api/food/catalog/'+key+'/comments',json={'body':'ذخیره'}).status_code,200)
            self.assertTrue(a.post(auto).json()['skipped'])
            read.assert_called_once()
            self.assertEqual(a.post('/api/food/sync').status_code,200)
            self.assertEqual(next(f for f in a.get('/api/food/catalog').json()['foods'] if f['key']==key)['comments'][0]['body'],'ذخیره')
            self.assertFalse(any(f['key']==key for f in self.b.get('/api/food/catalog').json()['foods']))

    def test_alerts(self):
        from datetime import datetime,timedelta
        now=datetime.now(main._tehran_timezone())
        a=self.a
        a.put('/api/food/options',json=dict(remind=True,weekday=(now.weekday()+2)%7,hour=0))
        a.post('/api/tasks',json=dict(title='test',due_at=(now+timedelta(minutes=55)).isoformat()))
        self.assertEqual(a.post('/api/reminders/check').json()['created'],2)
        self.assertEqual(a.post('/api/reminders/check').json()['created'],0)
        self.assertEqual(self.b.post('/api/reminders/check').json()['created'],0)
        self.assertEqual(len(a.post('/api/reminders/dispatch').json()['items']),2)
        self.assertEqual(a.post('/api/reminders/dispatch').json()['items'],[])
        item=next(i for i in a.get('/api/reminders').json() if i['task_status']=='food')
        self.assertEqual(a.post('/api/reminders/'+str(item['id'])+'/read').status_code,200)
