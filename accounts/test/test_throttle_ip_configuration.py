from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache, caches
from django.core.cache.backends.locmem import LocMemCache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from accounts.throttles import ActivationConfirmIPThrottle, BaseIPThrottle

PEER = "198.51.100.1"  # a direct client that is not a trusted proxy
CLIENT = "203.0.113.7"  # the real client behind a proxy
PROXY_1 = "10.0.0.1"
PROXY_2 = "10.0.0.2"


class ProbeThrottle(BaseIPThrottle):
    """Minimal concrete throttle used only to inspect IP resolution."""

    rate = "1/hour"
    scope = "ip_probe"


def build_request(remote_addr, forwarded_for=None, **headers):
    """Build a DRF request with the given socket address and headers.

    Args:
        remote_addr: Value for ``REMOTE_ADDR`` (the immediate peer).
        forwarded_for: Optional ``X-Forwarded-For`` header value.
        **headers: Extra WSGI environ entries, such as ``HTTP_X_REAL_IP``.

    Returns:
        A DRF ``Request`` wrapping the built Django request.
    """
    environ = {"REMOTE_ADDR": remote_addr, **headers}
    if forwarded_for is not None:
        environ["HTTP_X_FORWARDED_FOR"] = forwarded_for
    return Request(APIRequestFactory().get("/", **environ))


def resolve_ident(proxies, remote_addr, forwarded_for=None, **headers):
    """Return the IP the throttle would use, for the given proxy setting.

    Args:
        proxies: Value of ``IPWARE_TRUSTED_PROXY_IPS`` for this call.
        remote_addr: Value for ``REMOTE_ADDR``.
        forwarded_for: Optional ``X-Forwarded-For`` header value.
        **headers: Extra WSGI environ entries.

    Returns:
        The identifier returned by ``BaseIPThrottle.get_ident``.
    """
    request = build_request(remote_addr, forwarded_for, **headers)
    with override_settings(IPWARE_TRUSTED_PROXY_IPS=proxies):
        return ProbeThrottle().get_ident(request)


class NoTrustedProxiesTest(SimpleTestCase):
    """Without trusted proxies, forged forwarding headers must not matter."""

    FORGED_HEADERS = {
        "x_forwarded_for": {"HTTP_X_FORWARDED_FOR": CLIENT},
        "x_forwarded_for_chain": {"HTTP_X_FORWARDED_FOR": f"{CLIENT}, {PROXY_1}"},
        "x_real_ip": {"HTTP_X_REAL_IP": CLIENT},
        "forwarded": {"HTTP_FORWARDED": f"for={CLIENT}"},
        "cf_connecting_ip": {"HTTP_CF_CONNECTING_IP": CLIENT},
        "true_client_ip": {"HTTP_TRUE_CLIENT_IP": CLIENT},
    }

    def test_forged_forwarding_headers_are_ignored(self):
        """The immediate peer is used for every "no proxies" setting value.

        An empty list, an empty tuple, and ``None`` all mean "no trusted
        proxy", so all three must ignore every forged header.
        """
        for empty_setting in ([], (), None):
            for name, headers in self.FORGED_HEADERS.items():
                with self.subTest(setting=repr(empty_setting), header=name):
                    ident = resolve_ident(empty_setting, PEER, **headers)
                    self.assertEqual(ident, PEER)

    @override_settings(IPWARE_TRUSTED_PROXY_IPS=[])
    def test_forged_headers_do_not_change_the_cache_key(self):
        """The throttle cache key is identical with or without forged headers."""
        throttle = ProbeThrottle()
        plain_key = throttle.get_cache_key(build_request(PEER), None)
        self.assertIn(PEER, plain_key)

        for name, headers in self.FORGED_HEADERS.items():
            with self.subTest(header=name):
                forged_key = throttle.get_cache_key(build_request(PEER, **headers), None)
                self.assertEqual(forged_key, plain_key)


