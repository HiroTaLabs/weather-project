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
