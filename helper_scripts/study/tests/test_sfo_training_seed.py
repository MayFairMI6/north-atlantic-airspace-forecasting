"""PROCEDURAL. Compare a short seeded training run with the frozen Table 2 implementation."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import torch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import benchmark_sfo_flow_tiny as archived


class SeededTraining(unittest.TestCase):
    def test_seed_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / 'fixture.npz'
            # Exercise the production six-state loader and 256-window validation fixture.
            rng = np.random.default_rng(5)
            split = np.array(['train'] * 8 + ['val'] * 256 + ['test'])
            arrays = dict(split=split)
            for part, offset in [('history', -42), ('future', 1)]:
                shape = (len(split), 43)
                arrays[part + '_t_s'] = np.tile(np.arange(offset, offset + 43), (len(split), 1))
                arrays[part + '_xyz_m'] = rng.normal(size=(*shape, 3))
                for field in ['speed_mps', 'track_deg', 'vrate_mps']:
                    arrays[part + '_' + field] = rng.normal(size=shape)
            np.savez(source, **arrays)
            settings = ['--steps','2','--batch','4','--device','cpu']
            ref = base / 'archived'
            ref.mkdir()
            threads = torch.get_num_threads()
            self.addCleanup(torch.set_num_threads, threads)
            torch.set_num_threads(1)
            with patch.object(archived, 'OUT', ref), patch.object(archived, 'SOURCE', source), \
                 patch.object(sys, 'argv', ['archived','--mode','train',*settings]):
                archived.run()

            def launch(name, seed=None, check=True):
                path = base / name
                command = [sys.executable, str(SCRIPTS / 'train_sfo_flow_tiny.py'), *settings,
                           '--input', str(source), '--output', str(path)]
                if seed is not None:
                    command.extend(['--seed',str(seed)])
                return subprocess.run(command, check=check, capture_output=True, text=True,
                                      env=dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1'))

            def load(name):
                return torch.load(base/name/'independent.pt', map_location='cpu', weights_only=True)

            previous = load('archived')
            for name, seed in [('default',None), ('same',42), ('changed',43)]:
                launch(name, seed)
                expected = 42 if seed is None else seed
                checkpoint = load(name)
                for record in [checkpoint, json.loads((base/name/'run_config.json').read_text()),
                               json.loads((base/name/'training_status.json').read_text())]:
                    self.assertEqual((record['seed'], record['validation_seed']), (expected,17))
                same_weights = all(torch.equal(t, checkpoint['weights'][k]) for k,t in previous['weights'].items())
                self.assertEqual(same_weights, expected == 42)
                if expected == 42:
                    old_loss = json.loads((ref/'training_status.json').read_text())['validation_loss']
                    self.assertEqual(old_loss, json.loads((base/name/'training_status.json').read_text())['validation_loss'])
            earlier = (base/'changed'/'independent.pt').read_bytes()
            self.assertNotEqual(launch('changed',42,False).returncode,0)
            self.assertEqual(earlier,(base/'changed'/'independent.pt').read_bytes())
            self.assertNotEqual(launch('invalid',-1,False).returncode,0)
            self.assertFalse((base/'invalid').exists())


if __name__ == '__main__':
    unittest.main()
