import unittest
from unittest.mock import Mock, patch
import university as u


class Moodle(unittest.TestCase):
    def test_dashboard_fallback(self):
        page, other = Mock(), Mock()
        other.url = 'https://example.org/my/'
        page.frames = [other, page]
        page.locator.return_value.count.return_value=0
        page.goto.side_effect = lambda url, **kw: setattr(page, 'url', url)
        result = {'courses': [{'external_id': '42', 'name': 'درس'}]}
        page.evaluate.side_effect = [None, None, result]
        with patch.object(u, '_route', return_value=None):
            self.assertEqual(u._visit_moodle(page, None, False), (page, result))
        self.assertEqual([x.args[0] for x in page.goto.call_args_list],
                         [u.MOODLE_HOME,u.MOODLE,u.MOODLE+'courses.php'])
        other.evaluate.assert_not_called()

    def test_no_second_password_submission(self):
        page = Mock(url=u.CAS)
        with patch.object(u, 'login_screen', return_value=True), patch.object(u, 'sign_in') as submit:
            with self.assertRaises(u.HTTPException):
                u._visit_moodle(page, None, True)
            submit.assert_not_called()

    def test_prefers_cas_to_dashboard(self):
        page = Mock(url='https://courses.aut.ac.ir/login/index.php')
        cas = page.url+'?authCAS=CAS'
        page.locator.return_value.evaluate_all.return_value = [u.MOODLE,cas]
        self.assertEqual(u._route(page,u.MOODLE),cas)

    def test_guided_reads_only_personal_dashboard(self):
        page = Mock(url=u.MOODLE)
        other = Mock(url='https://example.org/my/')
        ctx = Mock(pages=[other,page])
        page.main_frame.evaluate.return_value={'courses':[{'external_id':'9','name':'درس'}]}
        frame,data = u._guided_moodle(ctx)
        self.assertIs(frame,page.main_frame)
        self.assertEqual(len(data['courses']),1)
        other.locator.assert_not_called()

    def test_errors_do_not_expose_url(self):
        page=Mock(url=u.MOODLE+'?private=example')
        page.frames=[page]
        page.locator.return_value.count.return_value=0
        page.evaluate.side_effect=RuntimeError('confidential')
        with patch.object(u,'_route',return_value=None),self.assertRaises(u.HTTPException) as error:
            u._visit_moodle(page,None,True)
        self.assertIn('M-READ',error.exception.detail)
        self.assertNotIn('confidential',error.exception.detail)
        self.assertNotIn('private',error.exception.detail)

    def test_aut_provider_redirect(self):
        page = Mock(url='about:blank')
        ctx = Mock(pages=[page])
        ctx.new_page.return_value = page
        page.frames = [page]
        links = {
            u.MOODLE_HOME: [u.MOODLE, u.MOODLE_LOGIN],
            u.MOODLE_LOGIN: [u.MOODLE_LOGIN+'?lang=en',u.MOODLE_LOGIN,
                             u.MOODLE_LOGIN+'?authCASattras=CASattras'],
        }
        def go(url, **kw):
            page.url = u.CAS+'?service=https%3A%2F%2Fcourses.aut.ac.ir%2Flogin%2Findex.php' if url==u.MOODLE_SSO else url
        def locate(selector):
            loc = Mock()
            loc.count.return_value = int(page.url in links if selector=='body.notloggedin' else u.trusted_login(page.url))
            loc.evaluate_all.return_value = links.get(page.url,[])
            return loc
        page.goto.side_effect = go
        page.locator.side_effect = locate
        def signin(tab, creds):
            self.assertTrue(u.trusted_login(tab.url))
            tab.url = u.MOODLE
            return True
        courses = {'courses':[{'name':'نمونه','external_id':'24'}]}
        page.evaluate.return_value = courses
        with patch.object(u,'sign_in',side_effect=signin) as submit:
            self.assertEqual(u.visit(u.MOODLE,ctx,('demo','dummy')), (page,courses))
            submit.assert_called_once()
        self.assertEqual([x.args[0] for x in page.goto.call_args_list],
                         [u.MOODLE_HOME,u.MOODLE_LOGIN,u.MOODLE_SSO])
        page.evaluate.assert_called_once()

    def test_skip_external_provider_and_language(self):
        page=Mock(url=u.MOODLE_LOGIN)
        page.locator.return_value.evaluate_all.return_value=[
            'https://example.org/login/index.php?authCASattras=CASattras',
            u.MOODLE_LOGIN+'?lang=en',u.MOODLE_LOGIN]
        self.assertIsNone(u._route(page,u.MOODLE))
