# kivy_vk_skia: what skia-python draws, shown by Kivy.
#
# The canvas is on a surface of kivy-vk's Skia and what draws on it is
# the skia-python of this package, built against that Skia: every kind of
# thing skia-python makes (paints, paths, shaders, images, fonts,
# paragraphs, an SVG) is drawn here once and looked at.
#
# Everything is drawn into an Fbo of Kivy's, the way a widget's canvas is
# drawn into the window, and the pixels are read back: from the Fbo (rows
# from the bottom, as Kivy counts them) and from the image of the
# instruction (rows from the top, as Skia counts them).

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

import pytest
import skia

import kivy
from kivy.graphics import ClearBuffers, ClearColor, Color, Fbo, Rectangle
from kivy_vk_skia import SkiaPyCanvas, SkiaTimelineCanvas
from kivy_vk.graphics.skia_instructions import SkiaSurfaceInstruction

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from kivy.core.window import WindowBase
    from kivy_vk.graphics.vk_instructions import VkImage

    Pixel = tuple[int, ...]
    Rect = tuple[float, float, float, float]

FONTS: str = os.path.join(kivy.kivy_data_dir, 'fonts')

BLACK: Pixel = (0, 0, 0, 255)
RED: Pixel = (255, 0, 0, 255)
GREEN: Pixel = (0, 255, 0, 255)
BLUE: Pixel = (0, 0, 255, 255)
WHITE: Pixel = (255, 255, 255, 255)
NOTHING: Pixel = (0, 0, 0, 0)

#: For a test that draws one shape after another. Skia draws each from a
#: later vertex of one buffer, and Metal in the iOS simulator of an Intel
#: Mac cannot: MoltenVK refuses the draw, and Skia's drawing is not
#: submitted. A device and the simulator of a Mac with Apple silicon can.
several_shapes = pytest.mark.skipif(
    sys.platform == 'ios'
    and sys.implementation._multiarch == 'x86_64-iphonesimulator',
    reason='the iOS simulator of an Intel Mac draws no shape from a later '
           'vertex of a buffer')


@pytest.fixture(autouse=True)
def window() -> WindowBase:
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    window = EventLoop.window
    if sys.platform == 'android' and not window._win.get_native_handle():
        # A place to draw in comes from the app's Activity, and a test app
        # gives none: one of the tests' own, shown nowhere.
        window._win.test_event('surface', 440, 956)
        for _ in range(10):
            EventLoop.idle()
            window.mainloop()
    return window


def make_fbo(width: int, height: int) -> Fbo:
    fbo = Fbo(size=(width, height))
    with fbo:
        ClearColor(0, 0, 0, 1)
        ClearBuffers()
    return fbo


def at(fbo: Fbo, x: int, y: int) -> Pixel:
    # A pixel of the Fbo, y counted from the bottom as Kivy does.
    fbo.draw()
    start = (y * fbo.size[0] + x) * 4
    return tuple(fbo.pixels[start:start + 4])


def image_at(image: VkImage, x: int, y: int) -> Pixel:
    # A pixel of a VkImage, y counted from the top.
    start = (y * image.width + x) * 4
    return tuple(image.pixels[start:start + 4])


def near(got: Sequence[int], want: Sequence[int], slack: int = 2) -> bool:
    return len(got) == len(want) and all(
        abs(a - b) <= slack for a, b in zip(got, want))


def shown(
        draw: Callable[[skia.Canvas], None], width: int,
        height: int) -> bytes:
    # What `draw` leaves on a SkiaPyCanvas of that size: its pixels, rgba,
    # the top row first.
    fbo = make_fbo(width, height)
    with fbo:
        picture = SkiaPyCanvas(rect=(0, 0, width, height))
    draw(picture.canvas)
    picture.ask_update()
    fbo.draw()
    return picture.image.pixels


def alone(
        draw: Callable[[skia.Canvas], None], width: int,
        height: int) -> bytes:
    # The same drawing by skia-python alone, on a surface of its own.
    surface = skia.Surface(width, height)
    draw(surface.getCanvas())
    return surface.makeImageSnapshot().tobytes()


