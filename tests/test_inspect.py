import unittest

from pmusic.compiler import compile_text
from pmusic.inspect_score import describe


class InspectTests(unittest.TestCase):
    def test_source_names_positions_and_warnings(self) -> None:
        source = """// a short pattern is still measured in 16-row bars
tempo 93
rows 4
voice bell triangle 80
voice mute saw 0
pattern intro
  bell Db4 . F4?0 - // flat and zero chance
  mute C3 . . .
end
pattern lost
  bell A4 . . .
end
play intro
"""
        info = describe(compile_text(source), source)
        self.assertEqual(info["voices"], ["bell", "mute"])
        self.assertEqual(info["patterns"], ["intro", "lost"])
        self.assertEqual(info["order"], [[0, 0]])
        self.assertEqual(info["notes"][0], {
            "pattern": "intro", "voice": "bell", "row": 1, "midi": 61,
            "probability": 100, "line": 7,
        })
        warnings = {(item["code"], item["pattern"], item["voice"], item["row"]): item
                    for item in info["warnings"]}
        self.assertEqual(warnings[("zero-probability", "intro", "bell", 3)]["bar"], 1)
        self.assertEqual(warnings[("silent-attack", "intro", "mute", 1)]["line"], 8)
        self.assertIsNone(warnings[("unreachable-pattern", "lost", None, None)]["bar"])

    def test_short_patterns_share_the_same_first_bar(self) -> None:
        source = """rows 4
voice lead pulse 70
pattern A
  lead C4
end
pattern B
  lead D4?0
end
pattern C
  lead E4
end
pattern D
  lead F4
end
play A B C D
"""
        info = describe(compile_text(source), source)
        notes = info["notes"]
        self.assertEqual([note["line"] for note in notes], [4, 7, 10, 13])
        self.assertEqual([note["row"] for note in notes], [1, 1, 1, 1])
        warning = next(item for item in info["warnings"] if item["code"] == "zero-probability")
        self.assertEqual((warning["pattern"], warning["bar"]), ("B", 1))

    def test_binary_gets_stable_names_and_sfx_only_artifact(self) -> None:
        data = compile_text("""sfx ping triangle 70 1 20
Db5 . -
end
""")
        info = describe(data)
        self.assertEqual(info["voices"], ["v1"])
        self.assertEqual(info["patterns"], ["p1"])
        self.assertEqual(info["sfx"], ["ping"])
        self.assertEqual(info["notes"], [])

    def test_rejects_mismatched_source_and_truncated_binary(self) -> None:
        data = compile_text("voice lead saw 50\npattern A\nlead C4\nend")
        with self.assertRaisesRegex(ValueError, "source does not compile"):
            describe(data, "voice lead saw 50\npattern A\nlead D4\nend")
        with self.assertRaisesRegex(ValueError, "truncated"):
            describe(data[:12])


if __name__ == "__main__":
    unittest.main()
