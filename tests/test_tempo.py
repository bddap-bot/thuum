import unittest

import numpy as np

from thuum import tempo
from thuum.human import LEAD


class TempoTest(unittest.TestCase):
    def test_only_the_speech_is_compressed(self):
        rng = np.random.default_rng(6237)
        speech = (np.sin(np.arange(24000) * 2 * np.pi * 180 / 16000) * 8000).astype(np.int16)
        pcm = np.concatenate([rng.integers(-50, 50, LEAD), speech, rng.integers(-50, 50, 9000)]).astype(np.int16)
        end = LEAD + len(speech)
        same = tempo.faster(pcm, end, 1.0)
        self.assertTrue(np.array_equal(same, pcm[:end + tempo.TRAIL]))
        fast = tempo.faster(pcm, end, 1.5)
        self.assertTrue(np.array_equal(fast[:LEAD], pcm[:LEAD]))
        self.assertTrue(np.array_equal(fast[-tempo.TRAIL:], pcm[end:end + tempo.TRAIL]))
        self.assertAlmostEqual(len(fast) - LEAD - tempo.TRAIL, len(speech) / 1.5, delta=320)

    def test_stretch_is_repeatable(self):
        pcm = np.random.default_rng(1).integers(-9000, 9000, 16000).astype(np.int16)
        first = tempo.stretch(pcm, 1.4)
        for _ in range(4):
            self.assertTrue(np.array_equal(tempo.stretch(pcm, 1.4), first))


if __name__ == "__main__":
    unittest.main()
