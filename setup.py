# What a wheel of kivy-vk-skia is built of. What the project is, is in
# pyproject.toml.
#
# - ``skia``: skia-python's module, built by skia-python's own setup.py
#   from the ``skia-python`` folder, which is this project's own copy of
#   it: of https://github.com/NucleantUI/skia-python at 7051fa5, its
#   setup.py, its sources, its license and its README, with what Android
#   needs added (a branch of its setup.py, and Android's own font manager
#   in src/skia/Font.cpp, where Linux has fontconfig). It is built against
#   the Skia kivy-vk was built with, which that setup.py is told of in the
#   variables it reads itself: the surface a canvas draws on is that Skia's.
# - ``skia-stubs``: the declarations of that module, written by
#   pybind11-stubgen from the module that was built. It loads the module
#   for that. A build for another machine than the one that builds (arm64
#   on an Intel Mac) has a module that does not load there: it takes the
#   stubs of the build for this machine, which is built first.
# - ``kivy_vk_skia.canvas``: the canvases, in Cython, compiled against the
#   declarations of the Kivy and the kivy-vk that are installed where
#   this runs.
#
# kivy-vk's Skia is looked up in ``$KIVY_DEPS_ROOT``, else in the
# ``kivy-dependencies`` of the kivy-vk folder pyproject.toml names,
# which is where its ``tools/build_skia_dependencies.py`` puts it.
#
# What differs between platforms is in the ``PLATFORMS`` table and nowhere
# else. A platform without a row is not built yet.
#
# iOS and Android are built from another machine, by cibuildwheel
# (``cibuildwheel --platform ios``): Python then says it is the one that is
# built for.

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from dataclasses import dataclass
from pathlib import Path
from platform import machine

from Cython.Build import cythonize
from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext

ROOT: Path = Path(__file__).resolve().parent

#: The package, from this file's folder: setuptools takes no absolute path.
PACKAGE: str = 'src/kivy_vk_skia'

#: skia-python's module, the folder its setup.py is in, and where what is
#: built of it is kept from one build to the next.
SKIA_MODULE: str = 'skia'
SKIA_PYTHON: Path = ROOT / 'skia-python'
SKIA_PYTHON_BUILT: Path = ROOT / 'build' / 'skia-python'

TOOLS: Path = ROOT / 'tools'


@dataclass(frozen=True, kw_only=True)
class Platform:
    #: What skia-python's own setup.py reads to build against a Skia that
    #: is built already, as it is given when the environment does not have
    #: it: ``{deps}`` is the root of kivy-vk's dependencies, ``{lib}`` the
    #: folder of Skia's libraries in it, ``{arch}`` what is built for.
    skia_python_variables: tuple[tuple[str, str], ...]
    #: What has to be there for that, and Skia's files the module is linked
    #: with (a pattern): one that is newer builds the module again.
    skia_python_needed: tuple[str, ...]
    skia_python_linked: str
    #: The folder of Skia's libraries, under the dependencies' ``dist``, as
    #: kivy-vk's own setup.py names it. ``{arch}`` is what Python's
    #: platform ends with (``ios-13.0-arm64-iphonesimulator``,
    #: ``android-24-arm64_v8a``), by ``lib_archs`` where the folder is named
    #: otherwise.
    lib_dir: str = 'lib'
    lib_archs: tuple[tuple[str, str], ...] = ()
    #: What the link of skia-python's module is given on top of its own.
    skia_python_link_args: tuple[str, ...] = ()
    #: The oldest system a build is for, whatever starts the build: the
    #: version, the compiler and linker argument that names it (``{}`` is
    #: the version), and the variable of the environment a wheel's tag is
    #: made from. None where a platform has no such thing; no argument
    #: where the compiler takes the version from the variable.
    oldest_system: str | None
    oldest_system_arg: str | None
    oldest_system_variable: str | None
    #: Whether the Python that builds can load what it builds. Not where a
    #: platform is only built for from another machine.
    loads_where_built: bool = True
    #: What ``sysconfig.get_platform()`` ends with when a build is for
    #: every machine of the platform at once: each of them loads it.
    every_machine: tuple[str, ...] = ()


