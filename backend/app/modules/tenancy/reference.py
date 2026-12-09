"""Reference data validation: ISO 3166-1 countries, ISO 4217 currencies, IANA time zones.

No country is hard-coded as a default. Which countries may sign up is controlled
by ``SIGNUP_BLOCKED_COUNTRIES`` until the per-country capability registry
(Phase 2) replaces it.
"""

from __future__ import annotations

import re
import zoneinfo
from functools import lru_cache

import pycountry

# Rwanda: the data protection law defaults to in-country storage of personal data; sign-ups
# stay closed until a hosting authorisation or local hosting is arranged (decision D6).
SIGNUP_BLOCKED_COUNTRIES: frozenset[str] = frozenset({"RW"})

_LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Z]{2})?$")


@lru_cache
def _country_codes() -> frozenset[str]:
    return frozenset(c.alpha_2 for c in pycountry.countries)


@lru_cache
def _currency_codes() -> frozenset[str]:
    return frozenset(c.alpha_3 for c in pycountry.currencies)


@lru_cache
def _timezones() -> frozenset[str]:
    return frozenset(zoneinfo.available_timezones())


def is_country(code: str) -> bool:
    return code in _country_codes()


def is_currency(code: str) -> bool:
    return code in _currency_codes()


def is_timezone(name: str) -> bool:
    return name in _timezones()


def is_language_tag(tag: str) -> bool:
    return bool(_LANG_RE.match(tag))
