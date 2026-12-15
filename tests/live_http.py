import os,tempfile,subprocess,httpx,sys,time,re, socket
if os.getenv("DATABASE_URL") or os.getenv("PUBLIC_ORIGIN"): raise SystemExit("Local environment only")
with tempfile.TemporaryDirectory() as tmp:
 with socket.socket() as sock:
  sock.bind(('127.0.0.1',0))
  port=sock.getsockname()[1]
 u=f'http://127.0.0.1:{port}'
 p=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--port',str(port),'--no-access-log'],env=dict(os.environ,UNIDESK_DATA=tmp))
 try:
  with httpx.Client(base_url=u,trust_env=False,headers={'Origin':u}) as c:
   for _ in range(50):
    try:
     if c.get('/healthz').status_code==200:break
    except httpx.HTTPError:pass
    time.sleep(.1)
   assert 'میز کار دانشجویی' in c.get('/').text
   assert c.post('/auth/register',json={'email':'sample@example.com','password':'sample-passphrase-2'}).status_code==200
   h=c.get('/').text
   assert 'sample@example.com' in h
   assert 'data-mode="direct"' in h
   c.headers['x-ud-page']=re.search('name="ud-page" content="(.*?)"',h)[1]
   for asset in re.findall('(?:src|href)="(/static/[^"]+)"',h):
    assert c.get(asset).status_code==200,asset
   assert c.post('/api/notes',json={'title':'test','content':'private'}).status_code==200
   assert c.get('/api/notes').json()[0]['content']=='private'
   assert c.post('/auth/logout').status_code==200
   assert c.get('/api/notes').status_code==401
   print('Live Uvicorn local HTTP passed')
 finally:
  p.terminate()
  p.wait()
