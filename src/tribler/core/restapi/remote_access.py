"""
Phone access over Tailscale.

The GUI and REST API are additionally served on this device's Tailscale addresses (and only there), so devices in the
user's own tailnet, like their phone, can open the GUI. Requests still need the API key.
"""
from __future__ import annotations

import ipaddress
import logging
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from aiohttp import web
from aiohttp_apispec import docs, json_schema
from ipv8.REST.schema import schema
from marshmallow.fields import Boolean, Integer, List, String

from tribler.core.restapi.rest_endpoint import HTTP_BAD_REQUEST, RESTEndpoint, RESTResponse

if TYPE_CHECKING:
    from tribler.core.restapi.rest_manager import RESTManager
    from tribler.tribler_config import TriblerConfigManager

logger = logging.getLogger(__name__)

# Tailscale hands out addresses from the CGNAT range and its own IPv6 ULA prefix.
TAILSCALE_NETWORKS = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))


def is_tailscale_address(address: str) -> bool:
    """
    Whether the given address belongs to Tailscale.
    """
    try:
        ip = ipaddress.ip_address(address.split("%", maxsplit=1)[0])
    except ValueError:
        return False
    return any(ip in network for network in TAILSCALE_NETWORKS)


def _tailscale_cli() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    if sys.platform == "win32":
        candidate = Path(r"C:\Program Files\Tailscale\tailscale.exe")
        return str(candidate) if candidate.exists() else None
    if sys.platform == "darwin":
        candidate = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
        return str(candidate) if candidate.exists() else None
    return None


def find_tailscale_addresses() -> list[str]:
    """
    Find the Tailscale IPv4 addresses of this device. IPv4 only: that is what phones show and type easily.
    """
    found: list[str] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = str(info[4][0])
            if is_tailscale_address(address) and address not in found:
                found.append(address)
    except OSError:
        pass

    if not found and (cli := _tailscale_cli()):
        try:
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0  # type: ignore[attr-defined]
            output = subprocess.run([cli, "ip", "-4"], capture_output=True, text=True, timeout=5,  # noqa: S603
                                    check=False, creationflags=flags).stdout
            found = [line.strip() for line in output.splitlines() if is_tailscale_address(line.strip())]
        except (OSError, subprocess.SubprocessError):
            logger.exception("Could not ask the Tailscale CLI for this device's address")
    return found


class RemoteAccessEndpoint(RESTEndpoint):
    """
    Turn phone access (over Tailscale) on or off, and see how to connect.
    """

    path = "/api/remote_access"

    def __init__(self, rest_manager: RESTManager, config: TriblerConfigManager) -> None:
        """
        Create a new remote access endpoint.
        """
        super().__init__()
        self.rest_manager = rest_manager
        self.config = config
        self.app.add_routes([web.get("", self.get_status), web.post("", self.update)])

    def _status(self) -> dict:
        addresses = self.rest_manager.remote_addresses
        port = self.config.get("api/remote_port")
        key = self.config.get("api/key")
        urls = [f"http://{a}:{port}/ui/#/downloads/all?key={key}" for a in addresses]
        enabled = self.config.get("api/remote_enabled")
        if not enabled or addresses:
            problem = None
        elif self.rest_manager.remote_error:
            problem = self.rest_manager.remote_error
        else:
            problem = "tailscale_not_found"
        return {"enabled": enabled, "port": port, "addresses": addresses, "urls": urls, "problem": problem}

    @docs(
        tags=["General"],
        summary="Phone access over Tailscale: status and connection URLs.",
        responses={200: {"schema": schema(RemoteAccessResponse={
            "enabled": Boolean, "port": Integer, "addresses": List(String), "urls": List(String), "problem": String
        })}}
    )
    async def get_status(self, request: web.Request) -> RESTResponse:
        """
        Get the phone access status.
        """
        if self.config.get("api/remote_enabled") and not self.rest_manager.remote_addresses:
            # Tailscale may have been started after Tribler: try again.
            await self.rest_manager.start_remote_sites()
        return RESTResponse(self._status())

    @docs(
        tags=["General"],
        summary="Turn phone access over Tailscale on or off.",
        responses={200: {"schema": schema(RemoteAccessUpdateResponse={
            "enabled": Boolean, "port": Integer, "addresses": List(String), "urls": List(String), "problem": String
        })}}
    )
    @json_schema(schema(RemoteAccessUpdateRequest={"enabled": Boolean, "port": Integer}))
    async def update(self, request: web.Request) -> RESTResponse:
        """
        Turn phone access on or off. Only requests from this computer may change it.
        """
        if request.remote not in ("127.0.0.1", "::1"):
            return RESTResponse({"error": {"handled": True, "message": "Only this computer can change phone access"}},
                                status=HTTP_BAD_REQUEST)
        body = await request.json()
        if "port" in body:
            port = int(body["port"])
            if not 1024 <= port <= 65535:
                return RESTResponse({"error": {"handled": True, "message": "Port must be 1024-65535"}},
                                    status=HTTP_BAD_REQUEST)
            self.config.set("api/remote_port", port)
        if "enabled" in body:
            self.config.set("api/remote_enabled", bool(body["enabled"]))
        self.config.write()

        if self.config.get("api/remote_enabled"):
            await self.rest_manager.start_remote_sites()
        else:
            await self.rest_manager.stop_remote_sites()
        return RESTResponse(self._status())
