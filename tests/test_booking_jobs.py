import unittest
from threading import Thread
from unittest.mock import patch
import time
import food_booking_jobs as jobs
import storage

class BookingJobs(unittest.TestCase):
    def setUp(self):
        self.addCleanup(storage.identity.reset,storage.identity.set('1'*32))
        self.addCleanup(storage.session_id.reset,storage.session_id.set('test-session'))
        self.addCleanup(jobs._registry.clear)
    def wait(self,job,state):
        for _ in range(100):
            if job.snapshot()['state']==state:
                return job.snapshot()
            time.sleep(.01)
        self.fail('unexpected job state')
    def test_answer_is_session_scoped_and_single_use(self):
        key=jobs.start(lambda challenge:{'answered':challenge('fake image',1,'venue')=='aB123c'})['job']
        job=jobs.get(key)
        info=self.wait(job,'challenge')
        t=storage.session_id.set('different-session')
        try:
            with self.assertRaises(jobs.HTTPException): jobs.get(key)
        finally: storage.session_id.reset(t)
        with self.assertRaises(jobs.HTTPException):job.respond('stale','aB123c')
        with self.assertRaises(jobs.HTTPException):job.respond(info['challenge_id'],'bad')
        job.respond(info['challenge_id'],'aB123c')
        with self.assertRaises(jobs.HTTPException):job.respond(info['challenge_id'],'aB123c')
        self.assertEqual(self.wait(job,'done'),{'state':'done','answered':True})
        self.assertIsNone(job.answer)
    def test_cancel(self):
        key=jobs.start(lambda challenge:{'cancelled':challenge('fake image',1,'venue') is None})['job']
        job=jobs.get(key)
        info=self.wait(job,'challenge')
        job.respond(info['challenge_id'],None)
        self.assertEqual(self.wait(job,'done'),{'state':'done','cancelled':True})
    def test_timeout(self):
        with patch.object(jobs,'CHALLENGE_SECONDS',.01):
            key=jobs.start(lambda challenge:{'expired':challenge('fake image',1,'venue') is None})['job']
            self.assertEqual(self.wait(jobs.get(key),'done'),{'state':'done','expired':True})

class OfficialForm(unittest.TestCase):
    def simulate(self,mode):
        from food_token_booking import _submit, HOST
        from types import SimpleNamespace
        from unittest.mock import Mock
        observer=[None]
        calls=[]
        frame=Mock()
        frame.page=frame
        frame.on.side_effect=lambda _,fn:observer.__setitem__(0,fn)
        def response(name):
            observer[0](SimpleNamespace(url=HOST+name,request=SimpleNamespace(method='POST'),ok=True,finished=lambda:None))
        start=Mock()
        def click():
            calls.append('prepare')
            response('PrepareReservation')
            if mode=='direct':
                calls.append('save')
                response('SaveReservations')
        start.click.side_effect=click
        dialog=Mock()
        dialog.count.return_value=1
        dialog.is_visible.return_value=True
        image=Mock()
        image.screenshot.return_value=b'png'
        field=Mock()
        field.fill.side_effect=lambda code,**kw:calls.append(('human',code))
        submit=Mock()
        def confirm(**kw):
            calls.append('save')
            response('SaveReservations')
        submit.click.side_effect=confirm
        start.click.side_effect=lambda **kw:click()
        selectors={'#btnReg2':start,'#reservationCaptchaDialog':dialog,'#reservationCaptchaContent':image,
                   '#ReservationCaptchaCode':field,'#confirmReservationCaptcha':submit}
        frame.locator.side_effect=lambda q:selectors[q]
        def challenge(image,count,venue):
            self.assertEqual(image,'cG5n')
            return 'aBc123' if mode=='captcha' else None
        result=_submit(frame,None if mode=='background' else challenge,lambda:True,1,'venue')
        return result,calls
    def test_direct(self):
        result,calls=self.simulate('direct')
        self.assertTrue(result[0]);self.assertEqual(calls,['prepare','save'])
    def test_human_code(self):
        result,calls=self.simulate('captcha')
        self.assertTrue(result[0]);self.assertEqual(calls,['prepare',('human','aBc123'),'save'])
    def test_cancel_and_background(self):
        for mode in ('cancel','background'):
            result,calls=self.simulate(mode)
            self.assertFalse(result[0]);self.assertEqual(calls,['prepare'])

class TokenEdit(unittest.TestCase):
    def simulate(self,cross=False,consent=True,fail_second=False):
        from food_token_booking import edit
        old=dict(item_ref='old',restaurant_key='a',restaurant_name='A')
        new=dict(item_ref='new',restaurant_key='b' if cross else 'a',restaurant_name='B')
        stages=[]
        def extract(frame,data):
            req=data['tokenStage']
            refs=[x['item_ref'] for x in req['rows']]
            stages.append((refs,req['removeRef'],req['verify']))
            if req['verify']:
                return dict(results=[dict(item_ref=x,success=True) for x in refs])
            return dict(ready=refs,results=[])
        with patch('food_token_booking._submit',side_effect=[(True,'ok'),(not fail_second,'cancelled')]) as submit:
            result=edit(None,dict(old=old,new=new,consent=consent),extract,None,lambda:True)
            return result['status'],submit.call_count,stages
    def test_single_form(self):
        self.assertEqual(self.simulate(),('confirmed',1,[(['old','new'],'old',False),(['old','new'],'old',True)]))
    def test_cross(self):
        self.assertEqual(self.simulate(True,False),('blocked',0,[]))
        self.assertEqual(self.simulate(True,True,True)[:2],('partial',2))
        status,count,stages=self.simulate(True)
        self.assertEqual((status,count),('confirmed',2))
        self.assertEqual(stages,[(['new'],None,False),(['old'],'old',False),(['old'],'old',True),(['new'],None,False),(['new'],None,True)])
