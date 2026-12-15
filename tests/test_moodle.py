import unittest
from unittest.mock import Mock, patch
import university as u


class Moodle(unittest.TestCase):
    def test_dashboard_fallback(self):
        page, other = Mock(), Mock()
        other.url = 'https://example.org/my/'
        page.frames = [other, page]
        page.goto.side_effect = lambda url, **kw: setattr(page, 'url', url)
        result = {'courses': [{'external_id': '42', 'name': 'درس'}]}
        page.evaluate.side_effect = [None, result]
        with patch.object(u, '_route', return_value=None):
            self.assertEqual(u._visit_moodle(page, None, False), (page, result))
        self.assertEqual([x.args[0] for x in page.goto.call_args_list],
                         [u.MOODLE,u.MOODLE+'courses.php'])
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
        page.evaluate.side_effect=RuntimeError('confidential')
        with patch.object(u,'_route',return_value=None),self.assertRaises(u.HTTPException) as error:
            u._visit_moodle(page,None,True)
        self.assertIn('M-READ',error.exception.detail)
        self.assertNotIn('confidential',error.exception.detail)
        self.assertNotIn('private',error.exception.detail)
