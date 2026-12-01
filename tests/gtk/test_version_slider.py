"""The slider along the versions: what it shows, when it is there, and when moving it is a choice."""

from small_widgets_support import chosen  # noqa: F401  (fixture)
from delta.ui.version_slider import VersionSlider


def slider_of(chosen, count=3):
    slider = VersionSlider(chosen.append)
    slider.fill(count)
    return slider


def test_there_is_nothing_to_travel_through_with_fewer_than_two_versions(chosen):
    slider = VersionSlider(chosen.append)
    assert not slider.get_visible()

    slider.fill(0)
    assert not slider.get_visible()
    slider.fill(1)
    assert not slider.get_visible()
    slider.fill(2)
    assert slider.get_visible()


def test_it_goes_from_the_oldest_on_the_left_to_the_newest_on_the_right(chosen):
    slider = slider_of(chosen)
    adjustment = slider._scale.get_adjustment()

    assert (adjustment.get_lower(), adjustment.get_upper()) == (0, 2)


def test_filling_it_again_starts_from_the_new_count(chosen):
    slider = slider_of(chosen, 5)

    slider.fill(2)

    assert slider._scale.get_adjustment().get_upper() == 1


def test_following_the_list_puts_it_on_that_version_and_says_which_one(chosen):
    slider = slider_of(chosen)

    slider.show(0, "2026-01-03  10:00")  # the newest
    assert slider._scale.get_value() == 2 and slider._where.get_label() == "Version 3 of 3 · 2026-01-03  10:00"
    slider.show(2, "2026-01-01  09:30")  # the oldest
    assert slider._scale.get_value() == 0 and slider._where.get_label() == "Version 1 of 3 · 2026-01-01  09:30"

    assert chosen == []  # following the list is not a choice


def test_moving_it_chooses_the_version_by_its_place_in_the_list(chosen):
    slider = slider_of(chosen)

    slider._scale.set_value(1)  # the middle one
    slider._scale.set_value(0)  # the oldest is the last of the list
    slider._scale.set_value(2)  # the newest is the first

    assert chosen == [1, 2, 0]


def test_it_chooses_whole_versions_only(chosen):
    slider = slider_of(chosen)

    slider._scale.set_value(1.4)

    assert chosen == [1]


def test_focus_goes_to_the_slider_itself(chosen, monkeypatch):
    slider, grabbed = slider_of(chosen), []
    monkeypatch.setattr(slider._scale, "grab_focus", lambda: grabbed.append(True))

    slider.focus()

    assert grabbed == [True]
