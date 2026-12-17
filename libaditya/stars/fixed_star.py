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

from libaditya import constants as const
from libaditya import utils
from libaditya.custom_ayanamsa import apply_sid_mode

from libaditya.objects import Longitude, CelestialObject, EphContext

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # annotation only: importing it for real pulls in requests (the
    # stellarium extra) for every Chart
    from libaditya.stars.stellarium import Stellarium


def correct_nomen_name(swe_id):
    # take care of cases like ,And14
    # the proper nomen name is ,14And
    # these is only for names that have numbers in them
    if "," in swe_id:
        # remove initial comma if there
        swe_id = swe_id[1:]
    # swe's own name for a star that our sefstars.txt calls something else
    swe_id = const.swe_builtin_star_ids.get(swe_id, swe_id)
    # the next lines transform a Flamsteed designation of Namennn to nnnName, where there are 1-3 n's in [0,9]
    #    if swe_id[-3:].isnumeric():
    #        return ","+swe_id[-3:]+swe_id[:-3]
    #    if swe_id[-2:].isnumeric():
    #        if swe_id[-2:] == "00":
    #            # for GCRS00
    #            return ","+swe_id
    #        return ","+swe_id[-2:]+swe_id[:-2]
    #    if swe_id[-1:].isnumeric():
    #        return ","+swe_id[-1:]+swe_id[:-1]
    # make sure there is a comma for swe
    return "," + swe_id


def apply_star_sid_mode(ayanamsa):
    """apply_sid_mode with the 98->36 remap that planets and cusps also make"""
    apply_sid_mode(36 if ayanamsa == 98 else ayanamsa)


# if you want a Stellarium star
# include "st:" at the beginning of swe_id
# and pass "rc", a stars.stellarium.stellarium.Stellarium instance, which is the connection to Stellarium


