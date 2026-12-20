"""Build the independent C players and optional C++ chip modules."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def compile_c(sources, output, exports=(), *, defines=(), includes=()):
    _compile(sources, output, exports, defines, includes, False)


def compile_cpp(sources, output, exports=(), *, defines=(), includes=()):
    _compile(sources, output, exports, defines, includes, True)


def _compile(sources, output, exports, defines, includes, cpp):
    output.parent.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    clang_name = "clang++" if cpp else "clang"
    cc = os.environ.get("CXX" if cpp else "CC") or shutil.which("c++" if cpp else "cc") or shutil.which(clang_name)
    if not cc and windows:
        clang = Path(f"C:/Program Files/LLVM/bin/{clang_name}.exe")
        cc = str(clang) if clang.is_file() else shutil.which("cl")
    if not cc:
        raise FileNotFoundError("Set CC/CXX or use a Visual Studio Developer shell")
    names = ["/EXPORT:pm_" + name for name in exports]
    options = ["-D" + value for value in defines] + ["-I" + str(path) for path in includes]
    if Path(cc).stem.lower() == "cl":
        flags = ["/LD"] if exports else []
        std = ["/std:c++17", "/EHsc", "/TP"] if cpp else ["/std:c11"]
        cmd = [cc, "/nologo", *std, "/O2", "/W4", *flags, *options, *sources, "/Fe:" + str(output)]
        if exports:
            cmd += ["/link", *names]
    else:
        flags = ["-shared"] if exports else []
        if exports and not windows:
            flags.append("-fPIC")
        link = ["-Wl," + n for n in names] if windows else ["-lm"]
        std = ["-std=c++17", "-x", "c++", "-Wno-unused-parameter"] if cpp else ["-std=c99"]
        cmd = [cc, "-O2", "-Wall", "-Wextra", *std, *flags, *options, *sources, *link, "-o", output]
    subprocess.run(cmd, cwd=output.parent, check=True, stdout=sys.stderr)
