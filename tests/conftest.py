from __future__ import annotations

import os
import sys
from pathlib import Path
from types import ModuleType

# Before Kivy is imported: it reads these when it is.
# - Its settings and logs stay in this checkout, not in the user's own.
# - The window of the tests is not shown.
os.environ.setdefault(
    'KIVY_HOME', str(Path(__file__).resolve().parent.parent / '.kivy'))
os.environ.setdefault('KIVY_NO_ARGS', '1')
os.environ.setdefault('KCFG_GRAPHICS_WINDOW_STATE', 'hidden')

# On a phone the tests run in a test app that no project made for the
# wheels: what such a project puts into an app is stood in for here, the
# same way as in the tests of kivy-vk.


def open_wheel_frameworks() -> None:
    # iOS: nothing took the frameworks of kivy-vk's .frameworks into the
    # app's Frameworks, where the extensions linked against them look.
    # Opened from where the wheel put them, so that they are open already.
    import ctypes
    from importlib.util import find_spec

    spec = find_spec('kivy_vk')
    if spec is None or spec.origin is None:
        return
    frameworks = Path(spec.origin).parent.parent / '.frameworks'
    simulator = sys.implementation._multiarch.endswith('simulator')
    for framework in frameworks.glob('*.xcframework/*/*.framework'):
        if framework.parent.name.endswith('-simulator') == simulator:
            ctypes.CDLL(str(framework / framework.stem))


def ios_module() -> ModuleType:
    # The module named ios that Kivy's metrics ask on iOS.
    module = ModuleType('ios')

    def get_scale() -> float:
        from kivy.core.window import Window
        return Window._win.get_window_pixel_density()

    def get_dpi() -> float:
        return 163. * get_scale()

    module.get_scale = get_scale
    module.get_dpi = get_dpi
    return module


def jnius_module() -> ModuleType:
    # The module named jnius that Kivy's metrics ask on Android, for what
    # the app's Java says of the display: one pixel a point.
    module = ModuleType('jnius')

    class DisplayMetrics:
        scaledDensity: float = 1.

    class Hardware:
        metrics: DisplayMetrics = DisplayMetrics()

        @staticmethod
        def getDPI() -> float:
            return 160.

    class Configuration:
        fontScale: float = 1.

    class Resources:
        def getConfiguration(self) -> Configuration:
            return Configuration()

    class Activity:
        def getResources(self) -> Resources:
            return Resources()

    class PythonActivity:
        mActivity: Activity = Activity()

    classes: dict[str, type] = {
        'org.renpy.android.Hardware': Hardware,
        'org.kivy.android.PythonActivity': PythonActivity,
    }

    def autoclass(name: str) -> type:
        return classes[name]

    module.autoclass = autoclass
    return module


# What the launcher of an app for a phone says: Kivy knows from it what it
# runs on.
if sys.platform in ('ios', 'android'):
    os.environ.setdefault('KIVY_BUILD', sys.platform)
if sys.platform == 'ios':
    open_wheel_frameworks()
    sys.modules.setdefault('ios', ios_module())
if sys.platform == 'android':
    sys.modules.setdefault('jnius', jnius_module())

# Before anything else of Kivy: it hands Kivy the window, the text, the
# images and the clock.
import kivy_vk  # noqa: E402, F401
