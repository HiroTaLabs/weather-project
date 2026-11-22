# ADMIN AND URL INTEGRATION
# [ ] CustomUser, Profile, and City admin pages load for staff users.
# [ ] Non-staff users cannot access the admin site.
# [ ] Account URL names resolve to the intended views; unknown paths return 404.

# THROTTLE/IP CONFIGURATION
# [ ] Without trusted proxies, forged forwarding headers do not change the IP key.
# [ ] With configured trusted proxies, a valid proxy chain resolves the client IP.
# [ ] Untrusted or malformed proxy chains fall back to the immediate peer IP.
# [ ] Throttle tests use an isolated cache and do not depend on wall-clock waits.
