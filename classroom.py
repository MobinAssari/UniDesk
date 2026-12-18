"""Shared class rooms. Only server-trusted enrollments or approved invites grant access."""
import base64, hashlib, io, json, re, secrets, time
from datetime import datetime
from zoneinfo import ZoneInfo
from contextlib import contextmanager
from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Response
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
import storage, management
from storage import control, identity

router=APIRouter(prefix='/api/chat')
TZ=ZoneInfo('Asia/Tehran')
REACTIONS=['😂','❤️','💀','👍','📝','🔥']
MOODS=['😴','💀','🤯','😎','🔥']
def now(): return int(time.time())
def token(): return secrets.token_hex(16)
def dump(v): return json.dumps(v,ensure_ascii=False)
def one(c,q,*args):
    r=c.execute(q,args).fetchone()
    return dict(r) if r else None

def require(test,msg='دسترسی به این کلاس مجاز نیست.',code=403):
    if not test: raise HTTPException(code,msg)

def room_id(key):
    return hashlib.sha256(key.encode()).hexdigest()[:32]

def create(c,rid,title,slots=None):
    state={'seq':0,'pin':0,'anon':True,'slots':slots or [],'activity':{}}
    c.execute('INSERT OR IGNORE INTO rooms VALUES(?,?,?,?)',(rid,title,secrets.token_urlsafe(24),dump(state)))

def add(c,rid,uid,source,role='member'):
    c.execute('INSERT OR IGNORE INTO chat_members(rid,uid,mid,role,source,prefs) VALUES(?,?,?,?,?,?)',
              (rid,uid,token(),role,source,'{}'))
    if source!='invite':
        c.execute("UPDATE chat_members SET role='member',source=? WHERE rid=? AND uid=? AND role='pending'",(source,rid,uid))

def local_sync(courses, complete=True):
    if storage.URL or not courses:return
    schedule={}
    with storage.db() as db:
        for x in db.execute('SELECT c.code,s.day_of_week,s.start_time,s.end_time FROM schedule_sessions s JOIN courses c ON s.course_id=c.id').fetchall():
            def minutes(t):
                h,m=t.split(':')[:2]
                return int(h)*60+int(m)
            try:
                schedule.setdefault(x['code'],[]).append([x['day_of_week'],minutes(x['start_time']),minutes(x['end_time'])])
            except (ValueError,TypeError):
                continue
    with control() as c:
        valid=set()
        for item in courses:
            num=str(item.get('external_id',''))
            if not num.isdigit() or num=='1' or not item.get('name'):continue
            rid=room_id('local:'+num)
            create(c,rid,item['name'][:120])
            if schedule.get('AUT-'+num):
                data=json.loads(one(c,'SELECT state FROM rooms WHERE rid=?',rid)['state'])
                data['slots']=schedule['AUT-'+num]
                c.execute('UPDATE rooms SET state=? WHERE rid=?',(dump(data),rid))
            add(c,rid,identity.get(),'local')
            valid.add(rid)
        for row in c.execute("SELECT rid FROM chat_members WHERE uid=? AND source='local' AND role='member'",(identity.get(),)).fetchall():
            if complete and row['rid'] not in valid:
                c.execute("UPDATE chat_members SET role='expired' WHERE rid=? AND uid=?",(row['rid'],identity.get()))
        for rid in valid:
            c.execute("UPDATE chat_members SET role='member' WHERE rid=? AND uid=? AND role='expired' AND source='local'",(rid,identity.get()))

def roster(c,rid,emails):
    c.execute('DELETE FROM chat_roster WHERE rid=?',(rid,))
    for email in set(emails):
        c.execute('INSERT INTO chat_roster VALUES(?,?)',(rid,room_id('roster:'+rid+':'+email.strip().lower())))
    c.execute("UPDATE chat_members SET role='expired' WHERE rid=? AND source='roster' AND role='member'",(rid,))

