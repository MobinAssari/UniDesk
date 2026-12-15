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
                         [u.MOODLE+'courses.php',u.MOODLE])
        other.evaluate.assert_not_called()

    def test_no_second_password_submission(self):
        page = Mock(url=u.CAS)
        with patch.object(u, 'login_screen', return_value=True), patch.object(u, 'sign_in') as submit:
            with self.assertRaises(u.HTTPException):
                u._visit_moodle(page, None, True)
            submit.assert_not_called()
