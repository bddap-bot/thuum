import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from thuum import hold_train as H


class ResumeTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.work = Path(d.name)
        rng = np.random.default_rng(1)
        rir = np.zeros((2, 1000), np.float16)
        rir[:, 0] = 1
        np.save(self.work / 'rirs.npy', rir)
        np.save(self.work / 'noise.npy', rng.normal(0, 0.05, 100000).astype(np.float16))
        self.audio = rng.integers(-10000, 10000, 32 * 1600, dtype=np.int16)
        self.spans = [(i * 1600, (i + 1) * 1600) for i in range(32)]
        self.targets = [[i % len(H.WORDS) + 1] for i in range(32)]

    def data(self):
        return H.Data(self.audio, self.spans, self.targets, 4, 6237, self.work, 0.3)

    def batches(self, start, workers, n):
        steps, batches = zip(*H.batches(self.data(), start, start + n, workers))
        self.assertEqual(steps, tuple(range(start, start + n)))
        return batches

    def assertSameBatches(self, a, b):
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            for s, t in zip(x, y):
                self.assertTrue(torch.equal(s, t))

    def test_a_resumed_run_continues_the_uninterrupted_stream(self):
        whole = self.batches(0, 4, 24)
        self.assertSameBatches(self.batches(13, 4, 11), whole[13:])
        self.assertSameBatches([self.data()[13]], whole[13:14])

    def test_the_stream_does_not_depend_on_the_worker_count(self):
        whole = self.batches(0, 4, 12)
        self.assertSameBatches(self.batches(0, 3, 12), whole)
        self.assertSameBatches(self.batches(5, 1, 7), whole[5:])

    def test_batches_differ(self):
        whole = self.batches(0, 2, 8)
        self.assertEqual(len({b[0].numpy().tobytes() for b in whole}), 8)
