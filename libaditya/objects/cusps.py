# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Ninth House Studios LLC

#    This file is part of libaditya.
#
#    Copyright (c) 2025 Josh Harper <humanhaven@substack.com>
#
#    libaditya is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.
#
#    libaditya is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with libaditya.  If not, see <https://www.gnu.org/licenses/>.

from libaditya import _swe as swe

from .longitude import Longitude
from .context import EphContext

from libaditya import constants as const
from libaditya import utils
from libaditya.custom_ayanamsa import apply_sid_mode


class Cusp(Longitude):
    def __init__(
        self, longitude, amsha, speed, number, context=EphContext(), *, angle_index=None
    ):
        self.context = context
        self.angle_index = angle_index
        self.hsys = self.context.hsys.encode()
        self.location = self.context.location
        self.timeJD = self.context.timeJD
        self.jd = self.timeJD.jd
        self.system = self.context.sysflg  # if it is sidereal or sidereal topocentric
        self.hname = swe.house_name(self.hsys)
        self._ayanamsa = self.context.ayanamsa
        super().__init__(longitude, amsha, self.context)
        #        self.longituDE = longitude # a Longitude class
        #        self.long = self.longituDE.amsha_raw_longitude()
        #        self._amsha = self.longituDE.amsha()
        self.daily_speed = speed
        self._cusp_index = number - 1
        self._number = number
        self.cusp_name = f"Cusp {self._number}"
        from .nakshatras import Nakshatra

        self._nakshatra = Nakshatra(self)

    def __str__(self):
        return self.cusp_name + " at " + str(self.longitude()) + "\n"

    def __repr__(self):
        return f"{self.cusp_name} {self.ecliptic_longitude()} {self.amsha()} {self.amsha_longitude()} {self.ayanamsa()}"

    def name(self):
        return self.cusp_name

    def identity(self):
        return self.name()

    def number(self):
        return self._number

    def ayanamsa(self):
        return self._ayanamsa

    def cusp_index(self):
        return self._cusp_index

    def speed(self):
        if self.context.toround[0]:
            return round(self.daily_speed, self.context.toround[1])
        else:
            return self.daily_speed

    def hourly_motion(self):
        if self.context.toround[0]:
            return round(self.speed() / 24, self.context.toround[1])
        else:
            return self.speed() / 24

    def table_row(self):
        """
        get table row for cusp n
        """
        return (
            [f"{self.number()}"]
            + [self.longitude()]
            + [self.nakshatra_name()]
            + [self.nakshatra().elapsed()]
            + [self.hourly_motion()]
            + [self.speed()]
        )

    def house_system(self):
        return self.hname

    def object_type(self):
        return "Cusp"

    def nakshatra(self):
        return self._nakshatra

    def nakshatra_name(self):
        return self._nakshatra.nakshatra()


