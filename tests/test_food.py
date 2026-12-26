"""Offline regression tests. Run from the project directory with python -m unittest discover -s tests."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta
import os
if os.getenv("DATABASE_URL") or os.getenv("PUBLIC_ORIGIN"):
    raise RuntimeError("Run local tests without server environment variables")
import main as m


class Planner(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(m.storage,'DATA',Path(tmp.name))
        db.start()
        self.addCleanup(db.stop)
        self.addCleanup(m.identity.reset,m.identity.set('1'*32))
        m.storage.initialize()
        m.storage.provision(m.identity.get())
        self.week=m._food_week_start(datetime.now(m._tehran_timezone()).date().isoformat())+timedelta(days=7)
        self.day=str(self.week)
        self.menu()

    def menu(self,venue='toranj',reserved=False,price=350000,day=None,selectable=True):
        day=day or self.day
        item=dict(service_date=day,meal_type='lunch',restaurant_key=venue,
            restaurant_id=m.FOOD_RESTAURANT_IDS[venue],food_name='عدس پلو',price_value=price,
            price_label=str(price),reservation_id='testreservation123',is_selectable=selectable,is_reserved=reserved)
        m._save_menu(m.FoodMenuImportIn(page_url='https://food.aut.ac.ir/Reserves',
            items=[item],venues_checked=[venue],person_group_id='3',wallet_id='1',
            week_ranges=[dict(restaurant_key=venue,range_start=day,range_end=day,week_key='next')]))

    def plan(self,venue='toranj'):
        ref=next(x['source_ref'] for x in m.get_food_menu()['items'] if x['restaurant_key']==venue)
        m.save_food_selection(m.FoodSelectionIn(service_date=self.day,meal_type='lunch',item_ref=ref))
        return m.ConfirmFood(week=self.day,group='3',wallet='1',refs=[ref])

    def test_live_vendor(self):
        day=self.day
        key='aut_47'
        data=dict(page_url='https://food.aut.ac.ir/Reserves',person_group_id='3',
            items=[dict(service_date=day,meal_type='lunch',restaurant_key=key,
                restaurant_id='47',restaurant_name='سلف جدید',food_name='عدس پلو',
                price_value=350000,price_label='350000',reservation_id='testreservation123',is_selectable=True)],
            week_ranges=[dict(restaurant_key=key,range_start=day,range_end=day,week_key='next')])
        with patch.object(m.university_sync.university,'run',return_value=data):
            menu,_=m.university_sync.menu(m.FoodMenuImportIn,m.FOOD_RESTAURANT_IDS)
            m._save_menu(menu)
            self.assertEqual(m.get_food_menu()['venues'][key],'سلف جدید')
            self.assertIn(key,m.get_food_preferences()['visible_venues'])
            self.plan(key)
            m.put_food_preferences(m.FoodPreferencesIn(visible_venues=['toranj']))
            self.assertNotIn(key,m.get_food_preferences()['visible_venues'])
            data['items'][0]['restaurant_id']='1'
            with self.assertRaises(m.HTTPException):
                m.university_sync.menu(m.FoodMenuImportIn,m.FOOD_RESTAURANT_IDS)
        self.assertIsNone(m.university_sync.restaurant_id('aut_1',m.FOOD_RESTAURANT_IDS))

    def test_token_portal_menu_and_booking_preview(self):
        day=self.day
        key='aut_name_0123456789abcdef'
        data=dict(page_url='https://food.aut.ac.ir/Reserves',person_group_id='g0123456789abcdef',
            wallet_id='w0123456789abcdef',protocol='token',
            items=[dict(service_date=day,meal_type='lunch',restaurant_key=key,
                restaurant_id='n0123456789abcdef',restaurant_name='سلف جدید',food_name='عدس پلو',
                price_value=350000,price_label='350000',is_selectable=True)],
            week_ranges=[dict(restaurant_key=key,range_start=day,range_end=day,week_key='next')])
        with patch.object(m.university_sync.university,'run',return_value=data):
            menu,_=m.university_sync.menu(m.FoodMenuImportIn,m.FOOD_RESTAURANT_IDS)
            m._save_menu(menu)
            self.assertEqual(m.get_food_menu()['venues'][key],'سلف جدید')
            self.assertIn(key,m.get_food_preferences()['visible_venues'])
            self.assertEqual(m.get_setting('food_person_group_id'),data['person_group_id'])
            self.assertEqual(m.get_setting('food_wallet_id'),data['wallet_id'])
            ref=next(x['source_ref'] for x in m.get_food_menu()['items'] if x['restaurant_key']==key)
            m.save_food_selection(m.FoodSelectionIn(service_date=day,meal_type='lunch',item_ref=ref))
            self.assertTrue(m.food_registration_preview()['items'][0]['ready'])
            with patch.object(m.university,'run',return_value={'results':[dict(item_ref=ref, service_date=day, meal_type='lunch', food_name='عدس پلو',success=True,message='تأیید شد')]}):
                result=m.confirm_food(m.ConfirmFood(week=day,group=data['person_group_id'],wallet=data['wallet_id'],refs=[ref]))
                self.assertTrue(result['results'][0]['success'])

    def token_edit_fixture(self):
        import json
        self.menu(reserved=True)
        self.menu('polyfood')
        group, wallet='g'+'a'*16,'w'+'b'*16
        for key,val in [('food_portal_protocol','token'),('food_person_group_id',group),('food_wallet_id',wallet)]:
            m.set_setting(key,val)
        with m.db() as c:
            c.execute("UPDATE food_menu_items SET reservation_id='', person_group_id=?,wallet_id=?",(group,wallet))
        data=m.get_food_menu()
        m.set_setting("account_menu_refs",json.dumps([r['source_ref'] for r in data['items']]))
        return data['selections'][0]['item_ref'],next(r['source_ref'] for r in data['items'] if r['restaurant_key']=='polyfood')

    def test_token_cancel(self):
        old,_=self.token_edit_fixture()
        with patch.object(m.university,'run',return_value=dict(status='cancelled',message='ok')):
            m._edit_reservation(m.ReservationEdit(action='cancel',original_ref=old),None)
        self.assertFalse(m.get_food_menu()['selections'])
        self.assertEqual(m.get_setting('cancelled_slot:'+self.day+':lunch'),'1')

    def test_token_cross_consent_and_result(self):
        old,new=self.token_edit_fixture()
        req=m.ReservationEdit(action='replace',original_ref=old,target_ref=new)
        with patch.object(m.university,'run',return_value=dict(status='confirmed',message='ok')) as run:
            with self.assertRaises(m.HTTPException):m._edit_reservation(req,None)
            run.assert_not_called()
            req.allow_two_steps=True
            m._edit_reservation(req,None)
        self.assertEqual(m.get_food_menu()['selections'][0]['item_ref'],new)

    def test_token_uncertain_locks_retry(self):
        old,_=self.token_edit_fixture()
        req=m.ReservationEdit(action='cancel',original_ref=old)
        with patch.object(m.university,'run',return_value=dict(status='unknown',message='check')) as run:
            for _ in range(2):
                with self.assertRaises(m.HTTPException):m._edit_reservation(req,None)
            self.assertEqual(run.call_count,1)
        self.assertEqual(m.get_food_menu()['selections'][0]['registration_message'],'checking_change')

    def test_partial(self):
        self.menu(reserved=True)
        self.menu('polyfood')
        self.assertEqual(m.get_food_menu()['selections'][0]['is_official_reserved'],1)
        with self.assertRaises(m.HTTPException):
            self.plan('polyfood')
        with self.assertRaises(m.HTTPException):
            m.delete_food_selection(self.day,'lunch')

    def test_stale(self):
        order=self.plan()
        self.menu(price=450000)
        with patch.object(m.university,'read') as read,self.assertRaises(m.HTTPException):
            m.confirm_food(order)
        read.assert_not_called()

    def test_changed_selection(self):
        old=self.plan()
        self.menu('polyfood')
        self.plan('polyfood')
        with self.assertRaises(m.HTTPException):
            m.confirm_food(old)
        self.assertEqual(len(m.get_food_menu()['selections']),1)

    def test_no_repeat(self):
        order=self.plan()
        with patch.object(m.university,'read',return_value={'results':[dict(item_ref=order.refs[0],success=True)]}) as read:
            m.confirm_food(order)
            with self.assertRaises(m.HTTPException):
                m.confirm_food(order)
            read.assert_called_once()
        self.assertEqual(m.food_registration_preview()['ready_count'],0)

    def test_disabled(self):
        self.menu(selectable=False)
        with self.assertRaises(m.HTTPException):
            self.plan()
        self.assertEqual(m.food_registration_preview()['ready_count'],0)

    def test_replacement(self):
        self.menu(reserved=True)
        self.menu('polyfood')
        data=m.get_food_menu()
        old=data['selections'][0]['item_ref']
        target=next(x for x in data['items'] if x['restaurant_key']=='polyfood')
        change=m.FoodChange(service_date=self.day,meal_type='lunch',original_ref=old,item_ref=target['source_ref'])
        m.save_change(change)
        self.assertEqual(m.get_food_menu()['changes'][0]['item_ref'],target['source_ref'])
        self.assertEqual(m.get_food_menu()['selections'][0]['item_ref'],old)
        self.assertFalse(m.food_registration_preview()['items'])
        m.discard_change(change)
        self.assertFalse(m.get_food_menu()['changes'])
        m.save_change(change)
        self.menu('polyfood',reserved=True)
        self.assertFalse(m.get_food_menu()['changes'])
        self.assertEqual(m.get_food_menu()['selections'][0]['item_ref'],target['source_ref'])

    def test_wrong_week(self):
        order=self.plan()
        order.week=str(self.week-timedelta(days=7))
        with self.assertRaises(m.HTTPException):
            m.confirm_food(order)

    def test_locked(self):
        with m._food_change(), self.assertRaises(m.HTTPException):
            self.plan()

    def test_portal_exception_window(self):
        self.day=str(datetime.now(m._tehran_timezone()).date())
        self.week=m._food_week_start(self.day)
        self.menu()
        ref=next(x['source_ref'] for x in m.get_food_menu()['items'] if x['service_date']==self.day)
        m.save_food_selection(m.FoodSelectionIn(service_date=self.day,meal_type='lunch',item_ref=ref))
        self.assertEqual(m.food_registration_preview()['ready_count'],1)

    def test_apply_change(self):
        day=self.day
        def dish(name,booked):
            return dict(service_date=day,meal_type='lunch',restaurant_key='toranj',
                restaurant_id='1',food_name=name,price_value=350000,price_label='350000',
                reservation_id='testreservation123'+str(int(booked)),is_selectable=True,
                is_reserved=booked,data_precount=int(booked))
        m._save_menu(m.FoodMenuImportIn(page_url='https://food.aut.ac.ir/Reserves',
            items=[dish('old',True),dish('new',False)],venues_checked=['toranj'],person_group_id='3',wallet_id='1',
            week_ranges=[dict(restaurant_key='toranj',range_start=day,range_end=day,week_key='next')]))
        data=m.get_food_menu()
        old=data['selections'][0]['item_ref']
        target=next(x for x in data['items'] if x['food_name']=='new')['source_ref']
        change=m.FoodChange(service_date=day,meal_type='lunch',original_ref=old,item_ref=target)
        m.save_change(change)
        with patch.object(m.university,'read',return_value={'status':'unknown','message':'unknown'}):
            with self.assertRaises(m.HTTPException):
                m.apply_food_change(change)
        self.assertEqual(m.get_food_menu()['selections'][0]['item_ref'],old)
        self.assertEqual(m.get_food_menu()['selections'][0]['registration_message'],'checking_change')
        with self.assertRaises(m.HTTPException):
            m.apply_food_change(change)
        m._save_menu(m.FoodMenuImportIn(page_url='https://food.aut.ac.ir/Reserves',
            items=[dish('old',True),dish('new',False)],venues_checked=['toranj'],person_group_id='3',wallet_id='1',
            week_ranges=[dict(restaurant_key='toranj',range_start=day,range_end=day,week_key='next')]))
        with patch.object(m.university,'read',return_value={'status':'confirmed','message':'ok'}) as read:
            self.assertTrue(m.apply_food_change(change)['ok'])
            with self.assertRaises(m.HTTPException):
                m.apply_food_change(change)
            read.assert_called_once()
        data=m.get_food_menu()
        self.assertEqual(data['selections'][0]['item_ref'],target)
        self.assertEqual([x['source_ref'] for x in data['items'] if x['is_reserved']],[target])
        self.assertFalse(data['changes'])

    def test_partial_sync_keeps_bad_range_and_updates_good_range(self):
        periods=[dict(week_key='next',restaurant_key=v,range_start=self.day,range_end=self.day)
                 for v in ('toranj','polyfood')]
        rows=[dict(service_date=self.day,restaurant_key=v,restaurant_id=m.FOOD_RESTAURANT_IDS[v],
                   food_name='تازه' if v=='polyfood' else '',price_value=100,meal_type='lunch',
                   reservation_id='testreservation123') for v in ('toranj','polyfood')]
        data=dict(page_url=m.university.FOOD,week_ranges=periods,items=rows)
        with patch.object(m.university,'read',return_value=data):
            report=m._refresh_menu()
        self.assertTrue(report['partial'])
        self.assertEqual(report['venues_synced'],1)
        self.assertTrue(m.sync_times()['food_partial'])
        self.assertEqual({x['restaurant_key']:x['food_name'] for x in m.get_food_menu()['items']},
                         {'toranj':'عدس پلو','polyfood':'تازه'})
        self.assertEqual(len(report['fresh_ranges']),1)

    def test_invalid_sync_keeps_reservation_and_timestamp(self):
        self.menu(reserved=True)
        old=m.get_food_menu()
        m.set_setting('last_sync_food','123')
        for data in [None,{},dict(items=[{}],week_ranges=[dict(restaurant_key='toranj',
                     range_start=self.day,range_end=self.day,week_key='next')])]:
            with patch.object(m.university,'read',return_value=data),self.assertRaises(m.HTTPException) as error:
                m._refresh_menu()
            self.assertEqual(error.exception.status_code,422)
            self.assertEqual(m.get_food_menu()['selections'],old['selections'])
            self.assertEqual(m.get_food_menu()['items'],old['items'])
            self.assertEqual(m.sync_times()['food'],'123')

    def test_moodle_incomplete_memberships(self):
        good={'external_id':'47','name':'Math'}
        data=dict(platform='aut_moodle',courses=[good,{'external_id':'xx','name':'Other'}],enrollment_complete=True)
        with patch.object(m.university,'read',return_value=data),patch.object(m.classroom,'local_sync') as sync:
            result=m._sync_courses()
            sync.assert_called_once_with([good],complete=False)
            self.assertTrue(result['partial'])
            self.assertTrue(m.sync_times()['courses_partial'])
            data['courses']=[good]
            m._sync_courses()
            sync.assert_called_with([good],complete=True)
            self.assertNotIn('courses_partial',m.sync_times())
            data['courses']=[{'external_id':'1','name':'Site'}]
            with self.assertRaises(m.HTTPException):m._sync_courses()
            self.assertEqual(sync.call_count,2)
