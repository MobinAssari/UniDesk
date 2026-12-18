import unittest
from food_rules import plan

def item(ref,food,venue='a',price=100,day='2026-12-19',meal='lunch',**kw):
    return dict(source_ref=ref,dish_key=food,restaurant_key=venue,price_value=price,service_date=day,meal_type=meal,is_selectable=1,is_reserved=0,data_food_options='',data_precount=0,reservation_id='r',restaurant_id='v',price_label='100',person_group_id='g',wallet_id='1',**kw)

class RulesTest(unittest.TestCase):
    def setUp(self):self.p=dict(foods=['x','y'],venues=['a','b'],days=list(range(7)),meals=['lunch','dinner'],weekly_limit_rial=1000)
    def runplan(self,items,sel=(),**kw):return plan(items,sel,self.p,'2026-12-19',**kw)['chosen']
    def test_food_priority(self):self.assertEqual(self.runplan([item('1','y'),item('2','x','b')])[0]['source_ref'],'2')
    def test_venue_tie(self):self.assertEqual(self.runplan([item('1','x','b',50),item('2','x','a',200)])[0]['source_ref'],'2')
    def test_unknown(self):self.assertEqual(self.runplan([item('1','z'),item('2','x','c')]),[])
    def test_existing_draft(self):self.assertEqual(self.runplan([item('1','x')],[item('0','y')]),[])
    def test_existing_remote(self):self.assertEqual(self.runplan([item('1','x'),dict(item('2','y'),is_reserved=1)]),[])
    def test_fresh(self):self.assertEqual(self.runplan([item('1','x'),item('2','y')],fresh_refs={'2'},group='g',wallet='1')[0]['source_ref'],'2')
    def test_options_and_unavailable(self):self.assertEqual(self.runplan([dict(item('1','x'),data_food_options='extra'),dict(item('2','y'),is_selectable=0)]),[])
    def test_limit(self):self.p['weekly_limit_rial']=150;self.assertEqual(len(self.runplan([item('1','x'),item('2','x',day='2026-12-20')])),1)
    def test_existing_budget(self):self.p['weekly_limit_rial']=150;self.assertEqual(self.runplan([item('1','x')],[item('2','y',day='2026-12-20')]),[])
    def test_cheaper_fallback(self):self.p['weekly_limit_rial']=100;self.assertEqual(self.runplan([item('1','x',price=200),item('2','y')])[0]['source_ref'],'2')
    def test_weeks(self):self.p['weekly_limit_rial']=100;self.assertEqual(len(self.runplan([item('1','x'),item('2','x',day='2026-12-26'),item('3','x',day='2027-01-02')])),2)
    def test_day_meal(self):self.p['days']=[0];self.p['meals']=['lunch'];self.assertEqual(self.runplan([item('1','x',meal='dinner'),item('2','x',day='2026-12-20')]),[])
    def test_group(self):self.assertEqual(self.runplan([item('1','x')],group='other'),[])
    def test_wallet(self):self.assertEqual(self.runplan([item('1','x')],wallet='2'),[])
    def test_nonpositive_price(self):self.assertEqual(self.runplan([item('1','x',price=0)]),[])
if __name__=='__main__':unittest.main()