def differing(first: bytes, second: bytes, slack: int = 96) -> int:
    # How many pixels are another colour in the two pictures. The edges of
    # a shape are not counted: the two are not smoothed the same way.
    return sum(
        1 for index in range(0, len(first), 4)
        if any(abs(first[index + channel] - second[index + channel]) > slack
               for channel in range(4)))


def shapes(canvas: skia.Canvas) -> None:
    # On 64 x 64: a red circle in the top left quarter, a blue rectangle in
    # the top right one and a green triangle over the bottom half.
    canvas.clear(skia.ColorTRANSPARENT)
    paint = skia.Paint(Color=skia.ColorRED, AntiAlias=True)
    canvas.drawCircle(16, 16, 12, paint)
    paint.setColor(skia.ColorBLUE)
    canvas.drawRect(skia.Rect.MakeXYWH(36, 4, 24, 24), paint)
    path = skia.Path()
    path.moveTo(4, 60)
    path.lineTo(32, 36)
    path.lineTo(60, 60)
    path.close()
    paint.setColor(skia.ColorGREEN)
    canvas.drawPath(path, paint)


class Shapes(SkiaPyCanvas):
    # Sets up its drawing when it is about to be shown, and counts the
    # times.

    def __init__(self, *, rect: Rect | None = None) -> None:
        self.first: int = 0
        super().__init__(rect=rect)

    def on_first_draw(self) -> None:
        self.first += 1
        shapes(self.canvas)


def test_they_are_the_instruction_of_kivy_vk() -> None:
    assert issubclass(SkiaPyCanvas, SkiaSurfaceInstruction)
    assert issubclass(SkiaTimelineCanvas, SkiaPyCanvas)


def test_the_canvas_is_skia_pythons_and_is_kept() -> None:
    fbo = make_fbo(64, 64)
    with fbo:
        picture = SkiaPyCanvas(rect=(0, 0, 48, 32))
    # There from the start, and the same ones each time.
    surface, canvas = picture.surface, picture.canvas
    assert isinstance(surface, skia.Surface)
    assert isinstance(canvas, skia.Canvas)
    assert (surface.width(), surface.height()) == (48, 32)
    fbo.draw()
    fbo.ask_update()
    fbo.draw()
    assert picture.surface is surface and picture.canvas is canvas

    # Only moved, they stay; of another size, there are others.
    picture.rect = (8, 8, 48, 32)
    fbo.draw()
    assert picture.surface is surface and picture.canvas is canvas
    picture.rect = (0, 0, 64, 64)
    assert picture.surface is not surface and picture.canvas is not canvas
    assert (picture.surface.width(), picture.surface.height()) == (64, 64)


def test_without_a_rectangle_the_canvas_is_there_once_it_is_drawn() -> None:
    fbo = make_fbo(64, 32)
    with fbo:
        picture = SkiaPyCanvas()
    assert picture.surface is None and picture.canvas is None
    fbo.draw()
    assert isinstance(picture.canvas, skia.Canvas)
    assert picture.surface_size == (64, 32)


@several_shapes
def test_a_class_sets_up_its_drawing_at_the_first_draw() -> None:
    fbo = make_fbo(64, 64)
    with fbo:
        picture = Shapes(rect=(0, 0, 64, 64))
    assert picture.first == 0
    # Skia counts its rows from the top, Kivy from the bottom.
    assert at(fbo, 16, 48) == RED
    assert at(fbo, 48, 48) == BLUE
    assert at(fbo, 32, 10) == GREEN
    assert at(fbo, 32, 31) == BLACK
    assert at(fbo, 2, 2) == BLACK
    assert image_at(picture.image, 16, 16) == RED
    assert image_at(picture.image, 32, 54) == GREEN
    assert image_at(picture.image, 32, 33) == NOTHING
    # Once: not when it is drawn again.
    fbo.ask_update()
    fbo.draw()
    picture.ask_update()
    fbo.draw()
    assert picture.first == 1