def enroll(c,req):
    if not req.state.member['verified']:return
    uid=identity.get()
    for r in c.execute("SELECT DISTINCT rid FROM chat_roster WHERE rid NOT IN (SELECT rid FROM chat_members WHERE uid=? AND role IN ('mod','member','banned'))",(uid,)).fetchall():
        rid=r['rid']
        key=room_id('roster:'+rid+':'+req.state.email.strip().lower())
        if one(c,'SELECT rid FROM chat_roster WHERE rid=? AND email_key=?',rid,key) and not one(c,"SELECT mid FROM chat_members WHERE rid=? AND uid=? AND role IN ('mod','member','banned')",rid,uid):
            add(c,rid,uid,'roster')
            c.execute("UPDATE chat_members SET role='member' WHERE rid=? AND uid=? AND source='roster' AND role='expired'",(rid,uid))

def period(s):
    d=datetime.now(TZ)
    mins=d.hour*60+d.minute
    key=d.date().isoformat()
    for day,start,end in s['slots']:
        if (d.weekday()+2)%7==day and start<=mins<end:
            return key+'-'+str(start),True
    return key,False

@contextmanager
def room(rid,write=False,allow_admin=False):
    with control() as c:
        if write and not storage.URL:c.execute('BEGIN IMMEDIATE')
        r=one(c,'SELECT * FROM rooms WHERE rid=?'+(' FOR UPDATE' if write and storage.URL else ''),rid)
        uid=identity.get()
        m=one(c,'SELECT * FROM chat_members WHERE rid=? AND uid=?',rid,uid)
        admin=bool(management.profile(c,uid)['admin_flag'])
        require(r and ((m and m['role'] in ('member','mod')) or (admin and allow_admin)))
        m=m or {'role':'admin','prefs':'{}','uid':uid,'suspended':0}
        m['manager']=admin or m['role']=='mod'
        m['admin']=admin
        s=json.loads(r['state'])
        yield c,r,m,s
        if write:
            c.execute('UPDATE rooms SET state=? WHERE rid=?',(dump(s),rid))

class Action(BaseModel):
    op:str=Field(max_length=32)
    text:str=Field(default='',max_length=1500)
    target:str=Field(default='',max_length=100)
    num:int=Field(default=0,ge=0,le=2147483647)
    values:list[str]=Field(default_factory=list,max_length=6)
    anon:bool=False
    image:str=Field(default='',max_length=40)
    board:bool=False
    nonce:str=Field(default='',max_length=64)
    reply:int=Field(default=0,ge=0,le=2147483647)
    major:str=Field(default='',max_length=60)
    cohort:str=Field(default='',max_length=12)

@router.get('/rooms')
def rooms(request:Request):
    uid=identity.get()
    with control() as c:
        if request.state.member['verified']:
            enroll(c,request)
        data=[]
        for row in c.execute("""SELECT r.*,m.role,m.reading,m.prefs FROM rooms r JOIN chat_members m ON m.rid=r.rid
            WHERE m.uid=? AND m.role IN ('member','mod','pending') ORDER BY r.title""",(uid,)).fetchall():
            rid=row['rid']
            if row['role']=='pending':
                data.append(dict(id=rid,title=row['title'],pending=True))
                continue
            p=json.loads(row['prefs'])
            s=json.loads(row['state'])
            key,live=period(s)
            excluded=list(p.get('blocked',[]))
            hidden=' AND msg.uid NOT IN ('+','.join(['?']*len(excluded))+')' if excluded else ''
            info=one(c,"SELECT COUNT(*) AS n, SUM(CASE WHEN seen>? THEN 1 ELSE 0 END) AS active FROM chat_members WHERE rid=? AND role IN ('mod','member')",now()-25,rid)
            unread=one(c,"""SELECT COUNT(*) AS n,MAX(CASE WHEN orig.uid=? THEN msg.seq ELSE 0 END) AS reply FROM messages msg
                LEFT JOIN messages orig ON orig.rid=msg.rid AND orig.seq=msg.reply
                WHERE msg.rid=? AND msg.seq>? AND msg.uid<>? AND msg.deleted=0"""+hidden,uid,rid,row['reading'],uid,*excluded)
            data.append(dict(id=rid,title=row['title'],live=live,period=key,online=info['active'] or 0,count=info['n'],
                             unread=unread['n'],reply=unread['reply'],mute=p.get('mute',False)))
        return {'rooms':data,'admin':bool(request.state.member['admin_flag'])}

