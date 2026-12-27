"""
kivy-vk-skia
============

skia-python in Kivy on Vulkan. kivy-vulkan has an instruction that is shown
as a picture drawn on a surface of Skia's, and hands that surface over;
here skia-python takes it, and the picture is drawn with skia-python's own
calls::

    import kivy_vulkan  # before anything of Kivy that opens the window
    import skia
    from kivy.uix.widget import Widget
    from kivy_vk_skia import SkiaPyCanvas


    class DotPicture(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            width, height = self.surface_size
            self.canvas.drawCircle(
                width / 2, height / 2, min(width, height) / 2,
                skia.Paint(Color=skia.ColorRED, AntiAlias=True))


    class Dot(Widget):
        def __init__(self, **kwargs: object) -> None:
            super().__init__(**kwargs)
            with self.canvas:
                self.picture: DotPicture = DotPicture(
                    rect=(*self.pos, *self.size))
            self.bind(pos=self.place, size=self.place)

        def place(self, *largs: object) -> None:
            self.picture.rect = (*self.pos, *self.size)

The ``skia`` module is in this package: it is skia-python as it is, built
against kivy-vulkan's own Skia, which the surface is of. It takes the place
of the skia-python of PyPI; the two are not installed together.
"""

from kivy_vk_skia.canvas import SkiaPyCanvas as SkiaPyCanvas
from kivy_vk_skia.canvas import SkiaTimelineCanvas as SkiaTimelineCanvas

__all__ = ('SkiaPyCanvas', 'SkiaTimelineCanvas')
