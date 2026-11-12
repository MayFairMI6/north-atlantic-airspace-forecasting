import unittest
import numpy as np
import cv2
from optical_frame_selector import OpticalFrameSelector,FlowConfig
class Tests(unittest.TestCase):
 def setUp(self):
  rng=np.random.default_rng(17);self.im=rng.integers(0,256,(224,320,3),dtype=np.uint8)
 def test_identical_and_gap(self):
  s=OpticalFrameSelector();self.assertTrue(s.observe(self.im,0)['selected']);self.assertFalse(s.observe(self.im,1)['selected']);self.assertEqual(s.observe(self.im,3)['reason'],'max_gap')
 def test_horizontal_and_vertical(self):
  for dx,dy in [(5,0),(0,5)]:
   s=OpticalFrameSelector(FlowConfig(threshold=.001,chunk_seconds=4));s.observe(self.im,0)
   moved=cv2.warpAffine(self.im,np.float32([[1,0,dx],[0,1,dy]]),(320,224));r=s.observe(moved,1)
   self.assertEqual(r['reason'],'motion_threshold');self.assertGreater(r['global_motion'],.005)
 def test_budget_and_causality(self):
  s=OpticalFrameSelector(FlowConfig(max_frames_per_chunk=2));blank=np.zeros_like(self.im)
  self.assertTrue(s.observe(blank,0)['selected']);self.assertEqual(s.observe(blank,1)['reason'],'chunk_budget');self.assertTrue(s.observe(blank,5)['selected']);self.assertEqual(s.observe(blank,6)['reason'],'chunk_budget')
  self.assertTrue(s.observe(blank,10)['selected'])
  with self.assertRaises(ValueError):s.observe(blank,9)
 def test_prefix_invariance(self):
  a,b=OpticalFrameSelector(),OpticalFrameSelector()
  ra=[a.observe(self.im,t) for t in range(5)];rb=[b.observe(self.im,t) for t in range(5)]
  b.observe(np.zeros_like(self.im),5);self.assertEqual(ra,rb)
if __name__=='__main__':unittest.main()