class FixedStar(CelestialObject, Longitude):
    """
    initialize a FixedStar through the Swiss Ephemeris
    all available stars are listed in libaditya/ephe/sefstars.txt
    swe_id must be the "nomenclature" name
    each star has a one-line entry in sefstars.txt
    the nomenclature name is the second entry, e.g.,:
    Alpha Canis Majoris,alfCMa,ICRS,06,45,08.91728,-16,42,58.0171,-546.01,-1223.07,-5.50,379.21,-1.46

    alfCMa is the "nomenclature" name that you should use to initialize FixedStar

    in the original sefstars.txt, the first field is a "traditional" name, in this case Sirius
    the swe fixed star function can "search" this field. So if it doesn't find a star based on the nomenclature name, then it
    will find the first star the matches what was input

    you can call FixedStar this way
    right now, all the "traditional" names have been change to long form forms of the nomenclature names

    most of the nomenclature names are the Bayer designation, which consists of a greek letter and a Latin gentitive for the constellation
    some other designations are used as the swe_id/nomenclature name, and these expand to long form names as well, e.g., "HIP" into "Hipparcos Catalogue"

    in sefstars.txt, there is now a line above each star entry that contains other names of this star
    so a complete entry looks like this:

    #0# alfCMa,  Alpha Canis Major,  Sirius,  HIP 32349
    Alpha Canis Majoris,alfCMa,ICRS,06,45,08.91728,-16,42,58.0171,-546.01,-1223.07,-5.50,379.21,-1.46

    soon, FixedStar will parse the names of the info line that begins with #0# and add those names to itself,
    which will be retrievable through FixedStar().other_names()
    and maybe there will be a way to initialize FixedStar through the use of those names, but not right now

    stars can be added by using the script libaditya/ephe/make_swe_star.py
    """

    def __init__(
        self,
        swe_id: str,
        context: EphContext = EphContext(),
        rc: "Stellarium" = None,
        swe_string="",
    ):
        self.context = context
        self.system = self.context.sysflg
        self.sysflg = self.context.swe_sysflg() | swe.FLG_SPEED
        self._other_names = ""
        self._swe_string = swe_string
        # swe_id is the nomenclature name of the star
        # can pass it with or without comma
        self._stellarium = False
        if "st:" in swe_id:
            # swe_id = "st:Omi Tau"
            # or "st: HIP 19500"
            # indicates this is a stellarium star
            self._swe_id = swe_id.split(":")[1].strip()
            self._stellarium = True
            # called "rc", but is not a stellarium.remote_control.RemoteControl object
            # it is a Stellarium object initialized by someone else to get this information
            # initialized by the TheStars()
            self.rc = rc
            # now initialize all of the information
            self.init_Stellarium()
            super().__init__(self.long, 1, context)
            # done with this __init__
            return
        self._swe_id = correct_nomen_name(swe_id)
        builtin_name = None
        try:
            # if it works, the swe_id is valid
            swe.fixstar2_ut(self._swe_id, self.context.timeJD.jd_number())
        except:
            # if not, assume it is a search
            # so remove "," from beginning, add "%" to end for wildcard
            self._swe_id = self._swe_id[1:] + "%"
            name, found_id = swe.fixstar2_ut(
                self._swe_id, self.context.timeJD.jd_number()
            )[1].split(",")
            if found_id in const.swe_builtin_star_ids:
                # swe used its built-in record; use the one in sefstars.txt instead,
                # but keep the name that was searched for
                builtin_name = name
                self._swe_id = const.swe_builtin_star_ids[found_id]
        # self._coords is a 6-tuple
        # will be unpacked into FixedStar.longitude(), etc., for each value in the tuple
        (
            (
                self.long,
                self.lat,
                self.dist,
                self.long_speed,
                self.lat_speed,
                self.dist_speed,
            ),
            self._name,
            self._retflags,
        ) = self.init_coords()
        self.dist_ly = 0  # convert self.dist in AUs to LYs
        self._name, self.returned_swe_id = self._name.split(",")
        if builtin_name is not None:
            self._name = builtin_name
        (
            self._right_ascension,
            self._declination,
            self._equatorial_distance,
            _,
            _,
            _,
        ) = swe.fixstar2_ut(
            self.swe_id(), self.context.timeJD.jd_number(), swe.FLG_EQUATORIAL
        )[0]
        if "%" in self._swe_id:
            self._swe_id = self.returned_swe_id
        self.attributes = {"constellation": "n/a"}
        # now that we know which star this is, make sure it has the right swe_id()
        # super() means Longitude. CelestialObject is a Mixin and has no __init__ method of its own
        # it is basically just a holder for shared code between Planet and FixedStar
        # ...things that apply to both of them as CelestialObjects
        super().__init__(self.long, 1, context)

    def init_coords(self):
        loc = self.context.location.swe_location()
        # the if statements are returnless statements that initialize swe
        # sysflg is definited in __init__; it is context.swe_sysflg() + swe.FLG_SPEED
        # so that we always get the speed
        sysflg = self.sysflg
        offset = None
        if self.system == const.SID or self.system == (const.SID | const.TOPO):
            if self.ayanamsa() in (99, 100):
                # Vedanga Jyotisha has no swe sid mode: calculate tropical and
                # shift, as Planet and Cusps do
                sysflg &= ~swe.FLG_SIDEREAL
                offset = utils.vedanga_ecliptic_aval(self.context.timeJD.jd_number())
            else:
                # swe keeps the last sid mode set on this thread, so always set ours
                apply_star_sid_mode(self.ayanamsa())
        if self.system == const.TOPO or self.system == (const.SID | const.TOPO):
            swe.set_topo(loc[0], loc[1], loc[2])
        coords, name, retflags = swe.fixstar2_ut(
            self.swe_id(), self.context.timeJD.jd_number(), sysflg
        )
        coords = (*coords[:5], self._geometric_distance_speed())
        if self.system == const.DRAC:
            offset = -self.context.draconic_node()
        if offset is not None:
            coords = utils.shift_coords(coords, offset)
        return coords, name, retflags

    def _geometric_distance_speed(self):
        """
        radial velocity of the star relative to the observer, in AU/day

        the distance speed swe returns by default is differenced from positions at the
        star's full distance while correcting for light deflection and aberration; that
        leaves rounding noise which grows with distance and swamps the real value for
        far stars (SgrA*). neither correction changes the distance, so leave them out.
        J2000 and NONUT are needed too: rotating to the equator of date adds error again
        """
        observer = self.sysflg & (const.HELIO | const.BARY | const.TOPO)
        return swe.fixstar2_ut(
            self.swe_id(),
            self.context.timeJD.jd_number(),
            observer
            | swe.FLG_SPEED
            | swe.FLG_NOABERR
            | swe.FLG_NOGDEFL
            | swe.FLG_J2000
            | swe.FLG_NONUT
            | swe.FLG_EQUATORIAL,
        )[0][5]

    def __eq__(self, fs2):
        """
        are these the same kind of object?
        they could both be Aldebaran but 4000 years apart; they would still be == with this function
        """
        return self.swe_id() == fs2.swe_id()

    def other_names(self):
        return self._other_names

    def retflags(self):
        self._retflags

    # longitude is taken care of by inheritor, Longitude

    def name(self):
        return self._name

    def stellarium(self):
        return self._stellarium

    def swe_id(self):
        return self._swe_id

    def identity(self):
        return self.swe_id()

    def magnitude(self):
        return swe.fixstar2_mag(self.swe_id())[0]

    def init_Stellarium(self):
        """
        self.swe_id() should be a valid stellarium object, probably HIP

        need to deal with sidereal in here, so we only get the ecliptic longitude
        """
        try:
            self.rc.change_context(self.context)
            info = self.rc.info(self.swe_id())
        except:
            print("Stellarium not available...")
            return
        self.long = info["elong"]
        if self.system == const.DRAC:
            self.long = (self.long - self.context.draconic_node()) % 360
        self.lat = info["elat"]
        try:
            self.dist = info["distance-ly"]
        except:
            self.dist = 0
        self.dist_ly = self.dist
        self.long_speed = self.lat_speed = self.dist_speed = 0
        self._name = info["name"]
        self._right_ascension = info["ra"]
        self._declination = info["dec"]
        self._equatorial_distance = self.dist
        self._altitude = info["altitude"]
        self._azimuth = info["azimuth"]
        # these will be in local time, so think about time switching?
        # make FixedStar.rise() which will catch Stellarium stars, if not, send them to CelestialObject.rise()
        self._rise = info["rise"]
        self._set = info["set"]
        self._info = info
        return

    def info(self):
        return self._info
