import unittest,numpy as np
from forecast_flow_pilot import indices,prepare
class ForecastTests(unittest.TestCase):
 def test_causal_and_equal_capacity(self):
  x=np.arange(36).reshape(18,2).astype(float);a=np.stack([x]);b=a.copy();b[:,12:]+=999
  for policy in ['uniform','recent','event']:
   ix=indices(x[:12],policy);self.assertEqual(len(set(ix)),6);self.assertTrue({10,11}<=set(ix));self.assertTrue((ix<12).all());self.assertTrue(np.array_equal(prepare(a,policy)[0],prepare(b,policy)[0]))
 def test_constant_velocity_units(self):
  a=np.zeros((1,18,2));a[0,:,0]=np.arange(-11,7)*5;a[0,:12]-=a[0,11].copy()
  c,y,cv,truth=prepare(a,'uniform');self.assertTrue(np.allclose(cv,truth));self.assertTrue(np.allclose(y,0))
if __name__=='__main__':unittest.main()
