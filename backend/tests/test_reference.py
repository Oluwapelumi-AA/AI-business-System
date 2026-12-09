"""Reference data for onboarding."""

from __future__ import annotations


async def test_countries_include_launch_markets_with_currency_and_timezones(new_client):
    r = await new_client().get("/v1/reference/countries")
    assert r.status_code == 200
    by_code = {c["code"]: c for c in r.json()}
    expected = {"NG": "NGN", "GH": "GHS", "ZA": "ZAR", "KE": "KES", "CI": "XOF", "US": "USD", "GB": "GBP", "CA": "CAD"}
    for code, currency in expected.items():
        assert currency in [x["code"] for x in by_code[code]["currencies"]], code
        assert by_code[code]["timezones"], code
    assert by_code["NG"]["timezones"] == ["Africa/Lagos"]
    assert by_code["NG"]["currencies"][0]["minor_units"] == 2
    assert by_code["RW"]["signup_available"] is False
    assert by_code["NG"]["signup_available"] is True
    assert len(by_code) > 200