class TrustedProxiesTest(SimpleTestCase):
    """With trusted proxies, only a valid chain may change the resolved IP."""

    def test_valid_proxy_chain_resolves_client_ip(self):
        """A well-formed chain through the trusted proxies returns the client."""
        cases = {
            "single_proxy": (
                [PROXY_1],
                PROXY_1,
                f"{CLIENT}, {PROXY_1}",
                CLIENT,
            ),
            "two_proxies": (
                [PROXY_1, PROXY_2],
                PROXY_2,
                f"{CLIENT}, {PROXY_1}, {PROXY_2}",
                CLIENT,
            ),
            "ipv6_client": (
                [PROXY_1],
                PROXY_1,
                f"2001:db8::1, {PROXY_1}",
                "2001:db8::1",
            ),
            "no_space_after_comma": (
                [PROXY_1],
                PROXY_1,
                f"{CLIENT},{PROXY_1}",
                CLIENT,
            ),
        }

        for name, (proxies, remote, forwarded_for, expected) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(
                    resolve_ident(proxies, remote, forwarded_for), expected
                )

    def test_untrusted_or_malformed_chains_fall_back_to_the_immediate_peer(self):
        """Chains that are not fully trusted resolve to ``REMOTE_ADDR``.

        Every case here comes from a trusted proxy (the peer), but its header
        is missing, malformed, incomplete, in the wrong order, or carries an
        extra forged hop. None of them may be used to pick the client IP.

        Note the ``client_without_proxy_hop`` case: a proxy that appends only
        the client address (and not its own) does not form a valid chain, so
        the proxy's own IP is used. Check how your real proxy builds the header.
        """
        cases = {
            "no_forwarding_header": ([PROXY_1], PROXY_1, None),
            "empty_header": ([PROXY_1], PROXY_1, ""),
            "garbage_header": ([PROXY_1], PROXY_1, "garbage"),
            "malformed_address_in_chain": ([PROXY_1], PROXY_1, f"not-an-ip, {PROXY_1}"),
            "client_without_proxy_hop": ([PROXY_1], PROXY_1, CLIENT),
            "unknown_last_hop": ([PROXY_1], PROXY_1, f"{CLIENT}, 192.0.2.5"),
            "extra_forged_hop": (
                [PROXY_1],
                PROXY_1,
                f"6.6.6.6, {CLIENT}, {PROXY_1}",
            ),
            "proxies_in_wrong_order": (
                [PROXY_1, PROXY_2],
                PROXY_2,
                f"{CLIENT}, {PROXY_2}, {PROXY_1}",
            ),
            "chain_missing_a_trusted_proxy": (
                [PROXY_1, PROXY_2],
                PROXY_2,
                f"{CLIENT}, {PROXY_1}",
            ),
        }

        for name, (proxies, remote, forwarded_for) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(
                    resolve_ident(proxies, remote, forwarded_for), remote
                )

    def test_forwarding_headers_ignored_when_peer_is_not_a_trusted_proxy(self):
        """A direct client cannot choose its IP by copying a trusted proxy.

        The peer (``REMOTE_ADDR``) is not a trusted proxy, but it sends a
        chain that ends with a trusted proxy address. The header looks valid
        but did not come from the proxy, so it must be ignored and the peer's
        own IP used. Otherwise an attacker could rotate fake client IPs to
        avoid every IP-based throttle.
        """
        for forged_client in ("6.6.6.6", "7.7.7.7", CLIENT):
            with self.subTest(forged_client=forged_client):
                ident = resolve_ident(
                    [PROXY_1], PEER, f"{forged_client}, {PROXY_1}"
                )
                self.assertEqual(ident, PEER)


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "accounts-throttle-ip-config-tests",
        }
    },
    IPWARE_TRUSTED_PROXY_IPS=[],
)
class ThrottleIpIntegrationTest(TestCase):
    """Test IP resolution through a real throttled endpoint and test isolation.

    The public activation-confirm endpoint is used because it needs no
    authentication and is limited only by ``ActivationConfirmIPThrottle``.
    An invalid token is sent, so every allowed request returns 400.
    """

    def setUp(self):
        """Resolve the URL and the limit, and start with an empty cache."""
        self.url = reverse("activation-confirm", kwargs={"token": "invalid-token"})
        self.limit = ActivationConfirmIPThrottle().num_requests
        cache.clear()

    def tearDown(self):
        """Clear throttle state after each test."""
        cache.clear()

    def _get(self, remote_addr, **headers):
        """GET the endpoint from the given peer IP with extra headers."""
        return self.client.get(self.url, REMOTE_ADDR=remote_addr, **headers)

    def _exhaust(self, remote_addr, **headers):
        """Send ``limit`` allowed requests and check each one is not throttled."""
        for _ in range(self.limit):
            response = self._get(remote_addr, **headers)
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_rotating_forged_headers_cannot_bypass_the_throttle(self):
        """With no trusted proxies, changing ``X-Forwarded-For`` does not help."""
        for index in range(self.limit):
            response = self._get(PEER, HTTP_X_FORWARDED_FOR=f"203.0.113.{index}")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        blocked = self._get(PEER, HTTP_X_FORWARDED_FOR="203.0.113.250")
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_untrusted_peer_cannot_bypass_throttle_with_a_forged_proxy_chain(self):
        """Proxies are configured, but the peer is not one of them.

        The peer rotates fake client IPs and appends a trusted proxy address
        each time. All requests must still count against the peer's own IP.
        """
        with self.settings(IPWARE_TRUSTED_PROXY_IPS=[PROXY_1]):
            for index in range(self.limit):
                response = self._get(
                    PEER, HTTP_X_FORWARDED_FOR=f"6.6.6.{index}, {PROXY_1}"
                )
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

            blocked = self._get(PEER, HTTP_X_FORWARDED_FOR=f"6.6.6.250, {PROXY_1}")
            self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_clients_behind_a_trusted_proxy_are_throttled_separately(self):
        """Each real client behind the proxy gets its own limit, not the proxy's."""
        with self.settings(IPWARE_TRUSTED_PROXY_IPS=[PROXY_1]):
            self._exhaust(PROXY_1, HTTP_X_FORWARDED_FOR=f"{CLIENT}, {PROXY_1}")

            blocked = self._get(PROXY_1, HTTP_X_FORWARDED_FOR=f"{CLIENT}, {PROXY_1}")
            self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            other_client = self._get(
                PROXY_1, HTTP_X_FORWARDED_FOR=f"203.0.113.8, {PROXY_1}"
            )
            self.assertEqual(other_client.status_code, status.HTTP_400_BAD_REQUEST)

    def test_throttle_window_expires_without_waiting(self):
        """A fake clock replaces ``time.time``, so no test ever sleeps.

        After the limit is reached the next request is blocked with a valid
        ``Retry-After`` header. Moving the fake clock past the window makes
        requests succeed again.
        """

        class FakeClock:
            """Callable clock whose time only moves when the test says so."""

            def __init__(self, now):
                self.now = now

            def __call__(self):
                return self.now

            def advance(self, seconds):
                self.now += seconds

        clock = FakeClock(now=1_000_000.0)

        with patch.object(ActivationConfirmIPThrottle, "timer", clock):
            self._exhaust(PEER)

            blocked = self._get(PEER)
            self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
            self.assertTrue(0 < int(blocked["Retry-After"]) <= 3600)

            clock.advance(3601)

            allowed_again = self._get(PEER)
            self.assertEqual(allowed_again.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cache_backend_is_isolated_in_memory(self):
        """Throttle state lives in a private in-memory cache, not a shared one."""
        self.assertIsInstance(caches["default"], LocMemCache)
        self.assertEqual(
            settings.CACHES["default"]["LOCATION"], "accounts-throttle-ip-config-tests"
        )

    def test_clearing_the_cache_resets_throttle_state(self):
        """Tests reset throttling by clearing the cache, never by waiting."""
        self._exhaust(PEER)
        blocked = self._get(PEER)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        cache.clear()

        after_clear = self._get(PEER)
        self.assertEqual(after_clear.status_code, status.HTTP_400_BAD_REQUEST)
