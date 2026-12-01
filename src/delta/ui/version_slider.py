"""A slider along the versions of the opened item, oldest to newest: drag it to travel through time."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from delta.i18n import _
from delta.ui.a11y import named
from delta.ui.versions import describe_position, slider_position


class VersionSlider(Gtk.Box):
    def __init__(self, on_choose: Callable[[int], None]) -> None:
        """`on_choose(index)`: the user moved it to a version (an index into the list, newest first)."""
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_start=12, margin_end=12, margin_top=6, visible=False
        )
        self._on_choose = on_choose
        self._count = 0
        self._quiet = False  # while it is moved to follow the list, that is not a choice
        self._scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 1)
        self._scale.set_draw_value(False)
        self._scale.set_round_digits(0)
        self._scale.set_hexpand(True)
        named(self._scale, _("Choose a version"))
        self._scale.connect("value-changed", self._on_value_changed)
        self._where = Gtk.Label(xalign=0)
        self._where.add_css_class("dim-label")
        self.append(self._scale)
        self.append(self._where)

    def fill(self, count: int) -> None:
        """One step for each of `count` versions; with fewer than two there is nothing to travel through."""
        self._count = count
        self._scale.clear_marks()
        self._scale.set_range(0, max(count - 1, 1))
        ends = {0: _("Oldest"), count - 1: _("Newest")} if count > 1 else {}
        for position in range(count):
            self._scale.add_mark(position, Gtk.PositionType.BOTTOM, ends.get(position))
        self.set_visible(count > 1)

    def show(self, index: int, modified: str) -> None:
        """Follow the list: put the slider on version `index` (newest is 0) and say which one it is."""
        text = describe_position(index, self._count, modified)
        self._quiet = True
        self._scale.set_value(slider_position(index, self._count))
        self._quiet = False
        self._where.set_label(text)
        self._scale.update_property([Gtk.AccessibleProperty.VALUE_TEXT], [text])

    def focus(self) -> None:
        self._scale.grab_focus()

    def _on_value_changed(self, scale) -> None:
        if not self._quiet:
            self._on_choose(slider_position(round(scale.get_value()), self._count))
