# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC
"""A fixed star is read in its own chart's ayanamsa.

swe keeps one sidereal mode per thread, so a star that does not set its own
gets whatever the last chart, planet or cusp left behind.
"""

from dataclasses import replace

import pytest

from libaditya import _swe as swe
from libaditya import constants as const
from libaditya.custom_ayanamsa import CUSTOM_AYANAMSA_ID, apply_sid_mode
from libaditya.objects.context import EphContext
from libaditya.objects.julian_day import JulianDay
from libaditya.objects.planets import Sun
from libaditya.stars.fixed_star import FixedStar
from libaditya.stars.the_stars import TheStars

JD = 2451545.0
PRIOR_MODES = [0, 3, 97]
SYSTEMS = [const.SID, const.SID | const.TOPO]


def _context(ayanamsa, sysflg=const.SID):
    return replace(EphContext(), timeJD=JulianDay(JD), sysflg=sysflg, ayanamsa=ayanamsa)


def _raw(context, mode):
    apply_sid_mode(mode)
    swe.set_topo(*context.location.swe_location())
    return swe.fixstar2_ut(",alfVir", JD, context.sysflg | swe.FLG_SPEED)[0][0]


@pytest.mark.parametrize("prior", PRIOR_MODES)
@pytest.mark.parametrize("sysflg", SYSTEMS)
@pytest.mark.parametrize(
    "ayanamsa, mode",
    [(0, 0), (1, 1), (3, 3), (97, 97), (98, 36), (CUSTOM_AYANAMSA_ID,) * 2],
)
def test_star_is_in_the_charts_ayanamsa(ayanamsa, mode, sysflg, prior):
    context = _context(ayanamsa, sysflg)
    expected = _raw(context, mode)
    apply_sid_mode(prior)
    star = FixedStar("alfVir", context)
    assert star.ecliptic_longitude() == pytest.approx(expected, abs=1e-9)


def test_spica_is_at_180_in_lahiri():
    apply_sid_mode(3)
    star = FixedStar("alfVir", _context(1))
    assert star.ecliptic_longitude() == pytest.approx(179.982926, abs=1e-6)


@pytest.mark.parametrize("prior", PRIOR_MODES)
@pytest.mark.parametrize("sysflg", SYSTEMS)
@pytest.mark.parametrize("ayanamsa", [99, 100])
def test_vedanga_star_shares_the_planets_frame(ayanamsa, sysflg, prior):
    sidereal = _context(ayanamsa, sysflg)
    tropical = replace(sidereal, sysflg=sysflg & ~const.SID)
    apply_sid_mode(prior)
    star, sun = (
        (body(tropical).long - body(sidereal).long) % 360
        for body in (lambda c: FixedStar("alfVir", c), lambda c: Sun(context=c))
    )
    assert star == pytest.approx(sun, abs=1e-9)


def test_interactive_search_uses_the_contexts_ayanamsa(monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: ",alfVir")
    context = _context(1)
    expected = _raw(context, 1)
    apply_sid_mode(3)
    TheStars(context).search_star_interactive(swe.FLG_SIDEREAL)
    printed = float(capsys.readouterr().out.split(" appears at ")[1].split()[0])
    assert printed == pytest.approx(expected, abs=1e-6)
