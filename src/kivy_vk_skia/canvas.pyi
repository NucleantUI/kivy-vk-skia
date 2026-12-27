"""
The canvases of skia-python
===========================

:class:`SkiaPyCanvas` is kivy-vulkan's
:class:`~kivy_vulkan.graphics.skia_instructions.SkiaSurfaceInstruction` with
its surface taken by skia-python: it keeps a ``skia.Canvas``, and what is
drawn is drawn on that, with everything skia-python has.
:class:`SkiaTimelineCanvas` is one that is also called at each frame.

In Cython the classes are inherited from ``canvas.pxd``.

Main thread only.
"""

import skia

from kivy_vulkan.graphics.skia_instructions import SkiaSurfaceInstruction
from kivy_vulkan.graphics.vk_instructions import Rect

__all__ = ('SkiaPyCanvas', 'SkiaTimelineCanvas')


class SkiaPyCanvas(SkiaSurfaceInstruction):
    """An instruction that shows what skia-python draws.

    It goes into a canvas of Kivy's like any instruction, and is placed by
    its ``rect``, in the coordinates the instructions around it draw in. A
    class of one's own sets up what it draws in ``on_first_draw()``, which
    is called when the instruction is about to be shown, and keeps what it
    draws with::

        class Player(SkiaPyCanvas):
            def __init__(self, colour: int, **kwargs: object) -> None:
                super().__init__(**kwargs)
                self.paint: skia.Paint = skia.Paint(
                    Color=colour, AntiAlias=True)
                self.health: float = 1.

            def on_first_draw(self) -> None:
                self.draw()

            def draw(self) -> None:
                canvas = self.canvas
                canvas.clear(skia.ColorTRANSPARENT)
                canvas.drawCircle(32, 32, 30 * self.health, self.paint)

    Nothing is called after that. When what it shows changes, whoever sees
    the change draws on :attr:`canvas` and calls ``ask_update()``, and the
    picture is shown at the next frame::

        player.health = .5
        player.draw()
        player.ask_update()

    The canvas is as many pixels as the rectangle takes up on the screen
    (``surface_size``), with (0, 0) at its top left and y growing
    downwards, as Skia counts. What is drawn stays until it is drawn over:
    the picture is laid over what is under it, and shows that where the
    canvas is transparent.

    :attr:`surface` and :attr:`canvas` are made once for each surface and
    kept. When the rectangle takes up another number of pixels there is
    another surface, which is empty: they are other ones then, and
    ``on_first_draw()`` is called for it. The ones before are not drawn on
    any more.

    Nothing that draws calls ``flush()`` or reads the surface back: what
    was drawn goes to the device when Kivy draws the frame.

    Everything of
    :class:`~kivy_vulkan.graphics.skia_instructions.SkiaSurfaceInstruction`
    holds: ``rect``, ``on_first_draw()``, ``ask_update()``,
    ``surface_size``, ``opacity`` and the post shaders.

    :Parameters:
        `rect`: tuple, defaults to None
            (x, y, width, height), or None for all of what the instruction
            is drawn into. With None there is no canvas before the
            instruction is drawn the first time.
    """

    def __init__(
        self, *, rect: Rect | None = None, **kwargs: object
    ) -> None: ...

    @property
    def surface(self) -> skia.Surface | None:
        """skia-python's surface of the instruction. None while there is
        none yet."""

    @property
    def canvas(self) -> skia.Canvas | None:
        """The canvas of :attr:`surface`, which is drawn on. None while
        there is none yet."""

    def on_surface(self, surface: object) -> None:
        """Takes the surface out of the capsule kivy-vulkan hands over and
        keeps skia-python's objects of it. Not to be overridden without
        calling it."""


class SkiaTimelineCanvas(SkiaPyCanvas):
    """A :class:`SkiaPyCanvas` that is also called at each frame, for what
    moves by itself::

        class Spinner(SkiaTimelineCanvas):
            def __init__(self, **kwargs: object) -> None:
                super().__init__(**kwargs)
                self.angle: float = 0.
                self.paint: skia.Paint = skia.Paint(Color=skia.ColorRED)

            def on_update(self, dt: float) -> None:
                self.angle += 90. * dt
                canvas = self.canvas
                canvas.clear(skia.ColorTRANSPARENT)
                canvas.save()
                canvas.rotate(self.angle, 32, 32)
                canvas.drawRect(skia.Rect.MakeXYWH(16, 16, 32, 32), self.paint)
                canvas.restore()

    It schedules nothing on the Clock and asks for no update: all the
    timeline canvases that are shown share one event of Kivy's ``Clock``,
    at the rate the Clock runs at. One that is no longer drawn is left out
    of it until it is drawn again, and the event is gone with the last.
    """

    def on_update(self, dt: float) -> None:
        """Called at each frame while the canvas is shown, with the seconds
        since the frame before; what is drawn here is shown in that frame.
        To be overridden; as it is, nothing is drawn.

        It is not called before ``on_first_draw()``, nor after the canvas
        is taken out of what is drawn."""
