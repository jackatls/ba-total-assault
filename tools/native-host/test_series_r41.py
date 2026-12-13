"""Evidence integrity checks for the R40/R41 crossover."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import tempfile
import unittest

from update_r40 import series_flags

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('audit41', HERE / 'summarize-r41.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class Series41(unittest.TestCase):
    def test_libraries(self):
        with tempfile.TemporaryDirectory() as path:
            ref, new = Path(path)/'r40.dll', Path(path)/'r41.dll'
            args = SimpleNamespace(passive_r40=ref, passive_r41=new)
            ref.write_bytes(b'ba_reference_passive_scan\0ba_passive_scan\0')
            for suffix in (b'', b'ba_passive_r41_counts'):
                new.write_bytes(ref.read_bytes()+suffix)
                with self.assertRaises(ValueError):
                    series_flags('r41', args)

    def test_replay_and_mutations(self):
        data = audit.read(audit.EVIDENCE)
        self.assertEqual(audit.validate(data), data['summary'])
        for key in ['timing', 'raw', 'lib', 'lost', 'cold', 'order', 'log', 'flag']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                data = audit.read(audit.EVIDENCE)
                jobs = data['runs']['confirm']['jobs']
                r = jobs[0]['rows'][2]
                if key == 'timing':
                    r['total_ms'] += 1
                elif key == 'raw':
                    r['checkpoints_sha256'] = 'changed'
                elif key == 'lib':
                    data['libraries']['r41'] = 'wrong'
                elif key == 'lost':
                    jobs[0]['rows'].pop()
                elif key == 'cold':
                    r['warm'] = False
                elif key == 'order':
                    jobs.reverse()
                    jobs.pop()
                elif key == 'log':
                    r['frames_logged'] -= 1
                elif key == 'flag':
                    r['metadata']['fast'] = False
                audit.validate(data)


if __name__ == '__main__':
    unittest.main()
