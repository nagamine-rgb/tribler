from unittest.mock import AsyncMock, Mock, patch

from ipv8.test.base import TestBase
from ipv8.test.REST.rest_base import MockRequest, response_to_json

from tribler.core.restapi.remote_access import RemoteAccessEndpoint, find_tailscale_addresses, is_tailscale_address
from tribler.core.restapi.rest_endpoint import HTTP_BAD_REQUEST
from tribler.test_unit.mocks import MockTriblerConfigManager


class RemoteAccessRequest(MockRequest):
    """
    A MockRequest with a JSON body and a remote address.
    """

    def __init__(self, json_content: dict, remote: str = "127.0.0.1") -> None:
        """
        Create a new request.
        """
        super().__init__("/api/remote_access", "POST")
        self.json_content = json_content
        self._remote = remote

    @property
    def remote(self) -> str:
        """
        The address the request came from.
        """
        return self._remote

    async def json(self) -> dict:
        """
        Get the json contents of this request.
        """
        return self.json_content


class TestRemoteAccess(TestBase):
    """
    Tests for phone access over Tailscale.
    """

    def setUp(self) -> None:
        """
        Create a config and a mocked REST manager.
        """
        super().setUp()
        self.config = MockTriblerConfigManager()
        self.config.set("api/key", "secret")
        self.config.set("api/remote_enabled", False)
        self.config.set("api/remote_port", 52194)
        self.manager = Mock(remote_addresses=[], remote_error=None, start_remote_sites=AsyncMock(),
                            stop_remote_sites=AsyncMock())
        self.endpoint = RemoteAccessEndpoint(self.manager, self.config)

    def test_is_tailscale_address(self) -> None:
        """
        Test if only Tailscale addresses are recognized as such.
        """
        self.assertTrue(is_tailscale_address("100.101.102.103"))
        self.assertTrue(is_tailscale_address("fd7a:115c:a1e0::1"))
        self.assertFalse(is_tailscale_address("192.168.1.10"))
        self.assertFalse(is_tailscale_address("0.0.0.0"))
        self.assertFalse(is_tailscale_address("127.0.0.1"))
        self.assertFalse(is_tailscale_address("not an address"))

    def test_find_addresses_filters_others(self) -> None:
        """
        Test if LAN and loopback addresses are never used for phone access.
        """
        infos = [(None, None, None, None, (a, 0)) for a in ("192.168.1.5", "100.90.1.2", "127.0.0.1")]
        with patch("socket.getaddrinfo", return_value=infos):
            self.assertEqual(["100.90.1.2"], find_tailscale_addresses())

    async def test_status_disabled(self) -> None:
        """
        Test the status when phone access is off.
        """
        response = await self.endpoint.get_status(MockRequest("/api/remote_access"))
        body = await response_to_json(response)

        self.assertFalse(body["enabled"])
        self.assertEqual([], body["urls"])
        self.assertIsNone(body["problem"])

    async def test_enable(self) -> None:
        """
        Test if enabling starts serving and returns the phone URL with the key.
        """
        def started() -> None:
            self.manager.remote_addresses = ["100.90.1.2"]
        self.manager.start_remote_sites = AsyncMock(side_effect=started)

        response = await self.endpoint.update(RemoteAccessRequest({"enabled": True, "port": 50000}))
        body = await response_to_json(response)

        self.assertTrue(self.config.get("api/remote_enabled"))
        self.assertEqual(["http://100.90.1.2:50000/ui/#/downloads/all?key=secret"], body["urls"])

    async def test_enable_without_tailscale(self) -> None:
        """
        Test if a missing Tailscale is reported.
        """
        response = await self.endpoint.update(RemoteAccessRequest({"enabled": True}))
        body = await response_to_json(response)

        self.assertEqual("tailscale_not_found", body["problem"])

    async def test_disable(self) -> None:
        """
        Test if disabling stops serving.
        """
        self.config.set("api/remote_enabled", True)

        await self.endpoint.update(RemoteAccessRequest({"enabled": False}))

        self.assertFalse(self.config.get("api/remote_enabled"))
        self.manager.stop_remote_sites.assert_awaited_once()

    async def test_only_local_can_change(self) -> None:
        """
        Test if phone access can't be turned on or off from another device (e.g., the phone itself).
        """
        response = await self.endpoint.update(RemoteAccessRequest({"enabled": True}, remote="100.90.1.3"))

        self.assertEqual(HTTP_BAD_REQUEST, response.status)
        self.assertFalse(self.config.get("api/remote_enabled"))

    async def test_bad_port(self) -> None:
        """
        Test if privileged or invalid ports are refused.
        """
        response = await self.endpoint.update(RemoteAccessRequest({"port": 80}))

        self.assertEqual(HTTP_BAD_REQUEST, response.status)
