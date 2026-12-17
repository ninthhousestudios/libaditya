# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC
"""EphContext.node_type: Rahu and Ketu on the true node (default) or the mean node.

The default must leave every output bit for bit as it was (true node). With
"mean", Rahu must be Swiss Ephemeris' MEAN_NODE in every frame, Ketu its exact
antipode, and everything derived from Rahu's position (vargas, nakshatra) must
follow. Printed headers name the mean node.
"""

from dataclasses import fields, replace

import pytest

from libaditya import _swe as swe
from libaditya import constants as const
from libaditya import utils
from libaditya.charts.chart import Chart
from libaditya.custom_ayanamsa import apply_sid_mode
from libaditya.objects.context import Circle, EphContext
from libaditya.objects.julian_day import JulianDay
from libaditya.objects.location import Location

# 1990-05-17 12:30 UT, Paris: the two nodes are about 0.98 degree apart
JD_PARTS = (1990, 5, 17, 12.5)


def _context(**kwargs):
    jd = JulianDay(JD_PARTS, 0)
    base = EphContext(timeJD=jd, location=Location(48.85, 2.35, 0, "Paris", 0))
    return replace(base, **kwargs)


def _mean_tropical(jd):
    return swe.calc_ut(jd, swe.MEAN_NODE)[0][0]


def _snapshot(chart):
    """Every number a node change could move, for every graha, in several frames."""
    out = []
    frames = [
        chart,
        chart.tropical(),
        chart.sidereal(ayanamsa=1),
        chart.sidereal(ayanamsa=99),
    ]
    for frame in frames:
        for amsha in (1, 3, 9, 60):
            varga = frame.rashi() if amsha == 1 else frame.varga(amsha)
            for planet in varga.planets():
                out.append(
                    (
                        amsha,
                        planet.identity(),
                        planet.ecliptic_longitude(),
                        planet.sign(),
                        planet.amsha_in_sign_longitude(),
                        planet.nakshatra_name(),
                        planet.right_ascension(),
                        planet.declination(),
                        planet.dignity(),
                    )
                )
    return out


def test_default_is_true_node():
    assert EphContext().node_type == "true"
    assert EphContext().node_swe_id() == swe.TRUE_NODE


def test_new_field_is_last_so_positional_construction_still_works():
    assert [f.name for f in fields(EphContext)][-1] == "node_type"
    positional = EphContext(
        "x", JulianDay(JD_PARTS, 0), Location(), const.ECL, 1, 98, "C"
    )
    assert positional.node_type == "true"


def test_invalid_node_type_is_refused():
    with pytest.raises(ValueError):
        EphContext(node_type="osculating")
    with pytest.raises(ValueError):
        replace(EphContext(), node_type="Mean")


def test_default_output_is_identical_to_explicit_true():
    """golden check: an unset node_type and node_type='true' give the same chart"""
    assert _snapshot(Chart(_context())) == _snapshot(Chart(_context(node_type="true")))


def test_default_rahu_is_swiss_true_node():
    rahu = Chart(_context(circle=Circle.ZODIAC)).rashi().planets().rahu()
    jd = rahu.context.timeJD.jd
    assert rahu.pnumber == swe.TRUE_NODE
    assert (
        rahu.ecliptic_longitude() == swe.calc_ut(jd, swe.TRUE_NODE, swe.FLG_SPEED)[0][0]
    )


def test_mean_rahu_tropical():
    chart = Chart(_context(node_type="mean")).tropical()
    rahu = chart.rashi().planets().rahu()
    expected = _mean_tropical(rahu.context.timeJD.jd)
    assert rahu.pnumber == swe.MEAN_NODE
    assert rahu.ecliptic_longitude() == pytest.approx(expected, abs=1e-9)
    true = Chart(_context()).tropical().rashi().planets().rahu().ecliptic_longitude()
    assert abs(true - expected) > 0.5, "test date must separate the two nodes"


@pytest.mark.parametrize("ayanamsa", [1, 27, 98])
def test_mean_rahu_sidereal(ayanamsa):
    chart = Chart(_context(node_type="mean")).sidereal(ayanamsa=ayanamsa)
    rahu = chart.rashi().planets().rahu()
    jd = rahu.context.timeJD.jd
    # the planet path maps 98 to 36 for sidereal positions
    apply_sid_mode(36 if ayanamsa == 98 else ayanamsa)
    expected = swe.calc_ut(jd, swe.MEAN_NODE, swe.FLG_SIDEREAL)[0][0]
    assert rahu.ecliptic_longitude() == pytest.approx(expected, abs=1e-9)


