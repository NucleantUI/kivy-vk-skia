# Runs skia-python's own setup.py, as it is, from the folder it is in:
#
#     python build_skia_python.py build_ext --build-lib ... --build-temp ...
#
# The one thing added is that the files of its extension are compiled side
# by side: setuptools compiles them one after the other, which takes
# minutes for skia-python. Nothing of skia-python is changed for that; its
# setup.py asks for the same from numpy.distutils where that still exists.

from __future__ import annotations

import os
import runpy
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from setuptools import Distribution  # noqa: F401 - brings its distutils in

from distutils.ccompiler import CCompiler  # noqa: E402


def compile_side_by_side() -> None:
    compile_files = CCompiler.compile

    def side_by_side(
            self: CCompiler, sources: list[str], *args: Any,
            **kwargs: Any) -> list[str]:
        def compile_one(source: str) -> list[str]:
            return compile_files(self, [source], *args, **kwargs)

        if len(sources) < 2:
            return compile_files(self, sources, *args, **kwargs)
        with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
            # In the order of the sources, as compile() gives them.
            return [
                built for objects in pool.map(compile_one, sources)
                for built in objects]

    CCompiler.compile = side_by_side


def main() -> None:
    compile_side_by_side()
    sys.argv = ['setup.py', *sys.argv[1:]]
    runpy.run_path('setup.py', run_name='__main__')


if __name__ == '__main__':
    main()
