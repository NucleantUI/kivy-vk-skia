# What another extension cimports to inherit the canvases in Cython.

from kivy_vulkan.graphics.skia_instructions cimport SkiaSurfaceInstruction


cdef class SkiaPyCanvas(SkiaSurfaceInstruction):
    # skia-python's objects of the instruction's surface: its skia.Surface
    # and the skia.Canvas of that. Made when the surface is handed over,
    # once for each surface, and kept; None before there is one.
    cdef object _skia_surface
    cdef object _skia_canvas


cdef class SkiaTimelineCanvas(SkiaPyCanvas):
    # It is among those the shared clock updates, and was drawn since that
    # one's last tick: one that was not is shown no longer.
    cdef bint _listed
    cdef bint _drawn

    # Called at each frame while the canvas is shown, with the seconds
    # since the frame before.
    cpdef on_update(self, double dt)
