import unittest
from memory_factorial import choose,bound
class MemoryTests(unittest.TestCase):
 def test_budget(self):
  self.assertEqual(bound(['old'*30,'new'],len,12),['new'])
 def test_no_duplicate_small_chunk(self):
  self.assertEqual(choose([1,2,3]),[1,2,3])
 def test_uniform(self):
  self.assertEqual(choose(list(range(20))),[0,5,10,15])
if __name__=='__main__':unittest.main()
