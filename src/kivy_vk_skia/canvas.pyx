# cython: annotation_typing=False
# Docstrings: canvas.pyi.

from weakref import ref

from kivy.clock import Clock
from skia import Canvas, Surface

from kivy_vulkan.graphics.skia_instructions cimport SkiaSurfaceInstruction

__all__ = ('SkiaPyCanvas', 'SkiaTimelineCanvas')


# How skia-python takes a surface out of the capsule it is handed in.
cdef object _surface_of = Surface.FromCapsule


cdef class SkiaPyCanvas(SkiaSurfaceInstruction):
    # What it holds: canvas.pxd.

    @property
    def surface(self) -> Surface | None:
        return self._skia_surface

    @property
    def canvas(self) -> Canvas | None:
        return self._skia_canvas

    cpdef on_surface(self, object surface):
        # The ones of the surface before go first: its image is let go of
        # when this returns. The capsule is not kept.
        self._skia_canvas = None
        self._skia_surface = None
        self._skia_surface = _surface_of(surface)
        self._skia_canvas = self._skia_surface.getCanvas()


cdef class _SharedClock:
    # The one event of Kivy's Clock that the timeline canvases that are
    # shown share: none of them has an event of its own. It is there while
    # there are any, at the rate the Clock itself runs at.
    #
    # Weak references to the canvases, and the event.
    cdef list _canvases
    cdef object _event
    # The Clock holds what it calls weakly.
    cdef object __weakref__

    def __cinit__(self):
        self._canvases = []
        self._event = None

    cdef int add(self, SkiaTimelineCanvas canvas) except -1:
        canvas._listed = True
        self._canvases.append(ref(canvas))
        if self._event is None:
            self._event = Clock.schedule_interval(self.tick, 0)
        return 0

    def tick(self, dt: float) -> bool:
        cdef list canvases = self._canvases
        cdef SkiaTimelineCanvas canvas
        cdef Py_ssize_t index, count, kept = 0
        # Those that are still shown stay; nothing is made for that.
        for index in range(len(canvases)):
            canvas = canvases[index]()
            if canvas is None:
                continue
            if not canvas._drawn:
                canvas._listed = False
                continue
            canvas._drawn = False
            canvases[kept] = canvases[index]
            kept += 1
        del canvases[kept:]
        # Before any is updated: an update can have another one shown,
        # which is updated from the next frame on.
        count = kept
        for index in range(count):
            canvas = canvases[index]()
            if canvas is not None:
                canvas.on_update(dt)
                canvas.ask_update()
        if not canvases:
            self._event = None
            return False
        return True


# The one of the rate the Clock runs at, which the display paces.
cdef _SharedClock _frames = _SharedClock()


cdef class SkiaTimelineCanvas(SkiaPyCanvas):
    # What it holds: canvas.pxd.

    cpdef on_update(self, double dt):
        pass

    cdef int apply(self) except -1:
        SkiaPyCanvas.apply(self)
        # Shown, with something to draw on: updated from the next frame on.
        if self._skia_canvas is not None:
            self._drawn = True
            if not self._listed:
                _frames.add(self)
        return 0