@router.post('/join')
def join(a:Action):
    with control() as c:
        require(2<=len(a.text.strip())<=35,'نام را وارد کن.',422)
        r=one(c,'SELECT rid FROM rooms WHERE invite=?',a.target)
        require(r,'لینک معتبر نیست.',404)
        add(c,r['rid'],identity.get(),'invite','pending')
        c.execute("UPDATE chat_members SET prefs=? WHERE rid=? AND uid=? AND role='pending'",(dump({'name':a.text.strip()[:35] or 'دانشجو'}),r['rid'],identity.get()))
        return {'ok':True}

def activity(s):
    key,live=period(s)
    if s.get('period')!=key:
        s.update(period=key,activity={})
    return s['activity'],live

def summary(s,uid):
    data,live=activity(s)
    out={}
    for k in ('mood','tired','teacher','attendance','understand','lost','float','poll'):
        votes=data.get(k,{})
        counts={}
        for value in votes.values():counts[value]=counts.get(value,0)+1
        out[k]=dict(counts=counts,mine=votes.get(uid))
    out.update(question=data.get('question'),last=data.get('last'),live=live)
    return out

def message(c,rid,n):
    row=one(c,'SELECT * FROM messages WHERE rid=? AND seq=? AND deleted=0',rid,n)
    require(row,'پیام پیدا نشد.',404)
    return row

def photo(c,rid,img):
    if img:require(one(c,'SELECT id FROM chat_images WHERE rid=? AND id=?',rid,img),'تصویر معتبر نیست.',422)

def label(p,s,anon):
    require(p.get('name') and p.get('rules'),'پروفایل کلاس و قوانین را تکمیل کن.',422)
    if anon:
        require(s['anon'],'ارسال ناشناس غیرفعال است.')
        names=p['aliases']
        return names[datetime.now(TZ).date().toordinal()%len(names)],p['icon']
    return p['name'],p.get('avatar','')

@router.get('/{rid}/feed')
def feed(rid:str,before:int=0,after:int=-1):
    with room(rid) as (c,r,m,s):
        uid=m['uid']
        p=json.loads(m['prefs'])
        if m['seen']<now()-10:
            c.execute('UPDATE chat_members SET seen=? WHERE uid=? AND rid=?',(now(),uid,rid))
        blocked=set(p.get('blocked',[]))
        def visible(x):return x and not x['deleted'] and x['uid'] not in blocked
        def short(x):
            if visible(x):return dict(seq=x['seq'],text=x['body'][:100],name=x['label'],pic=x['pic'])
        if after>=0:
            rows=c.execute('SELECT * FROM messages WHERE rid=? AND seq>? ORDER BY seq LIMIT 80',(rid,after)).fetchall()
        else:
            rows=c.execute('SELECT * FROM messages WHERE rid=? AND seq<? ORDER BY seq DESC LIMIT 80',(rid,before or s['seq']+1)).fetchall()[::-1]
        reacts={}
        if rows:
            for a in c.execute('SELECT * FROM chat_reacts WHERE rid=? AND seq BETWEEN ? AND ?',(rid,rows[0]['seq'],rows[-1]['seq'])).fetchall():
                counts=reacts.setdefault(a['seq'],{})
                counts[a['emoji']]=counts.get(a['emoji'],0)+1
                if a['uid']==uid:counts['mine']=a['emoji']
        msgs=[]
        for x in rows:
            if not visible(x):continue
            orig=one(c,'SELECT * FROM messages WHERE rid=? AND seq=?',rid,x['reply']) if x['reply'] else None
            msgs.append(dict(seq=x['seq'],name=x['label'],icon=x['icon'],anon=bool(x['anon']),mine=x['uid']==uid,
                        text=x['body'],pic=x['pic'],board=x['board'],time=x['stamp'],edited=x['edited'],
                        reply=short(orig),toMe=bool(visible(orig) and orig['uid']==uid),react=reacts.get(x['seq'],{})))
        members=[]
        for x in c.execute("SELECT mid,role,prefs,seen,suspended FROM chat_members WHERE rid=? AND role IN ('member','mod','pending')",(rid,)).fetchall():
            if x['role']=='pending' and not m['manager']:continue
            q=json.loads(x['prefs'])
            member=dict(name=q.get('name','عضو کلاس'),major=q.get('major',''),cohort=q.get('cohort',''),role=x['role'],avatar=q.get('avatar',''))
            if m['manager']:member.update(mid=x['mid'],suspended=x['suspended'])
            members.append(member)
        pin=short(one(c,'SELECT * FROM messages WHERE rid=? AND seq=?',rid,s['pin'])) if s['pin'] else None
        return dict(alias=label(p,{'anon':True},True)[0] if p.get('rules') else '',messages=msgs,members=members,manager=m['manager'],invite=r['invite'] if m['manager'] else '',
                    reading=m['reading'],anon=s['anon'],prefs={k:v for k,v in p.items() if k not in ('blocked','rate','uploads')},
                    stats=summary(s,uid),pin=pin,seq=s['seq'],first=rows[0]['seq'] if rows else 0,
                    last=rows[-1]['seq'] if rows else 0,suspended=m['suspended'])