@several_shapes
def test_a_class_with_no_rectangle_sets_up_at_the_first_draw_too() -> None:
    fbo = make_fbo(64, 64)
    with fbo:
        picture = Shapes()
    assert at(fbo, 16, 48) == RED
    assert picture.first == 1


@several_shapes
def test_what_changes_is_drawn_on_the_canvas_that_is_kept() -> None:
    fbo = make_fbo(64, 64)
    with fbo:
        picture = Shapes(rect=(0, 0, 64, 64))
    assert at(fbo, 48, 48) == BLUE
    paint = skia.Paint(Color=skia.ColorWHITE)

    # Over what is there; nothing is set up again.
    picture.canvas.drawRect(skia.Rect.MakeXYWH(36, 4, 12, 24), paint)
    picture.ask_update()
    assert at(fbo, 40, 48) == WHITE
    assert at(fbo, 54, 48) == BLUE
    assert at(fbo, 16, 48) == RED
    assert picture.first == 1

    # Not shown before it is asked for.
    picture.canvas.drawRect(skia.Rect.MakeXYWH(48, 4, 12, 24), paint)
    assert at(fbo, 54, 48) == BLUE
    picture.ask_update()
    assert at(fbo, 54, 48) == WHITE


def test_the_canvas_has_the_pixels_of_the_rectangle() -> None:
    class Filled(SkiaPyCanvas):
        def __init__(self, *, rect: Rect | None = None) -> None:
            self.sizes: list[tuple[int, int]] = []
            super().__init__(rect=rect)

        def on_first_draw(self) -> None:
            size = self.canvas.getBaseLayerSize()
            self.sizes.append((size.width(), size.height()))
            self.canvas.clear(skia.ColorRED)

    fbo = make_fbo(64, 64)
    with fbo:
        picture = Filled(rect=(16, 8, 32, 16))
    assert at(fbo, 20, 12) == RED
    assert at(fbo, 44, 20) == RED
    assert at(fbo, 8, 12) == BLACK
    assert at(fbo, 20, 28) == BLACK
    assert picture.sizes == [(32, 16)]
    assert picture.surface_size == (32, 16)

    # Somewhere else it is the same picture; of another size it is set up
    # again, on a new canvas.
    picture.rect = (0, 40, 32, 16)
    assert at(fbo, 4, 44) == RED
    assert picture.sizes == [(32, 16)]
    picture.rect = (0, 0, 64, 32)
    assert at(fbo, 60, 28) == RED
    assert picture.sizes == [(32, 16), (64, 32)]


def test_a_class_of_ones_own_is_made_ones_own_way() -> None:
    class Dot(SkiaPyCanvas):
        def __init__(self, colour: int, radius: float) -> None:
            super().__init__(rect=(0, 0, 64, 64))
            self.paint: skia.Paint = skia.Paint(Color=colour)
            self.radius: float = radius

        def on_first_draw(self) -> None:
            self.canvas.drawCircle(32, 32, self.radius, self.paint)

    fbo = make_fbo(64, 64)
    with fbo:
        Dot(skia.ColorGREEN, 16)
    assert at(fbo, 32, 32) == GREEN
    assert at(fbo, 4, 4) == BLACK


def test_the_picture_is_laid_over_what_is_under_it() -> None:
    fbo = make_fbo(64, 64)
    with fbo:
        Color(0, 0, 1, 1)
        Rectangle(size=(64, 64))
        Color(1, 1, 1, 1)
        picture = SkiaPyCanvas(rect=(0, 0, 64, 64))
    picture.canvas.drawRect(
        skia.Rect.MakeXYWH(0, 0, 32, 64),
        skia.Paint(Color=skia.Color(255, 0, 0, 128)))
    picture.ask_update()
    assert near(at(fbo, 8, 8), (128, 0, 127, 255))
    assert at(fbo, 56, 8) == BLUE


