from unittest.mock import patch
from django.core.cache import cache


class NoNetworkMixin:
    """Block outgoing requests in test classes that use this mixin.

    Place the mixin before a Django test case class in the inheritance list,
    for example ``class MyTests(NoNetworkMixin, SimpleTestCase)``. The patch is
    automatically stopped through Django's ``addCleanup`` mechanism.
    """

    def setUp(self):
        """Install a guard that fails immediately if code attempts HTTP I/O."""
        super().setUp()
        self._network_patcher = patch(
            "requests.Session.request",
            side_effect=AssertionError("Unexpected network call in test"),
        )
        self._network_patcher.start()
        self.addCleanup(self._network_patcher.stop)
        self.addCleanup(cache.clear)