#: By ``sys.platform``.
PLATFORMS: dict[str, Platform] = {
    'darwin': Platform(
        skia_python_variables=(
            ('SKIA_XCFRAMEWORK', '{deps}/dist/Skia.xcframework'),
            ('SKIA_SOURCE', '{deps}/build/skia/src'),
        ),
        skia_python_needed=(
            '{deps}/dist/Skia.xcframework',
            '{lib}/libskia.a',
            '{deps}/build/skia/src/include/core/SkCanvas.h',
        ),
        skia_python_linked='{lib}/*.a',
        # Skia's own oldest macOS, which kivy-vk and skia-python are
        # built for as well. The argument is needed beside the variable: a
        # Python can have an older one in its own compiler flags.
        oldest_system='11.0',
        oldest_system_arg='-mmacosx-version-min={}',
        oldest_system_variable='MACOSX_DEPLOYMENT_TARGET',
        every_machine=('universal2',),
    ),
    'ios': Platform(
        # The same two as on macOS: skia-python's setup.py takes the
        # devices' or the simulator's part of the xcframework by itself.
        skia_python_variables=(
            ('SKIA_XCFRAMEWORK', '{deps}/dist/Skia.xcframework'),
            ('SKIA_SOURCE', '{deps}/build/skia/src'),
        ),
        skia_python_needed=(
            '{deps}/dist/Skia.xcframework',
            '{lib}/libskia.a',
            '{deps}/build/skia/src/include/core/SkCanvas.h',
        ),
        skia_python_linked='{lib}/*.a',
        # By SDK: iphoneos or iphonesimulator.
        lib_dir='lib/{arch}',
        # kivy-vk's own oldest iOS, and the one of Python's wheels.
        oldest_system='13.0',
        oldest_system_arg=None,
        oldest_system_variable='IPHONEOS_DEPLOYMENT_TARGET',
        loads_where_built=False,
    ),
    'android': Platform(
        # Skia's sources, and the folder it was built in: its libraries and
        # the headers the build wrote.
        skia_python_variables=(
            ('SKIA_PATH', '{deps}/build/skia/src'),
            ('SKIA_OUT_PATH', '{deps}/build/skia/src/out/android-{arch}'),
        ),
        skia_python_needed=(
            '{deps}/build/skia/src/out/android-{arch}/libskia.a',
            '{deps}/build/skia/src/include/core/SkCanvas.h',
        ),
        skia_python_linked='{deps}/build/skia/src/out/android-{arch}/*.a',
        # By ABI, as Android's own tools name the folders.
        lib_dir='libs/{arch}',
        lib_archs=(('arm64_v8a', 'arm64-v8a'),),
        # The C++ library inside the module, as in kivy-vk's extensions:
        # the wheel then needs none of an app.
        skia_python_link_args=('-static-libstdc++',),
        # Python's own oldest Android, as its API level.
        oldest_system='24',
        oldest_system_arg=None,
        oldest_system_variable='ANDROID_API_LEVEL',
        loads_where_built=False,
    ),
}


def platform_row() -> Platform:
    platform = PLATFORMS.get(sys.platform)
    if platform is None:
        raise SystemExit(
            'kivy-vk-skia: no row for {} in PLATFORMS of setup.py'.format(
                sys.platform))
    return platform


