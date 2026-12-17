# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC
"""sefstars.txt is well formed: swe reads a shifted line without any error."""

from collections import defaultdict

import pytest

from libaditya import constants as const
from libaditya.stars.fixed_star import FixedStar

EPOCHS = {"ICRS", "2000", "1950"}


def catalog():
    """(line number, fields) for every star line"""
    with open(const.stars_file) as infd:
        return [
            (number, [field.strip() for field in line.split(",")])
            for number, line in enumerate(infd, 1)
            if line.strip() and not line.startswith("#")
        ]


def problem(fields):
    """why this line is malformed, or None"""
    if len(fields) < 14:
        return "too few fields"
    if fields[2] not in EPOCHS:
        return f"epoch is {fields[2]!r}"
    try:
        hour, minute, second, deg, arcmin, arcsec = map(float, fields[3:9])
        [float(field) for field in fields[9:14]]
    except ValueError as error:
        return str(error)
    if not (0 <= hour < 24 and 0 <= minute < 60 and 0 <= second < 60):
        return "right ascension out of range"
    if not (abs(deg) <= 90 and 0 <= arcmin < 60 and 0 <= arcsec < 60):
        return "declination out of range"
    return None


def test_every_line_is_well_formed():
    rows = catalog()
    assert rows
    assert {n: problem(f) for n, f in rows if problem(f)} == {}


def test_lines_with_the_same_id_have_the_same_data():
    data = defaultdict(set)
    for _, fields in catalog():
        data[fields[1]].add(tuple(fields[2:14]))
    assert [star for star, versions in data.items() if len(versions) > 1] == []


@pytest.mark.parametrize("name", ["alfVir", "Spica", "Alpha Virginis", "HIP 65474"])
def test_spica_is_the_same_star_by_every_name(name):
    citra = FixedStar("Citra")
    star = FixedStar(name, citra.context)
    assert star.long == pytest.approx(citra.long, abs=1e-7)
    assert star.lat == pytest.approx(citra.lat, abs=1e-7)
    # catalog: 13h25m11.57937s, -11d09m40.7501s; precession moves it < 0.5 deg
    assert star._right_ascension == pytest.approx(201.298, abs=0.5)
    assert star._declination == pytest.approx(-11.161, abs=0.5)


def test_polaris_is_in_the_catalog():
    ids = {fields[0]: fields[1] for _, fields in catalog()}
    assert ids.get("Polaris") == "alfUMi"
    by_id = FixedStar("alfUMi")
    polaris = FixedStar("Polaris", by_id.context)
    assert polaris.swe_id().lstrip(",") == "alfUMi"
    assert (polaris.long, polaris.lat) == (by_id.long, by_id.lat)


@pytest.mark.parametrize(
    "name, swe_builtin_id, catalog_id, magnitude",
    [
        ("Spica", "alVir", "alfVir", 0.97),
        ("Revati", "zePsc", "zetPsc", 5.187),
        ("Pushya", "deCnc", "delCnc", 3.94),
    ],
)
def test_built_in_stars_resolve_to_the_catalog(
    name, swe_builtin_id, catalog_id, magnitude
):
    by_id = FixedStar(catalog_id)
    by_name = FixedStar(name, by_id.context)
    assert by_name.name() == name
    for star in (by_name, FixedStar(swe_builtin_id, by_id.context)):
        assert star.swe_id().lstrip(",") == catalog_id
        assert (star.long, star.dist_speed) == (by_id.long, by_id.dist_speed)
        assert star.magnitude() == magnitude
        assert star.rise().jd_number() == by_id.rise().jd_number()


def test_every_built_in_id_maps_to_a_catalog_id():
    ids = {fields[1] for _, fields in catalog()}
    assert set(const.swe_builtin_star_ids.values()) <= ids
    assert not set(const.swe_builtin_star_ids) & ids
