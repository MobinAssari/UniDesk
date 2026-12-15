import io,time,secrets,unittest,os,tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import main,storage,auth,account,management,classroom as chat
from test_web import browser,enter

class Classroom(unittest.TestCase):
 def setUp(self):
    tmp=tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    for obj,k,v in [(storage,'DATA',Path(tmp.name)),(auth,'invite',''),(auth,'attempts',{})]:
        p=patch.object(obj,k,v);p.start();self.addCleanup(p.stop)
    storage.initialize()
    self.a,self.b=browser(),browser()
    for c,email in [(self.a,'one@example.org'),(self.b,'two@example.org')]:
        enter(c,email);self.addCleanup(c.close)
    with storage.control() as db:
        self.u,self.v=[x['uid'] for x in db.execute('SELECT uid FROM users ORDER BY login')]
        management.state_update(db,self.u,'admin_flag',1)
        chat.create(db,'r','مدیریت')
        chat.add(db,'r',self.u,'manual','mod')
        chat.roster(db,'r',['two@example.org'])
    self.url='/api/chat/r/'
 def act(self,c,op,status=200,**kw):
    r=c.post(self.url+'act',json=dict(op=op,**kw))
    self.assertEqual(r.status_code,status,r.text)
    return r.json()
 def profile(self,c):
    self.act(c,'profile',text='my-name',values=['alias'],target='🎯',num=1)
 def feed(self,c):
    return c.get(self.url+'feed').json()
 def enroll(self):
    self.assertEqual(self.b.get('/api/chat/rooms').json()['rooms'],[])
    self.assertEqual(self.b.get(self.url+'feed').status_code,403)
    with storage.control() as db:management.state_update(db,self.v,'verified',1)
    self.assertIn('r',[x['id'] for x in self.b.get('/api/chat/rooms').json()['rooms']])
    for c in [self.a,self.b]:self.profile(c)
 def test_anon(self):
    self.enroll()
    for _ in range(2):
        self.act(self.b,'send',nonce='abcdefghijkl',anon=True,text='hello')
    data=self.feed(self.a)
    self.assertEqual(len(data['messages']),1)
    self.assertNotIn(self.v,str(data))
    msg=data['messages'][0]
    self.assertNotIn('my-name',str(msg));self.assertEqual(msg['name'],'alias')
    self.act(self.a,'edit',403,num=1,text='bad')
    self.act(self.a,'react',num=1,text='❤️')
    self.act(self.a,'send',nonce='abcdefghijklm',reply=1,text='reply')
    self.assertEqual(self.b.get('/api/chat/rooms').json()['rooms'][0]['reply'],2)
    self.act(self.b,'edit',num=1,text='new')
    self.act(self.a,'pin',num=1)
    self.assertEqual(self.feed(self.b)['pin']['text'],'new')
    self.act(self.a,'block',num=1)
    self.assertNotIn('alias',str(self.feed(self.a)['messages']))
    self.act(self.a,'report',num=1,text='spam')
    self.assertEqual(self.b.get('/api/chat/moderation').status_code,403)
    self.assertEqual(len(self.a.get('/api/chat/moderation').json()['reports']),1)
    self.act(self.a,'pause',num=1)
    self.act(self.b,'send',403,text='fail',nonce='aaaaabbbbbcccc')
    self.act(self.a,'ban',403,num=1)
    mid=next(x['mid'] for x in self.feed(self.a)['members'] if x['role']=='member')
    self.act(self.a,'ban',target=mid)
    self.b.get('/api/chat/rooms')
    self.assertEqual(self.b.get(self.url+'feed').status_code,403)
 def test_invite(self):
    inv=self.feed(self.a)['invite']
    self.assertEqual(self.b.post('/api/chat/join',json=dict(op='join',target=inv,text='Test')).status_code,200)
    self.assertEqual(self.b.get(self.url+'feed').status_code,403)
    member=next(x for x in self.feed(self.a)['members'] if x['role']=='pending')
    self.act(self.a,'approve',target=member['mid'])
    self.profile(self.b)
    self.act(self.b,'toggle',403)
    self.act(self.a,'toggle')
    self.act(self.b,'send',403,text='hi',nonce='test-sending-message',anon=True)
    self.act(self.b,'question',text='test',values=['x','y'])
    self.act(self.b,'poll',text='x',target=self.feed(self.b)['stats']['question']['id'])
    self.act(self.a,'tired',403,text='yes')
    self.profile(self.a)
    self.act(self.a,'tired',text='yes')
    self.assertEqual(self.feed(self.b)['stats']['tired']['counts']['yes'],1)
 def test_photos(self):
    self.enroll()
    buf=io.BytesIO()
    Image.new('RGB',(16,16)).save(buf,'PNG')
    self.assertEqual(self.a.post(self.url+'photo',files={'file':b'bad'}).status_code,422)
    pic=self.a.post(self.url+'photo',files={'file':buf.getvalue()}).json()['id']
    self.act(self.a,'send',nonce='photo-message-test',image=pic,board=True)
    self.assertEqual(self.b.get(self.url+'boards').json()[0]['id'],pic)
    self.assertEqual(self.b.get(self.url+'image/'+pic).headers['content-type'],'image/jpeg')
    with storage.control() as db:chat.roster(db,'r',['other@example.org'])
    self.assertEqual(self.b.get(self.url+'image/'+pic).status_code,403)
 def test_privacy(self):
    with patch.object(auth,'remote',True):
        self.assertEqual(self.b.post('/api/profile/university/save',json=dict(username='student',password='secret')).status_code,403)
    val=account.binding('abc123')
    self.assertNotIn('abc123',val)
    self.assertTrue(account.matches(val,'abc123'))
    self.assertFalse(account.matches(val,'else'))
 def test_room_setup(self):
    data=dict(term='t1',course='c1',group='g1',title='test',moderator='one@example.org',emails=['two@example.org'],slots=[[2,600,700]])
    self.assertEqual(self.b.post('/api/chat/provision',json=data).status_code,403)
    r=self.a.post('/api/chat/provision',json=data)
    self.assertEqual(r.status_code,200,r.text)
    rid=r.json()['rid']
    self.assertEqual(self.b.get('/api/chat/rooms').json()['rooms'],[])
    self.enroll()
    self.assertEqual(self.b.get('/api/chat/'+rid+'/feed').status_code,200)
    data['emails']=['another@example.org']
    self.a.post('/api/chat/provision',json=data)
    self.assertEqual(self.b.get('/api/chat/'+rid+'/feed').status_code,403)
 def test_legacy_and_hosted(self):
    with patch.object(account,'enabled',False):
        self.assertIn('form hidden class="profile-form" id="autForm"',self.a.get('/').text)
 def test_local_sync(self):
    ctx=storage.identity.set(self.u)
    try:
        chat.local_sync([dict(name='sample',external_id='12345')])
        chat.local_sync([dict(name='second',external_id='12346')],complete=False)
        self.assertEqual(self.a.get('/api/chat/'+chat.room_id('local:12346')+'/feed').status_code,200)
    finally:storage.identity.reset(ctx)
    rid=chat.room_id('local:12345')
    self.assertEqual(self.a.get('/api/chat/'+rid+'/feed').status_code,200)
    self.assertEqual(self.b.get('/api/chat/'+rid+'/feed').status_code,403)