def package_folder(name: str, missing: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit(
            'kivy-vk-skia is built against an installed {}, and none is '
            'installed here. {}'.format(name, missing))
    return Path(spec.submodule_search_locations[0])


def kivy_includes(kivy: Path) -> list[str]:
    # The same folders as kivy.get_includes().
    return [
        str(kivy / 'graphics'), str(kivy / 'tools' / 'gles_compat'),
        str(kivy / 'include')]


def dependencies_root() -> Path:
    # Where kivy-vk's dependencies were built: the variable, else the
    # kivy-vk folder this project is told of.
    named = os.environ.get('KIVY_DEPS_ROOT')
    if named:
        return Path(named).resolve()
    with open(ROOT / 'pyproject.toml', 'rb') as file:
        project = tomllib.load(file)
    source = project.get('tool', {}).get('uv', {}).get('sources', {}).get(
        'kivy-vk', {})
    path = source.get('path')
    if path is None:
        raise SystemExit(
            'kivy-vk-skia: set KIVY_DEPS_ROOT to the kivy-dependencies '
            'folder kivy-vk was built with: skia-python is built '
            'against the Skia in it.')
    return (ROOT / path / 'kivy-dependencies').resolve()


def built_arch() -> str:
    # What Python's platform ends with: what is built for.
    return sysconfig.get_platform().rsplit('-', 1)[-1]


def placed(platform: Platform, path: str, deps: str) -> str:
    # A path of the table, with the dependencies' root and the folder of
    # Skia's libraries for what is built in it.
    arch = built_arch()
    arch = dict(platform.lib_archs).get(arch, arch)
    lib = '{}/dist/{}'.format(deps, platform.lib_dir.format(arch=arch))
    return path.format(deps=deps, lib=lib, arch=arch)


def version(text: str) -> tuple[int, ...]:
    # '11.0' as (11, 0). () for what is no version.
    try:
        return tuple(int(part) for part in text.split('.'))
    except ValueError:
        return ()


def build_for_oldest_system(
        platform: Platform, built: list[Extension]) -> None:
    # Every extension for the platform's oldest system, or for a newer one
    # when the environment asks for that.
    oldest = platform.oldest_system
    argument = platform.oldest_system_arg
    variable = platform.oldest_system_variable
    if oldest is None or variable is None:
        return
    asked = os.environ.get(variable, '')
    if version(asked) > version(oldest):
        oldest = asked
    if argument is not None:
        for extension in built:
            extension.extra_compile_args.append(argument.format(oldest))
            extension.extra_link_args.append(argument.format(oldest))
    # What setuptools tags the wheel with, and skia-python's build too;
    # what the compiler of a platform that is built for from another
    # machine reads.
    os.environ[variable] = oldest


def newest(files: list[Path]) -> float:
    return max(
        (path.stat().st_mtime for path in files if path.is_file()),
        default=0.)


def skia_python_module(platform: Platform) -> Path:
    # skia-python's module, built by its own setup.py where it is: nothing
    # is written into its folder. What is built is kept, and built again
    # when what it is made of is newer.
    deps = str(dependencies_root())
    environment = dict(os.environ)
    for name, value in platform.skia_python_variables:
        environment.setdefault(name, placed(platform, value, deps))
    if not any(
            name in os.environ for name, _ in platform.skia_python_variables):
        needed = [
            placed(platform, path, deps)
            for path in platform.skia_python_needed]
        missing = [path for path in needed if not Path(path).exists()]
        if missing:
            raise SystemExit(
                'kivy-vk-skia: not found:\n    {}\nRun in kivy-vk: uv '
                'run tools/build_skia_dependencies.py\n(it fills '
                'kivy-dependencies; --platform for another one than this '
                'machine\'s), or set KIVY_DEPS_ROOT to where it was '
                'run.'.format('\n    '.join(missing)))

    if platform.skia_python_link_args:
        # setuptools links with what LDFLAGS has.
        environment['LDFLAGS'] = ' '.join(
            [environment.get('LDFLAGS', ''), *platform.skia_python_link_args])

    built = SKIA_PYTHON_BUILT / '{}-{}'.format(
        sysconfig.get_platform(), sys.implementation.cache_tag)
    module = built / 'lib' / (
        SKIA_MODULE + sysconfig.get_config_var('EXT_SUFFIX'))
    linked = Path(placed(platform, platform.skia_python_linked, deps))
    made_of = [SKIA_PYTHON / 'setup.py', TOOLS / 'build_skia_python.py']
    made_of += sorted((SKIA_PYTHON / 'src' / 'skia').iterdir())
    made_of += sorted(linked.parent.glob(linked.name))
    command = [
        sys.executable, str(TOOLS / 'build_skia_python.py'), 'build_ext',
        '--build-lib', str(built / 'lib'),
        '--build-temp', str(built / 'temp')]
    if module.is_file() and module.stat().st_mtime < newest(made_of):
        command.append('--force')
    subprocess.run(command, cwd=SKIA_PYTHON, env=environment, check=True)
    if not module.is_file():
        raise SystemExit(
            'kivy-vk-skia: skia-python built no {}'.format(module.name))
    return module


def loads_here(platform: Platform) -> bool:
    # Whether the Python that builds loads what it builds. It does not when
    # the build is for another machine than the one it runs on, as
    # cibuildwheel builds for arm64 on an Intel Mac, or for another
    # platform. sysconfig names what is built for, at the end.
    if not platform.loads_where_built:
        return False
    return built_arch() in (machine(), *platform.every_machine)


def stubs_of_this_machine() -> Path:
    # The stubs say the same for every machine. Where the module does not
    # load, the ones of the build for this machine are taken, of the same
    # Python, when they are not older than what the module is made of.
    tool = TOOLS / 'write_skia_stubs.py'
    made_of = [SKIA_PYTHON / 'setup.py', tool]
    made_of += sorted((SKIA_PYTHON / 'src' / 'skia').iterdir())
    found = [
        written for written in SKIA_PYTHON_BUILT.glob(
            '*-{}/stubs/{}-stubs/__init__.pyi'.format(
                sys.implementation.cache_tag, SKIA_MODULE))
        if written.stat().st_mtime >= newest(made_of)]
    if not found:
        raise SystemExit(
            'kivy-vk-skia: the stubs of {} are written from a module that '
            'loads on this machine, and one built for {} does not. Build '
            'for this machine first, here and with the same Python: its '
            'stubs are taken.'.format(SKIA_MODULE, sysconfig.get_platform()))
    return max(found, key=lambda written: written.stat().st_mtime).parent


def skia_python_stubs(platform: Platform, module: Path) -> Path:
    # The declarations of the module that was built, kept beside it.
    if not loads_here(platform):
        return stubs_of_this_machine()
    stubs = module.parent.parent / 'stubs'
    written = stubs / (SKIA_MODULE + '-stubs') / '__init__.pyi'
    tool = TOOLS / 'write_skia_stubs.py'
    if not written.is_file() or \
            written.stat().st_mtime < newest([module, tool]):
        subprocess.run([
            sys.executable, str(tool), SKIA_MODULE, str(module.parent),
            str(stubs)], check=True)
    return written.parent


def extensions() -> list[Extension]:
    platform = platform_row()
    kivy = package_folder(
        'kivy', 'Its wheel is taken from ./wheelhouse.')
    kivy_vk = package_folder(
        'kivy_vk', 'It is a requirement of the build.')
    built = cythonize(
        [
            # It has the types of kivy-vk's instruction and links
            # nothing: skia-python is reached as the module it is.
            Extension(
                'kivy_vk_skia.canvas',
                ['{}/canvas.pyx'.format(PACKAGE)],
                include_dirs=kivy_includes(kivy) + [
                    str(kivy_vk / 'vkgl' / 'include')],
            ),
        ],
        # Kivy's .pxi files, and where kivy-vk's declarations are.
        include_path=kivy_includes(kivy) + [str(kivy_vk.parent)],
        # As Kivy compiles its own files.
        compiler_directives={
            'c_string_encoding': 'utf-8',
            'language_level': 3,
        })
    build_for_oldest_system(platform, built)
    # No file of it is compiled here: BuildWithSkiaPython puts it there.
    built.append(Extension(SKIA_MODULE, []))
    return built


class BuildWithSkiaPython(build_ext):
    def build_extension(self, ext: Extension) -> None:
        if ext.name != SKIA_MODULE:
            super().build_extension(ext)
            return
        platform = platform_row()
        module = skia_python_module(platform)
        placed = Path(self.get_ext_fullpath(ext.name))
        placed.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(module, placed)

        # Its stubs beside it. `uv sync` builds for the source tree without
        # --inplace: setuptools says so with editable_mode.
        in_tree = bool(self.inplace or self.editable_mode)
        beside = ROOT / 'src' if in_tree else Path(self.build_lib)
        stubs = skia_python_stubs(platform, module)
        shutil.rmtree(beside / stubs.name, ignore_errors=True)
        shutil.copytree(stubs, beside / stubs.name)


setup(ext_modules=extensions(), cmdclass={'build_ext': BuildWithSkiaPython})
