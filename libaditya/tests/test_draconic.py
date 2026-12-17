# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC
"""Chart.draconic(): longitudes measured from the north node of the context.

Expected positions come from direct swe calls (body minus node). Everything that is
not an ecliptic longitude stays what it is in the tropical chart.
"""

from dataclasses import replace

import pytest

from libaditya import _swe as swe
from libaditya import constants as const
from libaditya.charts.chart import Chart
from libaditya.objects import Sun
from libaditya.objects.context import Circle, EphContext
from libaditya.objects.julian_day import JulianDay
from libaditya.objects.location import Location
from libaditya.optional_bodies import BODY_BY_NAME
from libaditya.stars.fixed_star import FixedStar

NODES = {"true": swe.TRUE_NODE, "mean": swe.MEAN_NODE}
PARIS = Location(48.85, 2.35, 0, "Paris", 0)
JD = 2448029.0208333335  # 1990-05-17 12:30 UT; the nodes are 0.98 degree apart


@pytest.fixture(params=["true", "mean"])
def node_type(request):
    return request.param


def _charts(node_type="true", **kwargs):
    context = replace(
        EphContext(timeJD=JulianDay(JD), location=PARIS, circle=Circle.ZODIAC),
        node_type=node_type,
        **kwargs,
    )
    return Chart(context).tropical(), Chart(context).draconic()


def _expected(longitude, node_type):
    return (longitude - swe.calc_ut(JD, NODES[node_type])[0][0]) % 360


def _close(a, b, tol=1e-8):
    assert abs((a - b + 180) % 360 - 180) < tol, (a, b)


def test_rahu_is_at_0_and_ketu_at_180(node_type):
    planets = _charts(node_type)[1].rashi().planets()
    # exact: a hair under 360 would put Rahu in the last sign
    assert planets.rahu().ecliptic_longitude() == 0
    assert planets.ketu().ecliptic_longitude() == 180


def test_planets_are_measured_from_the_node(node_type):
    planets = _charts(node_type)[1].rashi().planets()
    for planet in planets:
        if planet.identity() in ("Rahu", "Ketu", "Earth"):
            continue
        body = swe.calc_ut(JD, planet.pnumber)[0][0]
        _close(planet.ecliptic_longitude(), _expected(body, node_type))
    _close(
        planets["Earth"].ecliptic_longitude(),
        _expected(swe.calc_ut(JD, swe.SUN)[0][0] + 180, node_type),
    )
    lilith = swe.calc_ut(JD, BODY_BY_NAME["Lilith"].swe_id)[0][0]
    _close(planets["Lilith"].ecliptic_longitude(), _expected(lilith, node_type))


def test_cusps_and_angles_are_measured_from_the_node(node_type):
    cusps = _charts(node_type)[1].rashi().cusps()
    raw, angles = swe.houses_ex2(JD, PARIS.lat, PARIS.long, b"C", 0)[:2]
    for cusp, longitude in zip(cusps, raw, strict=True):
        _close(cusp.ecliptic_longitude(), _expected(longitude, node_type))
    _close(cusps.ascendant().ecliptic_longitude(), _expected(angles[0], node_type))
    assert cusps.armc() == angles[2]


def test_fixed_stars_are_measured_from_the_node(node_type):
    tropical, draconic = _charts(node_type)
    star = FixedStar("alfVir", draconic.context)
    raw = swe.fixstar2_ut(",alfVir", JD)[0][0]
    _close(star.ecliptic_longitude(), _expected(raw, node_type))
    usual = FixedStar("alfVir", tropical.context)
    for attr in ("lat", "dist", "long_speed", "lat_speed", "dist_speed"):
        assert getattr(star, attr) == getattr(usual, attr)
    assert star.right_ascension() == usual.right_ascension()


def test_stellarium_stars_are_measured_from_the_node(node_type):
    class FakeStellarium:
        def change_context(self, context):
            pass

        def info(self, name):
            keys = ("ra", "dec", "altitude", "azimuth", "rise", "set")
            return {"elong": 100.0, "elat": 1.0, "name": name, **dict.fromkeys(keys, 0)}

    context = _charts(node_type)[1].context
    star = FixedStar("st:HIP 1", context, FakeStellarium())
    _close(star.ecliptic_longitude(), _expected(100.0, node_type))


def test_whole_sign_cusps_are_sign_boundaries(node_type):
    cusps = _charts(node_type, hsys="W")[1].rashi().cusps()
    assert cusps[1].sign() == cusps.ascendant().sign()
    for n, cusp in enumerate(cusps):
        assert cusp.ecliptic_longitude() % 30 == 0
        assert cusp.sign() == (cusps[1].sign() - 1 + n) % 12 + 1


