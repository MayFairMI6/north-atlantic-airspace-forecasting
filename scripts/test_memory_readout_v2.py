import unittest
from memory_readout_v2 import resolve,sources
class ReadoutTests(unittest.TestCase):
 def test_retained_only(self):
  q='Before the correction, what did we call Elm, and in which turn did we introduce that name? Also recall that original scene: What colour?'
  d=[dict(turn=1,text='For this conversation, call the first scene Pine.'),dict(turn=3,text='Correction to our labels: rename Pine to Elm.')]
  n,v=resolve(q,d);self.assertEqual((n['original_name'],n['introduced_turn'],v),('Pine',1,'What colour?'))
  self.assertEqual(resolve(q,[])[0]['original_name'],'unknown')
  self.assertIsNone(resolve(q,d[1:])[0]['introduced_turn'])
 def test_source_rejection(self):
  self.assertEqual(sources('S1',{1:'abc'})[0],['abc'])
  for text in ['S2','1,2,3','S1,S1','a made-up frame']:
   self.assertFalse(sources(text,{1:'abc'})[0])
if __name__=='__main__':unittest.main()
