import pytest
from pydantic import ValidationError

from ec20_voice_steer.events import PositionEvent, Units
from ec20_voice_steer.regions import Box, Polygon, Region, Sector


def at(x: float | None = None, y: float | None = None, z: float | None = None) -> PositionEvent:
    return PositionEvent("test", 0.0, 0.0, x=x, y=y, z=z)


def angle(azimuth: float, elevation: float | None = None) -> PositionEvent:
    return PositionEvent("test", 0.0, 0.0, azimuth_deg=azimuth, elevation_deg=elevation, units=Units.DEG)


# boxes


def test_a_box_contains_points_inside_and_on_its_edge() -> None:
    box = Box(x=(0, 2), y=(0, 1))
    assert box.contains(at(1, 0.5))
    assert box.contains(at(2, 1))
    assert not box.contains(at(2.1, 0.5))


def test_a_margin_grows_a_box() -> None:
    box = Box(x=(0, 2), y=(0, 1))
    assert box.contains(at(2.2, 0.5), margin=0.3)
    assert not box.contains(at(2.4, 0.5), margin=0.3)


def test_a_box_with_a_height_range_needs_a_height() -> None:
    box = Box(x=(0, 2), y=(0, 1), z=(1.0, 2.0))
    assert box.contains(at(1, 0.5, 1.5))
    assert not box.contains(at(1, 0.5, 0.5))
    assert not box.contains(at(1, 0.5))


def test_a_box_never_contains_an_angle_only_event() -> None:
    assert not Box(x=(0, 2), y=(0, 1)).contains(angle(10))


def test_a_box_with_a_reversed_span_is_refused() -> None:
    with pytest.raises(ValidationError):
        Box(x=(2, 0), y=(0, 1))


# polygons


TRIANGLE = Polygon(points=[(0, 0), (4, 0), (0, 4)])


def test_a_polygon_contains_points_inside_only() -> None:
    assert TRIANGLE.contains(at(1, 1))
    assert not TRIANGLE.contains(at(3, 3))
    assert not TRIANGLE.contains(at(-0.1, 1))


def test_a_margin_grows_a_polygon_by_distance_to_its_edges() -> None:
    assert TRIANGLE.contains(at(-0.2, 1), margin=0.3)
    assert not TRIANGLE.contains(at(-0.5, 1), margin=0.3)


def test_a_polygon_needs_three_points() -> None:
    with pytest.raises(ValidationError):
        Polygon(points=[(0, 0), (1, 1)])


# sectors


def test_a_sector_contains_angles_between_its_ends() -> None:
    sector = Sector(azimuth=(30, 90))
    assert sector.contains(angle(60))
    assert sector.contains(angle(30))
    assert not sector.contains(angle(100))


@pytest.mark.parametrize(
    ("azimuth", "inside"), [(350, True), (0, True), (10, True), (30, True), (31, False), (329, False), (180, False)]
)
def test_a_sector_can_pass_through_zero(azimuth: float, inside: bool) -> None:
    assert Sector(azimuth=(330, 30)).contains(angle(azimuth)) is inside


def test_a_sector_reads_negative_azimuth_as_the_same_direction() -> None:
    assert Sector(azimuth=(330, 30)).contains(angle(-10))
    assert Sector(azimuth=(170, 190)).contains(angle(-175))


def test_a_margin_grows_a_sector_on_both_sides_and_across_zero() -> None:
    sector = Sector(azimuth=(0, 20))
    assert sector.contains(angle(357), margin=5)
    assert sector.contains(angle(24), margin=5)
    assert not sector.contains(angle(350), margin=5)


def test_a_full_circle_sector_contains_every_azimuth() -> None:
    sector = Sector(azimuth=(0, 360))
    assert all(sector.contains(angle(a)) for a in (0, 90, 180, 270, 359.5))


def test_a_sector_with_an_elevation_range_needs_an_elevation() -> None:
    sector = Sector(azimuth=(0, 90), elevation=(20, 60))
    assert sector.contains(angle(45, 40))
    assert not sector.contains(angle(45, 70))
    assert not sector.contains(angle(45))


def test_a_sector_with_one_angle_twice_is_refused() -> None:
    with pytest.raises(ValidationError):
        Sector(azimuth=(40, 40))


# regions


def test_a_region_uses_the_metre_margin_for_boxes_and_the_degree_margin_for_sectors() -> None:
    box = Region(name="lectern", preset=1, shape=Box(x=(0, 1), y=(0, 1)))
    sector = Region(name="door", preset=2, shape=Sector(azimuth=(0, 20)))
    assert box.contains(at(1.2, 0.5), margin_m=0.3, margin_deg=0)
    assert not box.contains(at(1.2, 0.5), margin_m=0, margin_deg=30)
    assert sector.contains(angle(24), margin_m=0, margin_deg=5)


def test_a_region_preset_of_255_is_refused() -> None:
    with pytest.raises(ValidationError):
        Region(name="lectern", preset=255, shape=Box(x=(0, 1), y=(0, 1)))
