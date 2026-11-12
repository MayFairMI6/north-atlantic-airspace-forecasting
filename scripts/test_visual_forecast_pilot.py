import copy,unittest
import numpy as np
from visual_forecast_pilot import select,windows
class VisualForecastTests(unittest.TestCase):
 def fixture(self):
  clips=[dict(name='one',split='train',frames=[dict(seconds=float(i)) for i in range(11)])]
  labels={'one':dict(reviewed=True,points=[[i*2.,i*3.] for i in range(11)])};features={'one':np.random.default_rng(4).normal(size=(11,512))};return clips,labels,features
 def test_equal_capacity(self):
  f=self.fixture()[2]['one'][:8]
  for p in ['spaced','recent','visual_change']:
   ix=select(f,p);self.assertEqual(len(set(ix)),4);self.assertIn(7,ix);self.assertTrue((ix<8).all())
 def test_future_cannot_change_inputs(self):
  c,l,f=self.fixture();other=copy.deepcopy(l);other['one']['points'][8:]=[[999,999]]*3;f2=copy.deepcopy(f);f2['one'][8:]+=100
  for p in ['numeric_only','spaced','recent','visual_change']:
   a=windows(c,l,f,'train',p)[0];b=windows(c,other,f2,'train',p)[0]
   for k in ['features','times','numeric','cv','history']:self.assertTrue(np.array_equal(a[k],b[k]),k)
   self.assertFalse(np.array_equal(a['truth'],b['truth']))
 def test_cv_and_ablation(self):
  c,l,f=self.fixture();r=windows(c,l,f,'train','numeric_only')[0];self.assertTrue(np.allclose(r['target'],0));self.assertTrue(np.all(r['features']==0));self.assertEqual(windows(c,l,f,'test','spaced'),[])
if __name__=='__main__':unittest.main()