def test_a_gradient_and_an_image_of_skia_python_are_drawn() -> None:
    # Two by two pixels: red, green, blue, white.
    pixels = bytes(
        (255, 0, 0, 255, 0, 255, 0, 255, 0, 0, 255, 255, 255, 255, 255, 255))
    image = skia.Image.frombytes(pixels, (2, 2), skia.kRGBA_8888_ColorType)

    fbo = make_fbo(64, 64)
    with fbo:
        picture = SkiaPyCanvas(rect=(0, 0, 64, 64))
    canvas = picture.canvas
    canvas.clear(skia.ColorBLACK)
    # The image over the top half, each of its pixels 32 x 16.
    canvas.drawImageRect(
        image, skia.Rect.MakeXYWH(0, 0, 64, 32),
        skia.SamplingOptions(skia.FilterMode.kNearest))
    # Black to white, left to right, over the bottom half.
    paint = skia.Paint(Shader=skia.GradientShader.MakeLinear(
        [skia.Point(0, 0), skia.Point(64, 0)],
        [skia.ColorBLACK, skia.ColorWHITE]))
    canvas.drawRect(skia.Rect.MakeXYWH(0, 32, 64, 32), paint)
    picture.ask_update()
    fbo.draw()
    image_of = picture.image
    assert image_at(image_of, 16, 8) == RED
    assert image_at(image_of, 48, 8) == GREEN
    assert image_at(image_of, 16, 24) == BLUE
    assert image_at(image_of, 48, 24) == WHITE
    left, middle, right = (
        image_at(image_of, x, 48)[0] for x in (4, 32, 60))
    assert left < 32 and 96 < middle < 160 and right > 224


@several_shapes
def test_shapes_are_what_skia_python_draws_alone() -> None:
    assert differing(shown(shapes, 64, 64), alone(shapes, 64, 64)) == 0


def test_text_is_what_skia_python_draws_alone() -> None:
    from kivy.core.text import Label

    # Kivy's own text, drawn by kivy-vk's Skia with fonts of its own in
    # the same sizes and ways, before and in between.
    for name in ('Roboto-Regular', 'Roboto-Bold', 'Roboto-Italic'):
        for hinting in ('normal', 'light', 'mono', None):
            Label(
                text='Skia glyphs', font_size=40, font_hinting=hinting,
                font_name=os.path.join(FONTS, name + '.ttf')).refresh()

    files = skia.FontMgr.New_Custom_Empty()
    typefaces = [
        skia.Typeface.MakeFromFile(os.path.join(FONTS, 'DejaVuSans.ttf')),
        files.makeFromFile(os.path.join(FONTS, 'DejaVuSans.ttf')),
        files.makeFromFile(os.path.join(FONTS, 'RobotoMono-Regular.ttf')),
        files.makeFromFile(os.path.join(FONTS, 'Roboto-Italic.ttf'))]
    hintings = [
        skia.FontHinting.kNormal, skia.FontHinting.kSlight,
        skia.FontHinting.kFull, skia.FontHinting.kNone]

    def draw(canvas: skia.Canvas) -> None:
        canvas.clear(skia.ColorBLACK)
        paint = skia.Paint(Color=skia.ColorWHITE, AntiAlias=True)
        row = 0
        for typeface in typefaces:
            for hinting in hintings:
                font = skia.Font(typeface, 40)
                font.setHinting(hinting)
                canvas.drawString('Skia glyphs', 10, 40 + row * 50, font, paint)
                row += 1

    width, height = 320, 16 * 50
    handed = shown(draw, width, height)
    own = alone(draw, width, height)
    ink = sum(1 for index in range(0, len(own), 4) if own[index] > 128)
    assert ink > 16 * 1500
    assert differing(handed, own) == 0


