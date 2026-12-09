"""Public reference data used by onboarding: countries with their currencies and time zones.

Sources: ISO 3166-1 (pycountry), CLDR via Babel (country names, current legal
tender, currency names and minor units), IANA time zones (pytz country map,
filtered to zones this server knows).
"""

from __future__ import annotations

from functools import lru_cache

import pycountry
import pytz
from babel import Locale
from babel.numbers import get_currency_name, get_currency_precision, get_territory_currencies
from fastapi import APIRouter
from pydantic import BaseModel

from app.modules.tenancy import reference

router = APIRouter(prefix="/v1/reference", tags=["reference"])


class CurrencyOut(BaseModel):
    code: str
    name: str
    minor_units: int


class CountryOut(BaseModel):
    code: str
    name: str
    currencies: list[CurrencyOut]
    timezones: list[str]
    signup_available: bool


@lru_cache
def _countries() -> list[CountryOut]:
    names = Locale("en").territories
    out: list[CountryOut] = []
    for c in pycountry.countries:
        code = c.alpha_2
        currencies = [
            CurrencyOut(code=cur, name=get_currency_name(cur, locale="en"), minor_units=get_currency_precision(cur))
            for cur in get_territory_currencies(code)
            if reference.is_currency(cur)
        ]
        zones = [z for z in pytz.country_timezones.get(code, []) if reference.is_timezone(z)]
        if not currencies or not zones:
            continue  # uninhabited territories and similar
        out.append(
            CountryOut(
                code=code,
                name=names.get(code, c.name),
                currencies=currencies,
                timezones=zones,
                signup_available=code not in reference.SIGNUP_BLOCKED_COUNTRIES,
            )
        )
    return sorted(out, key=lambda x: x.name)


@router.get("/countries", response_model=list[CountryOut])
async def countries() -> list[CountryOut]:
    return _countries()
