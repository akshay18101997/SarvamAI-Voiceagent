"""Who a visitor is, without keeping their address."""

import hmac
import os
from ipaddress import IPv6Address, ip_address, ip_network

from fastapi import Request


def address_of(request: Request) -> str:
    """Return a visitor's address.

    Online, every request comes through the host's own servers. VISITOR_HEADER names
    the header they put the real address in, which a visitor can't set. Never use
    X-Forwarded-For, because a visitor can write anything at the start of it.
    """
    connected = request.client.host if request.client else ""
    header = os.getenv("VISITOR_HEADER")
    return (request.headers.get(header) if header else None) or connected


def one_household(address: str) -> str:
    """Return the part of an address that a visitor can't change at will.

    A home or a phone gets 2 to the power of 64 IPv6 addresses, and can use a new one
    for every call. They all start with the same half.
    """
    try:
        known = ip_address(address)
    except ValueError:
        return address
    if isinstance(known, IPv6Address):
        return str(ip_network((known, 64), strict=False))
    return address


def scrambled_address(request: Request) -> str:
    """Return a visitor's address, scrambled so nothing holds the real one.

    The secret matters: a plain hash of an address can be undone by trying them all.
    """
    address = one_household(address_of(request))
    secret = os.environ["LIVEKIT_API_SECRET"]
    return hmac.new(secret.encode(), address.encode(), "sha256").hexdigest()