def test_a_paragraph_is_laid_out_and_drawn() -> None:
    fonts = skia.textlayout.TypefaceFontProvider()
    fonts.registerTypeface(
        skia.FontMgr.New_Custom_Empty().makeFromFile(
            os.path.join(FONTS, 'Roboto-Regular.ttf')), 'Roboto')
    collection = skia.textlayout.FontCollection()
    collection.setDefaultFontManager(fonts, 'Roboto')
    heights: list[float] = []

    def draw(canvas: skia.Canvas) -> None:
        canvas.clear(skia.ColorBLACK)
        style = skia.textlayout.TextStyle()
        style.setFontFamilies(['Roboto'])
        style.setFontSize(20)
        style.setForegroundPaint(
            skia.Paint(Color=skia.ColorWHITE, AntiAlias=True))
        builder = skia.textlayout.ParagraphBuilder.make(
            skia.textlayout.ParagraphStyle(), collection,
            skia.Unicodes.ICU.Make())
        builder.pushStyle(style)
        builder.addText('A paragraph that is too long for one line of it')
        paragraph = builder.Build()
        paragraph.layout(200)
        heights.append(paragraph.Height)
        paragraph.paint(canvas, 0, 0)

    handed = shown(draw, 200, 120)
    own = alone(draw, 200, 120)
    # More than one line, with ink, and the same as on its own.
    assert heights[0] > 40
    assert sum(1 for index in range(0, len(own), 4) if own[index] > 128) > 500
    assert differing(handed, own) == 0


@several_shapes
def test_an_svg_is_drawn() -> None:
    document = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64">'
        b'<rect width="64" height="64" fill="#0000ff"/>'
        b'<circle cx="32" cy="32" r="20" fill="#ff0000"/>'
        b'<path d="M0 0 L20 0 L0 20 Z" fill="#00ff00"/></svg>')
    svg = skia.SVGDOM.MakeFromStream(skia.MemoryStream(document))

    fbo = make_fbo(64, 64)
    with fbo:
        picture = SkiaPyCanvas(rect=(0, 0, 64, 64))
    svg.setContainerSize(skia.Size(64, 64))
    svg.render(picture.canvas)
    picture.ask_update()
    assert at(fbo, 32, 32) == RED
    assert at(fbo, 60, 4) == BLUE
    assert at(fbo, 4, 60) == GREEN


class Moving(SkiaTimelineCanvas):
    # Red when it is first shown; at each frame after, blue over its top
    # left quarter. Counts what it is called for.

    def __init__(self, *, rect: Rect | None = None) -> None:
        self.first: int = 0
        self.frames: list[float] = []
        self.paint: skia.Paint = skia.Paint(Color=skia.ColorBLUE)
        super().__init__(rect=rect)

    def on_first_draw(self) -> None:
        self.first += 1
        self.canvas.clear(skia.ColorRED)

    def on_update(self, dt: float) -> None:
        self.frames.append(dt)
        self.canvas.drawRect(skia.Rect.MakeWH(32, 32), self.paint)


def test_a_timeline_canvas_is_updated_at_each_frame_while_it_is_shown() -> None:
    from kivy.clock import Clock

    fbo = make_fbo(64, 64)
    with fbo:
        picture = Moving(rect=(0, 0, 64, 64))
    # Not before it was drawn once.
    Clock.tick()
    assert picture.frames == []
    assert at(fbo, 8, 56) == RED

    # With the time since the frame before, and it is shown by itself.
    Clock.tick()
    assert len(picture.frames) == 1 and picture.frames[0] >= 0.
    assert at(fbo, 8, 56) == BLUE
    assert at(fbo, 56, 8) == RED
    Clock.tick()
    assert len(picture.frames) == 2
    assert picture.first == 1

    # Not after it is taken out of what is drawn.
    fbo.remove(picture)
    fbo.draw()
    Clock.tick()
    Clock.tick()
    assert len(picture.frames) == 2
    # And again when it is back.
    fbo.add(picture)
    fbo.draw()
    Clock.tick()
    assert len(picture.frames) == 3