@router.get('/{rid}/image/{img}')
def image(rid:str,img:str):
    with room(rid) as (c,r,m,s):
        referenced=one(c,"SELECT seq FROM messages WHERE rid=? AND deleted=0 AND (pic=? OR icon=?)",rid,img,img)
        if not referenced:
            require(any(img in (json.loads(row['prefs']).get('avatar'),json.loads(row['prefs']).get('icon') if row['uid']==m['uid'] else None)
                        for row in c.execute('SELECT uid,prefs FROM chat_members WHERE rid=?',(rid,)).fetchall()),'تصویر موجود نیست.',404)
        x=one(c,'SELECT jpeg FROM chat_images WHERE rid=? AND id=?',rid,img)
        require(x,'تصویر پیدا نشد.',404)
        return Response(base64.b64decode(x['jpeg']),media_type='image/jpeg')

@router.post('/{rid}/photo')
def upload(rid:str,file:UploadFile=File(...)):
    with room(rid,True) as (c,r,m,s):
        p=json.loads(m['prefs'])
        require(m['suspended']<=now())
        data=file.file.read(5_000_001)
        require(len(data)<=5_000_000,'حداکثر حجم ۵ مگابایت است.',413)
        try:
            im=Image.open(io.BytesIO(data),formats=['JPEG','PNG','WEBP'])
            if im.width*im.height>16000000:raise ValueError()
            im.thumbnail((1440,1440))
            im=ImageOps.exif_transpose(im).convert('RGB')
            buf=io.BytesIO()
            im.save(buf,'JPEG',quality=82)
        except Exception:
            raise HTTPException(422,'عکس معتبر با حداکثر ۱۶ مگاپیکسل انتخاب کن.') from None
        recent=[t for t in p.get('uploads',[]) if t>now()-3600]
        require(len(recent)<20,'سقف ساعتی عکس پر شده است.',429)
        p['uploads']=recent+[now()]
        c.execute('UPDATE chat_members SET prefs=? WHERE uid=? AND rid=?',(dump(p),m['uid'],rid))
        img=token()
        c.execute('INSERT INTO chat_images VALUES(?,?,?)',(rid,img,base64.b64encode(buf.getvalue()).decode()))
        return {'id':img}

VOTES={'mood':MOODS,'tired':['yes'],'lost':['yes'],'float':REACTIONS,
       'teacher':['نیومده','شروع شده','تموم شده'],'attendance':['نامشخص','انجام شده','انجام نشده'],
       'understand':['۰٪','۲۵٪','۵۰٪','۷۵٪','۱۰۰٪']}

