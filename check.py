import unittest,sqlite3
from analysis import run
from diagnosis import report,respond,months,db
class Verify(unittest.TestCase):
 def test_full(self):
  for m in months[1:]:
   with self.subTest(m=m):
    d=report(m)
    a,b=d['scope']
    self.assertEqual(d['positive']+d['negative'],b-a)
    self.assertEqual(d['daily']+d['calendar'],b-a)
    self.assertAlmostEqual(run(m+'销售额完整分析')['value'],b/100)
    cat=d['categories'][0][0]
    by=report(m,cat)
    reg=by['states'][0][0]
    cross=report(m,cat,reg)
    for i,t in enumerate([d['prev'],m]):
     ref=db.execute("select sum(price) from items join orders using(id) where status='delivered' and m=? and state=? and category=?",(t,reg,cat)).fetchone()[0] or 0
     self.assertEqual(cross['chosen'][i],ref)
 def test_chat(self):
  state={}
  for q,expected in [('两者重叠多少','先'),('2018年6月哪个品类跌得最多','watches_gifts'),('主要跌在哪个州','SP'),('两者重叠多少','20,503.27'),('买家变化','38人'),('两者重叠多少','先')]:
   z=respond(q,state,run,None);state=z['state'];self.assertIn(expected,z['text'])
 def test_invalid(self):
  self.assertRaises(ValueError,report,'2099-12')
  self.assertRaises(ValueError,report,'2018-06','not-a-category')
 def test_guard(self):
  self.assertEqual(respond('2018年6月利润',{},run,None)['status'],'blocked')
  self.assertTrue(run('2018年6月销售额为什么下降',planner=lambda ctx:({'tool':'利润'},0))['fallback'])
if __name__=='__main__':unittest.main(verbosity=2)
