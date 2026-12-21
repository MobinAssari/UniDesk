import unittest
from unittest.mock import Mock
import university as u


class MenuRead(unittest.TestCase):
    def test_optional_balance(self):
        page = Mock()
        page.evaluate.return_value = {'items':[1]}
        page.locator.return_value.first.inner_text.side_effect = TimeoutError()
        self.assertEqual(u.extract(page,u.FOOD,None), {'items':[1]})
        page.evaluate.assert_called_once()

    def test_safe_messages(self):
        for text,code in [('MENU_VENDOR','VENDOR'),('پاسخ سامانه 503','NETWORK'),
                          ('نشست ورود','LOGIN'),('ساختار منو','FORMAT'),('unknown','READ')]:
            page = Mock()
            page.evaluate.side_effect = RuntimeError(text+' secret')
            with self.assertRaises(u.HTTPException) as ctx:
                u.extract(page,u.FOOD,None)
            self.assertIn('MENU_'+code,ctx.exception.detail)
            self.assertNotIn('secret',ctx.exception.detail)