def act(rid:str,a:Action):
    op=a.op
    mod=op in ('hide','ban','pause','approve','pin','toggle','close','reject','rotate','unpause','delegate')
    with room(rid,True,mod) as (c,r,m,s):
        uid=m['uid']
        p=json.loads(m['prefs'])
        text=a.text.strip()
        def save():
            c.execute('UPDATE chat_members SET prefs=? WHERE uid=? AND rid=?',(dump(p),uid,rid))
        if op=='read':
            n=min(a.num,s['seq'])
            c.execute('UPDATE chat_members SET reading=? WHERE rid=? AND uid=? AND reading<?',(n,rid,uid,n))
            return {'ok':True}
        if op=='profile':
            require(m['suspended']<=now())
            names=[v.strip() for v in a.values if v.strip()]
            require(a.num==1 and 2<=len(text)<=35 and names and all(2<=len(v)<=28 and v!=text for v in names)
                    and (1<=len(a.target)<=8 or re.fullmatch('[a-f0-9]{32}',a.target)),'نام، نام مستعار متفاوت، نماد و پذیرش قوانین لازم است.',422)
            photo(c,rid,a.image)
            if len(a.target)>8:photo(c,rid,a.target)
            p.update(name=text,major=a.major.strip(),cohort=a.cohort.strip(),aliases=names,icon=a.target,avatar=a.image,defaultAnon=a.anon,rules=True)
            save()
            return {'ok':True}
        if op=='mute':
            p['mute']=not p.get('mute',False)
            save()
            return {'ok':True}
        if mod:
            require(m['manager'])
            target=a.target or str(a.num)
            if op in ('ban','pause') and a.num:
                require(m['admin'] and one(c,'SELECT seq FROM chat_reports WHERE rid=? AND seq=? AND closed=0',rid,a.num))
                x=message(c,rid,a.num)
                target=one(c,'SELECT mid FROM chat_members WHERE rid=? AND uid=?',rid,x['uid'])['mid']
            if op in ('ban','pause','approve','reject','unpause','delegate'):
                other=one(c,'SELECT * FROM chat_members WHERE rid=? AND mid=?',rid,target)
                require(other and other['uid']!=uid and (other['role']!='mod' or m['admin']))
                require(not management.profile(c,other['uid'])['admin_flag'])
                if op in ('pause','unpause'):
                    c.execute('UPDATE chat_members SET suspended=? WHERE mid=?',(now()+3600 if op=='pause' else 0,target))
                else:
                    if op in ('approve','reject'):require(other['role']=='pending')
                    if op=='delegate':require(m['admin'] and other['role']=='member')
                    role={'ban':'banned','reject':'banned','approve':'member','delegate':'mod'}[op]
                    c.execute('UPDATE chat_members SET role=? WHERE mid=?',(role,target))
            elif op=='toggle':s['anon']=not s['anon']
            elif op=='rotate':c.execute('UPDATE rooms SET invite=? WHERE rid=?',(secrets.token_urlsafe(24),rid))
            elif op=='pin':
                if a.num:message(c,rid,a.num)
                s['pin']=a.num
            elif op=='hide':
                c.execute("UPDATE messages SET deleted=1,body='',pic='' WHERE rid=? AND seq=?",(rid,a.num))
            if op in ('close','hide','pause','ban') and a.num:
                c.execute('UPDATE chat_reports SET closed=1 WHERE rid=? AND seq=?',(rid,a.num))
            c.execute('INSERT INTO chat_log VALUES(?,?,?,?,?)',(rid,uid,op,target,now()))
            return {'ok':True}
        require(p.get('rules'),'اول قوانین را بپذیر.')
        if op in ('report','block'):
            x=message(c,rid,a.num)
            require(x['uid']!=uid)
            if op=='block':
                p['blocked']=list(set(p.get('blocked',[]))|{x['uid']})
                save()
            else:
                require(text,'دلیل گزارش را بنویس.',422)
                c.execute('INSERT OR IGNORE INTO chat_reports(rid,seq,reporter,reason,stamp) VALUES(?,?,?,?,?)',(rid,a.num,uid,text[:300],now()))
            return {'ok':True}
        if op=='unblock':
            p['blocked']=[]
            save()
            return {'ok':True}
        if op=='send':
            prior=one(c,'SELECT seq FROM messages WHERE rid=? AND uid=? AND nonce=?',rid,uid,a.nonce)
            if prior:return prior
        require(m['suspended']<=now(),'امکان ارسال موقتاً بسته شده است.')
        recent=[t for t in p.get('rate',[]) if t>now()-10]
        require(len(recent)<12,'چند لحظه صبر کن.',429)
        p['rate']=recent+[now()]
        save()
        if op=='send':
            require(len(a.nonce)>=12 and (text or a.image),'پیام خالی است.',422)
            name,icon=label(p,s,a.anon)
            if a.reply:message(c,rid,a.reply)
            photo(c,rid,a.image)
            require(one(c,'SELECT COUNT(*) AS n FROM messages WHERE rid=? AND uid=? AND stamp>?',rid,uid,now()-10)['n']<6,'کمی صبر کن.',429)
            s['seq']+=1
            c.execute('''INSERT INTO messages(rid,seq,uid,nonce,stamp,body,label,icon,anon,reply,pic,board)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',(rid,s['seq'],uid,a.nonce,now(),text,name,icon,a.anon,a.reply,a.image,a.board and bool(a.image)))
            return {'seq':s['seq']}
        if op in ('edit','delete','react'):
            x=message(c,rid,a.num)
            if op=='react':
                require(text in REACTIONS,'واکنش نامعتبر است.',422)
                old=one(c,'SELECT emoji FROM chat_reacts WHERE rid=? AND seq=? AND uid=?',rid,a.num,uid)
                c.execute('DELETE FROM chat_reacts WHERE rid=? AND seq=? AND uid=?',(rid,a.num,uid))
                if not old or old['emoji']!=text:
                    c.execute('INSERT INTO chat_reacts VALUES(?,?,?,?)',(rid,a.num,uid,text))
            else:
                require(x['uid']==uid)
                require(op=='delete' or text or x['pic'],'متن خالی است.',422)
                c.execute('UPDATE messages SET body=?,pic=?,edited=1,deleted=? WHERE rid=? AND seq=?',
                    (text if op=='edit' else '',x['pic'] if op=='edit' else '',op=='delete',rid,a.num))
        elif op=='poll' or op in VOTES or op=='question':
            d,_=activity(s)
            if op=='question':
                require(text and len(text)<=180 and 2<=len(set(a.values))<=5 and all(v.strip() and len(v)<=55 for v in a.values),'سؤال و ۲ تا ۵ گزینه لازم است.',422)
                require(not d.get('question') or m['manager'] or d['question']['until']<=now(),'نظرسنجی فعلی هنوز باز است.',409)
                d.update(question=dict(title=text,options=list(dict.fromkeys(a.values)),until=now()+600,id=token()),poll={})
            else:
                if op=='poll':
                    q=d.get('question')
                    require(q and a.target==q['id'] and q['until']>now() and text in q['options'],'نظرسنجی تمام شده.',409)
                else:require(text in VOTES[op],'انتخاب نامعتبر است.',422)
                votes=d.setdefault(op,{})
                if op!='float' and votes.get(uid)==text:del votes[uid]
                else:votes[uid]=text
                if op=='float':d['last']=[token(),text,now()]
        else:raise HTTPException(422,'عملیات نامعتبر است.')
        return {'ok':True}

@router.post('/{rid}/act')
def act_endpoint(rid: str, a: Action):
    result = act(rid, a)
    # Private reads/preferences must not leak activity or trigger refresh loops.
    if a.op not in ('read', 'mute', 'block', 'unblock', 'report', 'close'):
        from realtime import publish
        publish('class', rid)
    return result

@router.get('/moderation')
def moderation():
    management.ensure_admin()
    with control() as c:
        sql="""SELECT t.rid,r.title,t.seq,t.reason,m.body,m.deleted,m.pic FROM chat_reports t
            JOIN rooms r ON r.rid=t.rid JOIN messages m ON m.rid=t.rid AND m.seq=t.seq
            WHERE t.closed=0 ORDER BY t.stamp DESC LIMIT 100"""
        return {'reports':[dict(x) for x in c.execute(sql).fetchall()],
                'log':[dict(x) for x in c.execute('SELECT r.title,l.action,l.stamp FROM chat_log l JOIN rooms r ON l.rid=r.rid ORDER BY stamp DESC LIMIT 50').fetchall()]}

@router.get('/{rid}/boards')
def boards(rid:str):
    with room(rid) as (c,r,m,s):
        hidden=json.loads(m['prefs']).get('blocked',[])
        return [dict(id=x['pic'],day=datetime.fromtimestamp(x['stamp'],TZ).date().isoformat())
            for x in c.execute('SELECT pic,stamp,uid FROM messages WHERE rid=? AND board=1 AND deleted=0 ORDER BY seq DESC LIMIT 200',(rid,)).fetchall() if x['uid'] not in hidden]

@router.get('/{rid}/highlights')
def highlights(rid:str):
    with room(rid) as (c,r,m,s):
        start=int(datetime.now(TZ).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
        hidden=json.loads(m['prefs']).get('blocked',[])
        rows=c.execute("""SELECT x.seq,x.uid,x.label,x.body,COUNT(*) AS n FROM messages x JOIN chat_reacts a
            ON a.rid=x.rid AND a.seq=x.seq WHERE x.rid=? AND x.stamp>=? AND x.deleted=0
            GROUP BY x.seq,x.uid,x.label,x.body ORDER BY n DESC,x.seq LIMIT 30""",(rid,start)).fetchall()
        return [dict(seq=x['seq'],name=x['label'],text=x['body'],count=x['n']) for x in rows if x['uid'] not in hidden][:3]

class RoomSpec(BaseModel):
    title:str=Field(min_length=1,max_length=120)
    term:str=Field(min_length=1,max_length=32)
    course:str=Field(min_length=1,max_length=80)
    group:str=Field(min_length=1,max_length=48)
    moderator:str=Field(max_length=190)
    emails:list[str]|None=Field(default=None,max_length=600)
    slots:list[tuple[int,int,int]]=Field(default_factory=list,max_length=14)

def provision(spec,actor):
    require(all(x.strip() for x in (spec.term,spec.title,spec.group,spec.course)),'مشخصات کلاس را کامل کن.',422)
    require(all(0<=d<=6 and 0<=b<e<=1440 for d,b,e in spec.slots),'ساعت کلاس معتبر نیست.',422)
    if spec.emails is not None:
        require(spec.emails and all(len(x)<=190 and re.fullmatch(r'[^@\s]+@[^@\s]+',x.strip()) for x in spec.emails),'فهرست ایمیل معتبر نیست.',422)
    rid=room_id(json.dumps([spec.term.strip(),spec.course.strip(),spec.group.strip()]))
    with control() as c:
        u=one(c,'SELECT uid FROM users WHERE login=?',spec.moderator.strip().lower())
        require(u,'نماینده باید ابتدا در یونی‌دسک ثبت‌نام کند.',422)
        if storage.URL:
            require(management.profile(c,u['uid'])['verified'],'نماینده باید ایمیلش را تأیید کند.',422)
        create(c,rid,spec.title,spec.slots)
        r=one(c,'SELECT state FROM rooms WHERE rid=?'+(' FOR UPDATE' if storage.URL else ''),rid)
        s=json.loads(r['state'])
        s['slots']=spec.slots
        c.execute('UPDATE rooms SET title=?,state=? WHERE rid=?',(spec.title,dump(s),rid))
        if spec.emails is not None:roster(c,rid,spec.emails)
        c.execute("UPDATE chat_members SET role='member' WHERE rid=? AND role='mod'",(rid,))
        add(c,rid,u['uid'],'manual','mod')
        c.execute("UPDATE chat_members SET role='mod',source='manual' WHERE rid=? AND uid=?",(rid,u['uid']))
        c.execute("INSERT INTO chat_log VALUES(?,?,?,?,?)",(rid,actor,'provision',u['uid'],now()))
    return rid

@router.post('/provision')
def admin_provision(spec:RoomSpec):
    management.ensure_admin()
    return {'rid':provision(spec,identity.get())}