class Cusps:
    """
    calculate house cusps for a certain place lat,long (NE both positive)
    with a certain house system hsys at a time JulianDay
    hsys is a letter; swisseph actually needs it as a byte, so it is encoded
    with utf-8

    Cusps.__init__() takes care of the encoding

    Campanus is the default house system, 'C'
    """

    def __init__(self, context=EphContext(), cusps=None):
        self.context = context
        self.hsys = self.context.hsys.encode()
        self.location = self.context.location
        self.timeJD = self.context.timeJD
        self.jd = self.timeJD.jd
        self.system = self.context.sysflg  # if it is sidereal or sidereal topocentric
        self.hname = swe.house_name(self.hsys)
        self.ayanamsa = self.context.ayanamsa
        if cusps == None:
            self.cusps, self.ascmc, self.ascmcspeed = (
                self.init_cusps()
            )  # a 12 tuple of cusp points
            self._armc = self.ascmc[2]
        else:
            # this is for varga cusps, where we call this constructor with a list of Cusp classes ("cusps") that have the right cusps in them
            self.cusps = cusps
            self._armc = 0
        from .nakshatras import Nakshatras

        self._nakshatras = Nakshatras(self, self.context)

    def __iter__(self):
        return iter(self.cusps)

    def __getitem__(self, n):
        """
        n-1 so that we can pass the cusp number, e.g., 1
        """
        return self.cusps[n - 1]

    def ascendant(self):
        """The actual rising angle, independently of the first house boundary."""
        return Cusp(
            self.ascmc[0], 1, self.ascmcspeed[0], 1, context=self.context, angle_index=0
        )

    def armc(self):
        """
        right ascension of the midheaven
        """
        return self._armc

    def closest_cusp(self, longitude):
        """
        return the cusp that is closest to longitude
        longitude can be float or Planet
        """
        if not isinstance(longitude, float) and not isinstance(longitude, int):
            longitude = longitude.amsha_longitude()
        dists = {}
        for cusp in self:
            # circular angular distance: a cusp at 1 deg is 2 deg from a point at
            # 359 deg, not 358 -- plain subtraction misranks cusps across the 0/360 wrap
            dist = abs(cusp.amsha_longitude() - longitude) % 360
            if dist > 180:
                dist = 360 - dist
            dists[cusp.number()] = dist
        dists = {k: v for k, v in sorted(dists.items(), key=lambda item: item[1])}
        return list(dists)[0]

    def init_cusps(self):
        """
        find our house cusps
        cusps will be a 12-tuple with cusps 1-12
        """
        flag = 0
        # added to the tropical cusps, for frames swe does not have
        offset = None
        # Sidereal iff the SIDEREAL flag is present: plain sidereal or
        # sidereal+topocentric — same discriminator as Planet.init_coords. The old
        # test (== FLG_SIDEREAL or == FLG_TOPOCTR) wrongly siderealized pure
        # topocentric charts and missed sidereal-topocentric ones. Equality (not a
        # bitmask) because the draconic sysflg is negative and would falsely match.
        if self.system == swe.FLG_SIDEREAL or self.system == (
            swe.FLG_SIDEREAL | swe.FLG_TOPOCTR
        ):
            if self.ayanamsa in (99, 100):
                # Vedanga Jyotisha: Swiss Ephemeris has no sid mode for 99/100. Compute
                # TROPICAL cusps (flag stays 0) and apply the ecliptic solstice offset
                # below, matching the planet path and the nakshatra frame
                # (SPEC-KUTA-AYA-001 3.3).
                offset = utils.vedanga_ecliptic_aval(self.jd)
            elif self.ayanamsa == 98:
                flag = swe.FLG_SIDEREAL
                swe.set_sid_mode(36)
            else:
                flag = swe.FLG_SIDEREAL
                apply_sid_mode(self.ayanamsa)
        elif self.system == const.DRAC:
            offset = -self.context.draconic_node()
        cusps, ascmc, speeds, ascmcspeeds = swe.houses_ex2(
            self.jd, self.location.lat, self.location.long, self.hsys, flag
        )
        if offset is not None:
            cusps = tuple((c + offset) % 360.0 for c in cusps)
            # Shift every ecliptic-longitude ascmc entry into the same frame
            # (0=Asc, 1=MC, 3=Vertex, 4=equatorial asc, 5/6=co-ascendants,
            # 7=polar asc). ARMC (index 2, used as self._armc) is sidereal time in
            # degrees, not an ecliptic longitude — leave it untouched.
            ascmc = tuple(
                v if i == 2 else (v + offset) % 360.0 for i, v in enumerate(ascmc)
            )
            if self.hsys == b"W":
                # Whole Sign cusps are sign boundaries of the frame they are in.
                # Shifting the tropical ones leaves them partway
                # into a sign, and cusp 1 can land in the sign before the
                # Ascendant's: rebuild them from the shifted Ascendant.
                first = (ascmc[0] // 30.0) * 30.0
                cusps = tuple((first + 30.0 * n) % 360.0 for n in range(12))
            elif self.hsys == b"N":
                # house 1 is the first sign of the frame, whatever the Ascendant
                cusps = tuple(30.0 * n for n in range(12))
        retcusps = []
        for n, cusp in enumerate(cusps):
            retcusps.append(
                Cusp(
                    longitude=cusp,
                    amsha=1,
                    speed=speeds[n],
                    number=n + 1,
                    context=self.context,
                )
            )
        return retcusps, ascmc, ascmcspeeds

    def __str__(self):
        from prettytable import PrettyTable

        output = PrettyTable()
        output.field_names = [
            "Cusp",
            "Longitude",
            "Nakshatra",
            "Elapsed",
            "Hourly Motion",
            "Daily Motion",
        ]
        output.align["Cusp"] = "r"
        output.align["Longitude"] = "l"
        output.align["Nakshatra"] = "r"
        output.align["Elapsed"] = "r"
        output.align["Hourly Motion"] = "r"
        output.align["Daily Motion"] = "r"

        for cusp in self.cusps:
            output.add_row(cusp.table_row())

        if self.context.print_nakshatras:
            ret = output.get_string(
                fields=[
                    "Cusp",
                    "Longitude",
                    "Nakshatra",
                    "Elapsed",
                    "Hourly Motion",
                    "Daily Motion",
                ]
            )
        else:
            ret = output.get_string(
                fields=["Cusp", "Longitude", "Hourly Motion", "Daily Motion"]
            )

        return self.mkheader() + ret

    def mkheader(self):
        """
        the function swe.houses(time,lat,long,hsys) take lat first
        """
        draconic = "Draconic " if self.context.sysflg == const.DRAC else ""
        sidereal = "Sidereal " if self.context.sysflg == const.SID else ""
        place = f"{draconic}{sidereal}Cusps for\n{self.location}\n"
        circle = f"{const.circle_name(self.context.circle)}\n"
        time = f"{self.timeJD}\n"
        sys = f"Using {self.hname} house system\n"
        ayanamsa = ""
        if self.context.sysflg == const.SID:
            # for sidereal signs we actually use swisseph 36
            # dhruva equatorial is only for nakshatras
            if self.ayanamsa == 98:
                ayanamsa += f"{const.ayanamsa_name(36)} ayanamsa for cusps\n"
                ayanamsa += f"{const.ayanamsa_name(98)} ayanamsa for nakshatras\n"
            else:
                ayanamsa += f"{const.ayanamsa_name(self.ayanamsa)} ayanamsa\n"
        else:
            ayanamsa = f"Using {const.ayanamsa_name(self.ayanamsa)} ayanamsa\n"
        return place + circle + time + sys + ayanamsa

    def house_system(self):
        return self.hname

    def lagna(self):
        """returns ecliptic longitude of lagna"""
        return self.cusps[0]

    def ic(self):
        return self.cusps[3]

    def descendant(self):
        return self.cusps[6]

    def mc(self):
        return self.cusps[9]

    def nakshatras(self):
        return self._nakshatras
