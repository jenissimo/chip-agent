"""Black-box replay, game-event timing, isolation, and scene persistence."""
from array import array
from copy import copy
import unittest

from pmusic.host import ROOT
from pmusic.scenario import Scene, Project
from pmusic.scenario.cli import branch


class ScenarioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = Project(ROOT / "examples/fortress/game.json")

    def test_replay_and_game_clock(self):
        a, b = Scene(self.p), Scene(self.p)
        mix = b"".join(a.chunks(block=127))
        self.assertEqual(mix, b"".join(b.chunks(block=4096)))
        self.assertEqual(len(mix), self.p.frames*4)
        self.assertEqual(a.transitions, b.transitions)
        self.assertEqual(a.transitions, [(0, "watch"), (96000, "alert"), (192000, "battle"),
                                         (384000, "alert"), (480000, "watch"), (600000, "alert"),
                                         (696000, "battle"), (888000, "victory")])
        self.assertFalse(any(mix[4*528000:4*552000]))
        self.assertEqual(a.rejected, [(205000, "play", "strike", 89, -33)])
        self.assertEqual(a.lib.pm_dir_frame(a.music), self.p.frames-24000)
        self.assertEqual(a.lib.pm_fx_frame(a.effects), self.p.frames-24000)
        self.assertFalse(any(mix[-128:]))
        self.assertLess(max(map(abs, array("h", mix))), 30000)

    def test_snapshot_in_fade_delay_loop_pause_and_release(self):
        a = Scene(self.p)
        for at in (42000, 96029, 104303, 168400, 192017, 204645, 530000, 888041):
            for _ in a.chunks(at - a.frame, block=193):
                pass
            image = a.snapshot()
            b = Scene.restore(self.p, image)
            self.assertEqual(a.snapshot(), b.snapshot())
            self.assertEqual(b"".join(a.chunks(4101, 113)), b"".join(b.chunks(4101, 1024)))
            self.assertEqual(a.snapshot(), b.snapshot())
        with self.assertRaises(ValueError):
            Scene.restore(self.p, image[:-1])
        different = copy(self.p)
        different.id ^= 1
        with self.assertRaises(ValueError):
            Scene.restore(different, image)

    def test_music_rng_independent_of_game_effects(self):
        clean = copy(self.p)
        clean.events = tuple(e for e in self.p.events if e[1] not in ("play", "stop"))
        self.assertEqual(b"".join(Scene(clean).chunks()), b"".join(Scene(self.p, effects=0).chunks()))
        one = Scene(self.p, music=0, effects=1)
        audio = b"".join(one.chunks(251000))
        self.assertFalse(any(audio[:204400*4]))
        self.assertTrue(any(audio[204400*4:]))
        self.assertNotEqual(audio[::4], audio[2::4])

    def test_paths(self):
        paths, missing = self.p.paths()
        self.assertEqual(missing, [])
        self.assertEqual(len(paths), 5)
        for path in paths.values():
            demo, expected = branch(self.p, path)
            scene = Scene(demo)
            for _ in scene.chunks():
                pass
            self.assertEqual([name for _, name in scene.transitions][:len(expected)], expected)
        isolated = copy(self.p)
        isolated.edges = self.p.edges[:-1]
        self.assertEqual(isolated.paths()[1], ["victory"])

    def test_capture_live_over_replay(self):
        import json
        a = Scene(self.p, record=True)
        pcm = b"".join(a.chunks(36000))
        with self.assertRaises(ValueError):
            a.command("set", "danger", 2**32 + 1)
        self.assertTrue(a.command("play", "strike", 85, 12))
        pcm += b"".join(a.chunks(80000))
        replay = json.loads(self.p.replay_json(a.recording, a.frame))
        b = copy(self.p)
        b.frames = replay["frames"]
        b.events = b.validate(replay["events"])
        self.assertEqual(pcm, b"".join(Scene(b).chunks(block=107)))

    def test_inputs(self):
        for log in ([[0,"set","danger",101]], [[2,"pause"],[1,"resume"]], [[1,"play","march",75,-110]],
                    [[1,"stop","missing"]], [[0,"other"]]):
            with self.assertRaises(ValueError):
                self.p.validate(log)

    def test_hysteresis_replay(self):
        p = copy(self.p)
        p.events = p.validate([[0, "set", "danger", 41]] +
                              [[i*500, "set", "danger", 39 + (i&1)] for i in range(1, 500)])
        scene = Scene(p)
        for _ in scene.chunks(300000):
            pass
        self.assertEqual(scene.transitions, [(0,"watch"), (96000,"alert")])
