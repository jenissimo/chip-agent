"""Optional out-of-process SID envelope comparison. Neither binary links the other."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from pmusic.toolchain import compile_c, compile_cpp

folder = root / "build"
src = folder / "reference-residfp/src"
template = (src / "siddefs-fp.h.in").read_text()
for macro, value in dict(RESIDFP_BRANCH_HINTS=0, HAVE_BUILTIN_EXPECT=0, RESIDFP_INLINE="inline",
                         RESIDFP_INLINING=1, PACKAGE_VERSION="test").items():
    template = template.replace(f"@{macro}@", str(value))
(folder / "siddefs-fp.h").write_text(template)
ref = folder / "env_ref.cpp"
ref.write_text("""
#include "EnvelopeGenerator.h"
#include <cstdio>
int main() {
    reSIDfp::EnvelopeGenerator env;
    env.reset();
    for (int i = 0; i < 200000; ++i) env.clock();
    env.writeATTACK_DECAY(0x24);
    env.writeSUSTAIN_RELEASE(0x84);
    env.writeCONTROL_REG(1);
    for (int i = 1; i <= 150000; ++i) {
        if (i == 60001) env.writeCONTROL_REG(0);
        env.clock();
        if (i % 100 == 0) printf("%u\\n", unsigned(env.readENV()));
    }
}
""")
test = folder / "env_pm.c"
test.write_text("""
#include "sid.h"
#include <stdio.h>
int main(void) {
    SidState s;
    int32_t l, r;
    pm_sid_backend.reset(&s);
    pm_sid_backend.write(&s, 19, 0x24);
    pm_sid_backend.write(&s, 20, 0x84);
    pm_sid_backend.write(&s, 18, 1);
    for (int i = 1; i <= 1500; ++i) {
        if (i == 601) pm_sid_backend.write(&s, 18, 0);
        pm_sid_backend.step(&s, 100, &l, &r);
        printf("%u\\n", (unsigned)pm_sid_read(&s, 28));
    }
}
""")
sid = root / "native/chips/sid"
compile_cpp([ref, src / "EnvelopeGenerator.cpp"], ref.with_suffix(".exe"), includes=[src, folder])
compile_c([test, sid/"sid.c", sid/"sid_filter.c"], test.with_suffix(".exe"), includes=[sid])
def capture(file):
    return list(map(int, subprocess.check_output([file.with_suffix(".exe")]).split()))
a, b = capture(ref), capture(test)
delta = [abs(x-y) for x, y in zip(a, b, strict=True)]
print("ENV3 samples, max error, mean absolute error", len(delta), max(delta), sum(delta)/len(delta))
print("cycles, reference, PM", [(i*100, a[i-1], b[i-1]) for i in (1,80,160,200,300,600,610,700,800,1000,1500)])
assert len(delta) == 1500 and max(delta) <= 1 and sum(delta) < 300
