"""Disposable, two-workspace server smoke test. Never connects to AUT."""
import sys,secrets,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import storage,main,food_plus,dishes
if not storage.URL:raise SystemExit('PostgreSQL required')
storage.initialize()
uids=[secrets.token_hex(16) for _ in range(2)]
created=[]
try:
    with storage.control() as c:
        for uid in uids:c.execute('INSERT INTO users VALUES(?,?,?,?)',(uid,uid+'@test.invalid','disabled:smoke',int(time.time())))
    for uid in uids:
        storage.provision(uid);created.append(uid)
    venue=next(iter(main.FOOD_VENUES));dish=next(iter(dishes.seed))
    for i,uid in enumerate(uids):
        token=storage.identity.set(uid)
        try:
            assert not main.list_courses()
            course=main.create_course(main.CourseIn(name='private '+str(i)))
            main.create_task(main.TaskIn(course_id=course['id'],title='task '+str(i)))
            main.set_setting('profile_name','user '+str(i))
            assert not main.food_registration_preview()['items']
            food_plus.write_review(venue,dish,food_plus.Review(score=5-2*i,body='test'))
        finally:storage.identity.reset(token)
    for i,uid in enumerate(uids):
        token=storage.identity.set(uid)
        try:
            assert len(main.list_courses())==1 and main.list_courses()[0]['name']=='private '+str(i)
            assert main.get_profile()['display_name']=='user '+str(i)
            r=food_plus.reviews(venue,dish)
            assert r['count']>=2 and r['mine']['score']==5-2*i
            assert all('author' not in x for x in r['comments'])
        finally:storage.identity.reset(token)
    print('PostgreSQL two-account isolation and shared review smoke test passed')
finally:
    with storage.control() as c:
        for uid in created:c.execute('DROP SCHEMA u_'+uid+' CASCADE')
        for uid in uids:c.execute('DELETE FROM users WHERE uid=?',(uid,))
    for uid in created:
        t=storage.identity.set(uid)
        try:storage.files().rmdir();storage.folder().rmdir()
        finally:storage.identity.reset(t)
