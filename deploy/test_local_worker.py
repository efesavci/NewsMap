import os
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch


class WorkerTest(unittest.TestCase):
    def test_worker_only_defaults(self):
        script = Path(__file__).with_name('local_worker.py')
        with patch.object(sys, 'argv', [str(script), '/java']), \
             patch.dict(os.environ, {'OMP_NUM_THREADS': '1'}, clear=True), \
             patch.object(Path, 'exists', return_value=False), \
             patch.object(Path, 'is_file', return_value=True), \
             patch('os.nice', side_effect=PermissionError('unsupported')) as nice, \
             patch('os.chdir'), patch('os.execve') as launch:
            runpy.run_path(str(script))
            nice.assert_called_once_with(8)
            _, args, env = launch.call_args.args
            self.assertEqual(args[1:3], ['-XX:ActiveProcessorCount=2', '-jar'])
            self.assertEqual(env['OMP_NUM_THREADS'], '1')
            self.assertEqual(env['RAYON_NUM_THREADS'], '2')
            self.assertEqual(env['TOKENIZERS_PARALLELISM'], 'false')
            self.assertNotIn('RAYON_NUM_THREADS', os.environ)
