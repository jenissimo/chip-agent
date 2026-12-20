"""PCM captured through the former adapters at ymfm 7c14828549bcfc0fde5347aa32518eb25386d68b."""
import hashlib
from pathlib import Path
import sys
import unittest

from fm_parity import ROOT, compile_probe, render, traces


class RegisterParity(unittest.TestCase):
    def test_reference_pcm(self):
        fixture = Path(__file__).with_name("fm_vectors.sha256")
        expected = dict(line.split() for line in fixture.read_text().splitlines())
        exe = compile_probe(ROOT, "candidate")
        for model, name, writes in traces():
            with self.subTest(model=model, feature=name):
                samples = render(exe, model, writes)
                if sys.byteorder != "little":
                    samples.byteswap()
                self.assertEqual(hashlib.sha256(samples).hexdigest(), expected.pop(f"{model}:{name}"))
        self.assertFalse(expected)