def test_mean_rahu_vedanga():
    chart = Chart(_context(node_type="mean")).sidereal(ayanamsa=99)
    rahu = chart.rashi().planets().rahu()
    jd = rahu.context.timeJD.jd
    expected = (_mean_tropical(jd) + utils.vedanga_ecliptic_aval(jd)) % 360
    assert rahu.ecliptic_longitude() == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("node_type", ["true", "mean"])
def test_ketu_is_exact_antipode(node_type):
    for chart in (
        Chart(_context(node_type=node_type)),
        Chart(_context(node_type=node_type)).sidereal(ayanamsa=1),
    ):
        planets = chart.rashi().planets()
        rahu, ketu = planets.rahu(), planets.ketu()
        assert ketu.pnumber == rahu.pnumber
        assert ketu.ecliptic_longitude() == pytest.approx(
            (rahu.ecliptic_longitude() + 180) % 360, abs=1e-9
        )
        assert ketu.declination() == pytest.approx(-rahu.declination(), abs=1e-9)
        assert ketu.right_ascension() == pytest.approx(
            (rahu.right_ascension() + 180) % 360, abs=1e-9
        )
        assert (rahu.list_index(), ketu.list_index()) == (7, 8)
        assert (rahu.number(), ketu.number()) == (8, 9)
        assert (rahu.identity(), ketu.identity()) == ("Rahu", "Ketu")


def test_mean_navamsa_follows_the_mean_longitude():
    chart = Chart(_context(node_type="mean", circle=Circle.ZODIAC)).tropical()
    rahu9 = chart.varga(9).planets().rahu()
    mean = _mean_tropical(rahu9.context.timeJD.jd)
    # continuous navamsa: each 3 deg 20 min of the zodiac is the next sign from Aries
    expected_sign = int(mean * 9 / 30) % 12 + 1
    assert rahu9.sign() == expected_sign
    assert rahu9.amsha_raw_in_sign_longitude() == pytest.approx(
        (mean * 9) % 30, abs=1e-3
    )
    ketu9 = chart.varga(9).planets().ketu()
    assert ketu9.amsha_raw_in_sign_longitude() == pytest.approx(
        (((mean + 180) % 360) * 9) % 30, abs=1e-3
    )


def test_mean_nakshatra_follows_the_mean_longitude():
    chart = Chart(_context(node_type="mean")).sidereal(ayanamsa=1)
    rahu = chart.rashi().planets().rahu()
    ketu = chart.rashi().planets().ketu()
    apply_sid_mode(1)
    sid = swe.calc_ut(rahu.context.timeJD.jd, swe.MEAN_NODE, swe.FLG_SIDEREAL)[0][0]
    size = 360 / 27
    assert rahu.nakshatra().index() == int(sid // size)
    assert ketu.nakshatra().index() == int(((sid + 180) % 360) // size)


def test_get_rahu_follows_node_type():
    """Longitude.get_rahu reads the context's node.

    It only answers in a draconic context, hence draconic() here. This says
    nothing about draconic positions: Chart.draconic() does not use get_rahu and
    currently returns tropical longitudes whatever the node_type.
    """
    mean = Chart(_context(node_type="mean")).draconic().rashi().planets().sun()
    true = Chart(_context()).draconic().rashi().planets().sun()
    jd = mean.context.timeJD.jd
    assert mean.get_rahu() == pytest.approx(_mean_tropical(jd), abs=1e-9)
    assert true.get_rahu() == pytest.approx(
        swe.calc_ut(jd, swe.TRUE_NODE)[0][0], abs=1e-9
    )


def test_headers_name_only_the_mean_node():
    def headers(**kwargs):
        rashi = Chart(_context(**kwargs)).rashi()
        planets = rashi.planets()
        return [rashi.mkheader(), planets.mkheader(), planets.nakshatras().mkheader()]

    for mean, default in zip(headers(node_type="mean"), headers()):
        assert "Mean lunar node\n" in mean
        assert mean.replace("Mean lunar node\n", "") == default


def test_mean_node_propagates_through_bodygraph():
    bg = Chart(_context(node_type="mean")).bodygraph()
    rahu = bg.conscious_planets().rahu()
    assert rahu.pnumber == swe.MEAN_NODE
    assert bg.unconscious_planets().rahu().pnumber == swe.MEAN_NODE
