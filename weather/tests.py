# weather/test/test_units.py
# [ ] celsius_to_fahrenheit: 0 -> 32, 100 -> 212, -40 -> -40, negative and decimals.
# [ ] ms_to_mph: 0 -> 0, 10 -> 22.37.
# [ ] convert_temperature / convert_wind_speed: metric returns the same value.
# [ ] Both converters keep None as None for both unit systems.
# [ ] UnitSystem has exactly metric and imperial.
# [ ] UNIT_LABELS has an entry for every UnitSystem member.

# weather/test/test_exception_handler.py
# [ ] Each provider error maps to its status: Timeout 504, Unavailable 503,
#     RateLimited 503, Auth 502, BadResponse 502, unknown subclass 502.
# [ ] 503 responses carry Retry-After: 60.
# [ ] Body uses the generic message and never includes the provider's message
#     (raise ProviderAuthError("secret") -> "secret" not in response).
# [ ] Dict bodies get a status_code field.
# [ ] [regression] ValidationError with a list or string body does not crash.
# [ ] Non-provider DRF errors (404, 401) keep their status.
# [ ] ProviderAuthError logs at ERROR, other provider errors at WARNING (assertLogs).
# [ ] The handler is configured in REST_FRAMEWORK["EXCEPTION_HANDLER"].

# weather/test/test_client.py   (HTTP mocked)
# [ ] Empty api_key raises ProviderAuthError; trailing slash on base_url is stripped.
# [ ] get_current_weather calls /weather and get_forecast calls /forecast with
#     lat, lon, units=metric, appid, and the configured timeout.
# [ ] A 200 JSON object is returned as a dict.
# [ ] Status mapping (subTest): 401/403 Auth; 429 RateLimited; 400/404 BadResponse;
#     500/502/503/504 Unavailable; an unexpected status (e.g. 418) BadResponse.
# [ ] requests.Timeout -> ProviderTimeout; ConnectionError -> ProviderUnavailable.
# [ ] Invalid JSON and a JSON list (not an object) -> ProviderBadResponse.
# [ ] [regression] Exception messages never contain the API key or the URL, and the
#     timeout/connection errors have no __cause__ (raised "from None").
# [ ] Session retry config: total=max_retries, status_forcelist 500/502/503/504,
#     GET only (inspect session.get_adapter(...).max_retries; no sleeping).
# [ ] "with" closes the session, also when the body raises; close() can be repeated.
# [ ] get_weather_client returns the same instance, and cache_clear gives a new one.
# [ ] Missing/empty OPENWEATHER_API_KEY raises ProviderAuthError (not AttributeError)
#     and the failure is not cached.

# weather/test/test_normalizers.py   (real fixtures)
# [ ] Current: full fixture -> exact expected dict (ISO "Z" timestamps, timezone_offset,
#     sunrise/sunset, values still metric).
# [ ] Current: city name comes from the database City, not from the provider.
# [ ] Current: missing wind, visibility, sunrise, sunset -> None, no error.
# [ ] Current: missing/empty weather, main, main.temp, dt, timezone (subTest) and wrong
#     types -> ProviderBadResponse with a generic message.
# [ ] cached flag is passed through to source.cached.
# [ ] _to_iso_utc(0) == "1970-01-01T00:00:00Z" (ends with Z, no "+00:00").
# [ ] Forecast: N raw entries -> N items, in order, with all expected keys.
# [ ] Forecast: rain/snow missing or None -> 0.0; present -> rounded to 2 decimals;
#     precipitation_mm is their sum; pop missing -> 0.0.
# [ ] Forecast: empty list -> items == [] (valid).
# [ ] [regression] Forecast: missing city.timezone -> ProviderBadResponse (no silent 0).
# [ ] Forecast: sunrise/sunset only in city.sun (missing -> None); items have no "sun".
# [ ] Forecast: missing city, list, or required entry fields -> ProviderBadResponse.

# weather/test/test_services.py   (patch get_weather_client)
# [ ] get_current_weather / get_forecast call the client with city.lat and city.lon
#     and return the normalized result.
# [ ] Provider exceptions propagate unchanged (the service does not swallow them).

# weather/test/test_serializers.py
# [ ] Query: valid city returns a City instance (not an id).
# [ ] Query: missing, unknown, and non-numeric city -> error under "city".
# [ ] Query: invalid units -> error under "units".
# [ ] [regression] Query: omitted units is absent from validated_data (no default),
#     so the profile preference can apply.
# [ ] Current: metric leaves values unchanged; imperial converts all four temperatures
#     and wind speed, rounded to 1 decimal; pressure, visibility, direction unchanged.
# [ ] Current: wind speed None stays None; context units None falls back to metric.
# [ ] Current and Forecast: units block has system, temperature, wind_speed labels
#     and system serializes as a plain string in JSON.
# [ ] Current and Forecast: the input dict is not mutated.
# [ ] [regression] Forecast: every item is converted with its own values and keeps
#     its wind direction.
# [ ] Forecast: empty items -> [] and the units block is still present.

# weather/test/test_views.py   (service mocked at weather.views)
# Run each case for both endpoints (current-weather, forecast-weather) with subTest.
# [ ] URL names reverse to /api/weather/current/ and /api/weather/forecast/ and
#     resolve to the right views.
# [ ] 200 with the expected top-level keys, for an anonymous user.
# [ ] 400 with the right error key for missing/unknown/non-numeric city and invalid
#     units; the service is not called (assert_not_called).
# [ ] Unit priority: anonymous default metric; units=imperial converts; profile F
#     without units -> imperial;
#     profile F with units=metric -> metric;
#     profile C -> metric.
# [ ] The same works with a JWT Bearer token, not only a session login.
# [ ] POST/PUT/PATCH/DELETE -> 405.
# [ ] Every provider error raised by the service -> mapped status through the real
#     URL (502/503 with Retry-After/504), generic body, no key or provider text.
# [ ] assertNumQueries: anonymous = 1 (the city). Record the exact number for an
#     authenticated user and keep it as a guard.

# weather/test/test_weather_flow.py   (end-to-end, HTTP mocked with the real fixtures)
# [ ] Current: view -> service -> client -> normalizer -> serializer returns the
#     expected JSON (golden test), for metric and imperial.
# [ ] Forecast: same, including the item count and city.sun.
# [ ] The outgoing request has the right path, lat/lon from the City, units=metric.
# [ ] A provider 401, 429, 500, and a timeout each produce the mapped API status.

# locations/test/test_city_list.py   (if not already covered)
# [ ] Results are paginated (page_size 20) and ordered by name, id.
# [ ] ?search=teh matches by name prefix, case-insensitive; no match -> empty results.
# [ ] geoname_id is not in the output.
# [ ] Anonymous access works; the list runs in 2 queries (count + page).