def test_timeline_canvases_share_one_event_of_the_clock() -> None:
    from kivy.clock import Clock

    Clock.tick()
    before = len(Clock.get_events())
    fbo = make_fbo(64, 64)
    with fbo:
        pictures = [Moving(rect=(0, 0, 32, 32)) for _ in range(5)]
    # None before one is shown; one for all of them when they are.
    assert len(Clock.get_events()) == before
    fbo.draw()
    assert len(Clock.get_events()) == before + 1
    Clock.tick()
    fbo.draw()
    Clock.tick()
    assert [len(picture.frames) for picture in pictures] == [2] * 5
    # Each with the same time.
    assert len({picture.frames[1] for picture in pictures}) == 1
    assert len(Clock.get_events()) == before + 1

    # And none when the last one is shown no longer.
    for picture in pictures:
        fbo.remove(picture)
    fbo.draw()
    Clock.tick()
    Clock.tick()
    assert len(Clock.get_events()) == before
    assert [len(picture.frames) for picture in pictures] == [2] * 5


@several_shapes
def test_a_canvas_that_is_not_a_timeline_is_not_updated_by_itself() -> None:
    from kivy.clock import Clock

    Clock.tick()
    before = len(Clock.get_events())
    fbo = make_fbo(64, 64)
    with fbo:
        picture = Shapes(rect=(0, 0, 64, 64))
    assert at(fbo, 16, 48) == RED
    Clock.tick()
    assert len(Clock.get_events()) == before
    picture.canvas.clear(skia.ColorBLUE)
    Clock.tick()
    assert at(fbo, 16, 48) == RED
    picture.ask_update()
    assert at(fbo, 16, 48) == BLUE


def test_a_timeline_canvas_that_is_let_go_of_is_gone() -> None:
    import gc
    from weakref import ref

    from kivy.clock import Clock

    fbo = make_fbo(64, 64)
    with fbo:
        picture = Moving(rect=(0, 0, 64, 64))
    fbo.draw()
    Clock.tick()
    assert len(picture.frames) == 1
    gone = ref(picture)
    fbo.remove(picture)
    del picture
    gc.collect()
    assert gone() is None
    Clock.tick()


def test_the_window_shows_the_picture(window: WindowBase) -> None:
    from kivy.uix.widget import Widget

    class Quarters(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            # Red, with green over its top right quarter.
            canvas = self.canvas
            size = canvas.getBaseLayerSize()
            canvas.clear(skia.ColorRED)
            canvas.drawRect(
                skia.Rect.MakeXYWH(
                    size.width() / 2, 0, size.width() / 2,
                    size.height() / 2),
                skia.Paint(Color=skia.ColorGREEN))

    class Shown(Widget):
        def __init__(self, **kwargs: object) -> None:
            super().__init__(**kwargs)
            with self.canvas:
                # The bottom left quarter of the window.
                self.picture: Quarters = Quarters(
                    rect=(0, 0, window.width / 2., window.height / 2.))

    def presented() -> tuple[Pixel, Pixel, Pixel]:
        # What the window hands to the display: the middle of the top right
        # and of the bottom left eighth of the picture, and the middle of
        # the window's top right quarter.
        surface = window._win.surface
        surface.capture_next_present()
        window.dispatch('on_draw')
        window.dispatch('on_flip')
        image = surface.captured()
        if image is None:
            pytest.skip('the swapchain cannot be read back here')
        width, height, pixels = image

        def pixel(x: int, y: int) -> Pixel:
            start = (y * width + x) * 4
            return tuple(pixels[start:start + 4])

        return (pixel(width * 3 // 8, height * 5 // 8),
                pixel(width // 8, height * 7 // 8),
                pixel(width * 3 // 4, height // 4))

    # What the tests before this one left on the window is set aside.
    others = list(window.children)
    colour = window.clearcolor
    for other in others:
        window.remove_widget(other)
    window.clearcolor = (0, 0, 0, 1)
    widget = Shown()
    window.add_widget(widget)
    try:
        assert presented() == (GREEN, RED, BLACK)
    finally:
        window.remove_widget(widget)
        for other in reversed(others):
            window.add_widget(other)
        window.clearcolor = colour
