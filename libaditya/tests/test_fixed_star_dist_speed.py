# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC
"""A fixed star's distance speed is its radial velocity, not rounding noise."""

from dataclasses import replace
from math import cos, radians, sin, sqrt

import pytest

from libaditya import _swe as swe
from libaditya import constants as const
from libaditya.objects.context import EphContext
from libaditya.objects.julian_day import JulianDay
from libaditya.stars.fixed_star import FixedStar

DATES = [2415020.5, 2433282.5, 2446000.3, 2451545.0, 2460000.25]
AU_KM = 149597870.7

# sefstars.txt: RA and dec (degrees), proper motion in RA and dec (mas/yr),
# radial velocity (km/s), parallax (mas)
CATALOG = {
    "SgrA*": (
        15 * (17 + 45 / 60 + 40.03599 / 3600),
        -(29 + 28.1699 / 3600),
        -2.755718425,
        -5.547,
        0.0,
        0.125,
    ),
    "alfCMa": (
        15 * (6 + 45 / 60 + 8.91728 / 3600),
        -(16 + 42 / 60 + 58.0171 / 3600),
        -546.01,
        -1223.07,
        -5.50,
        379.21,
    ),
}


def expected_radial_velocity(star, jd, sysflg):
    """catalog motion minus the observer's, projected on the line of sight"""
    ra, dec, pm_ra, pm_dec, rv, parallax = CATALOG[star]
    ra, dec = radians(ra), radians(dec)
    dist = 206264.8062471 / (parallax / 1000)
    per_day = radians(1 / 3.6e6) / 365.25 * dist
    out = (cos(dec) * cos(ra), cos(dec) * sin(ra), sin(dec))
    east = (-sin(ra), cos(ra), 0)
    north = (-sin(dec) * cos(ra), -sin(dec) * sin(ra), cos(dec))
    vel = [
        rv * 86400 / AU_KM * o + per_day * (pm_ra * e + pm_dec * n)
        for o, e, n in zip(out, east, north)
    ]
    observer = (0,) * 6
    if sysflg != const.BARY:
        body = swe.SUN if sysflg == const.HELIO else swe.EARTH
        observer = swe.calc_ut(
            jd,
            body,
            swe.FLG_SPEED
            | swe.FLG_BARYCTR
            | swe.FLG_XYZ
            | swe.FLG_EQUATORIAL
            | swe.FLG_J2000
            | swe.FLG_TRUEPOS
            | swe.FLG_NONUT,
        )[0]
    pos = [dist * o + (jd - 2451545) * v - x for o, v, x in zip(out, vel, observer)]
    rel = [v - x for v, x in zip(vel, observer[3:])]
    return sum(p * v for p, v in zip(pos, rel)) / sqrt(sum(p * p for p in pos))


@pytest.mark.parametrize("star", CATALOG)
@pytest.mark.parametrize("sysflg", [const.ECL, const.SID, const.HELIO, const.BARY])
def test_distance_speed_is_the_radial_velocity(star, sysflg):
    for jd in DATES:
        ctx = replace(EphContext(), timeJD=JulianDay(jd), sysflg=sysflg)
        expected = expected_radial_velocity(star, jd, sysflg)
        assert FixedStar(star, ctx).dist_speed == pytest.approx(expected, abs=1e-6)


def test_topocentric_differs_only_by_earth_rotation():
    geo = replace(EphContext(), timeJD=JulianDay(DATES[0]), sysflg=const.ECL)
    topo = replace(geo, sysflg=const.TOPO)
    delta = FixedStar("SgrA*", topo).dist_speed - FixedStar("SgrA*", geo).dist_speed
    # the equator turns at 0.465 km/s, 2.7e-4 AU/day
    assert 0 < abs(delta) < 2.8e-4