def test_aries_houses_start_at_the_node():
    cusps = _charts(hsys="N")[1].rashi().cusps()
    assert [c.ecliptic_longitude() for c in cusps] == [30 * n for n in range(12)]


def test_everything_but_longitude_is_tropical(node_type):
    tropical, draconic = (c.rashi().planets() for c in _charts(node_type))
    for usual, planet in zip(tropical, draconic, strict=True):
        assert planet.name() == usual.name()  # includes (R)
        for attr in ("lat", "dist", "long_speed", "lat_speed", "dist_speed"):
            assert getattr(planet, attr) == getattr(usual, attr)
        assert planet.right_ascension() == usual.right_ascension()
        assert planet.declination() == usual.declination()
        assert planet.daily_motion() == usual.daily_motion()
        assert planet.rise().jd == usual.rise().jd
        assert planet.set().jd == usual.set().jd
    assert any(p.retrograde() for p in draconic if p.identity() == "Saturn")


def test_mean_nodes_are_marked_retrograde():
    planets = _charts("mean")[1].rashi().planets()
    assert planets.rahu().name().endswith("(R)")
    assert planets.ketu().name().endswith("(R)")


@pytest.mark.parametrize("ayanamsa", [1, 27, 97, 98, 99, 100, 101, -1])
def test_nakshatras_are_those_of_the_tropical_chart(ayanamsa, node_type):
    usual, draconic = (c.rashi() for c in _charts(node_type, ayanamsa=ayanamsa))
    pairs = [
        *zip(usual.planets(), draconic.planets(), strict=True),
        *zip(usual.cusps(), draconic.cusps(), strict=True),
    ]
    for a, b in pairs:
        assert b.nakshatra().index() == a.nakshatra().index()
        _close(b.nakshatra().ashvini_longitude(), a.nakshatra().ashvini_longitude())


def test_heliacal_events_are_those_of_the_tropical_chart():
    usual, draconic = (c.rashi().planets() for c in _charts())
    for method in (
        "next_heliacal_rising",
        "next_heliacal_setting",
        "next_evening_first",
        "next_morning_last",
    ):
        a, b = (getattr(p["Venus"], method)() for p in (usual, draconic))
        assert [t.jd for t in b] == [t.jd for t in a]


def test_house_positions_are_those_of_the_tropical_chart():
    usual, draconic = (c.rashi() for c in _charts())
    for name in ("Sun", "Moon", "Rahu"):
        assert draconic.house_position(name) == pytest.approx(
            usual.house_position(name), abs=1e-8
        )


def test_design_and_return_dates_are_those_of_the_tropical_chart():
    usual, draconic = _charts()
    a, b = usual.bodygraph(), draconic.bodygraph()
    assert b._unconscious_context.timeJD.jd == a._unconscious_context.timeJD.jd
    assert b._dream_context.timeJD.jd == a._dream_context.timeJD.jd
    assert b.unconscious_planets().rahu().ecliptic_longitude() == 0

    a, b = (c.rashi().solar_return(3) for c in (usual, draconic))
    assert b.context.timeJD.jd == a.context.timeJD.jd
    assert b.context.sysflg == const.DRAC


def test_sun_ingress_finds_the_first_crossing():
    """The Sun can outrun the node by 1.28 degrees a day; no start may overshoot."""
    context = _charts()[1].context
    for month in range(24):
        sun = Sun(replace(context, timeJD=JulianDay(JD + 30 * month)))
        target = (sun.ecliptic_longitude() + 40) % 360
        arrival = sun.ingress(target)
        _close(arrival.ecliptic_longitude(), target, tol=2e-3)
        assert 30 < arrival.timeJD.jd - sun.timeJD.jd < 45


def test_vargas_come_from_the_draconic_longitude():
    draconic = _charts()[1]
    sun = draconic.rashi().planets().sun().ecliptic_longitude()
    navamsha = draconic.varga(9).planets().sun()
    _close(navamsha.amsha_raw_longitude(), sun * 9 % 360)


def test_draconic_keeps_the_circle():
    chart = Chart(EphContext(timeJD=JulianDay(JD), circle=Circle.ADITYA)).draconic()
    assert chart.context.circle == Circle.ADITYA
    # 0 degrees is the second sign of the Aditya Circle
    assert chart.rashi().planets().rahu().sign() == 2


def test_no_negative_flag_for_swe():
    planets = _charts()[1].rashi().planets()
    assert all(p.sysflg >= 0 for p in planets)
