import ctypes as c
import unittest
from pmusic.host import ROOT, LIB
from pmusic.compiler import compile_text
from pmusic.toolchain import compile_c


class Snapshots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = LIB.with_stem("pm_snapshot")
        compile_c([ROOT / "native/pm.c", ROOT / "native/pm_state.c"], path,
                  exports=("init", "size", "sfx", "stop_sfx", "render", "state_save", "state_load"))
        lib = cls.lib = c.CDLL(str(path))
        ptr, size = c.c_void_p, c.c_size_t
        lib.pm_size.restype = size
        lib.pm_init.argtypes = [ptr, ptr, size, c.c_uint32, c.c_uint32]
        lib.pm_render.argtypes = [ptr, ptr, c.c_uint32]
        lib.pm_render.restype = lib.pm_stop_sfx.restype = None
        lib.pm_sfx.argtypes = [ptr, c.c_char_p]
        lib.pm_stop_sfx.argtypes = [ptr]
        lib.pm_state_save.argtypes = lib.pm_state_load.argtypes = [ptr, ptr, size]
        lib.pm_state_save.restype = size

    def test_relocated_resources(self):
        lib = self.lib
        for example, fx in (("glass", b"pearl"), ("lanterns", b"coin")):
            data = compile_text((ROOT / "examples" / (example + ".pm")).read_text(encoding="utf8"))
            a, b = (c.create_string_buffer(lib.pm_size()) for _ in range(2))
            other = c.create_string_buffer(data)
            self.assertTrue(lib.pm_init(a, data, len(data), 44100, 41))
            self.assertTrue(lib.pm_init(b, other, len(data), 44100, 97))
            size = lib.pm_state_save(a, None, 0)
            image = c.create_string_buffer(size)
            self.assertFalse(lib.pm_state_save(a, image, size-1))
            def take(state, frames):
                block = c.create_string_buffer(frames*4)
                lib.pm_render(state, block, frames)
                return block.raw

            take(a, 112237)
            self.assertTrue(lib.pm_sfx(a, fx))
            take(a, 503)
            for stop in (False, True):
                if stop:
                    lib.pm_stop_sfx(a)
                    take(a, 97)
                self.assertEqual(lib.pm_state_save(a, image, size), size)
                self.assertTrue(lib.pm_state_load(b, image, size))
                before = b.raw
                for i in range(size):
                    bad = bytearray(image.raw)
                    bad[i] ^= 1
                    self.assertFalse(lib.pm_state_load(b, bytes(bad), size))
                self.assertEqual(b.raw, before)
                self.assertEqual(take(a, 433), take(b, 433))
            self.assertEqual(take(a, 330003), take(b, 330003))
            other[4] = bytes([data[4]+1])
            self.assertFalse(lib.pm_state_load(b, image, size))
