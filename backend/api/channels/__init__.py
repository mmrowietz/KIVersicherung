"""Bereichsnamen für gemeinsam genutzte Fachschnittstellen."""
from .public import ROUTES as PUBLIC
from .customer import ROUTES as CUSTOMER
from .internal import ROUTES as INTERNAL
from .technical import ROUTES as TECHNICAL

CHANNEL_ROUTES = {"public": PUBLIC, "customer": CUSTOMER, "internal": INTERNAL, "technical": TECHNICAL}


def channel_path(path, method):
    parts = path.split("/", 3)
    if len(parts) != 4 or parts[1] != "api" or parts[2] not in CHANNEL_ROUTES:
        return path
    resource, *rest = parts[3].split("/", 1)
    target = CHANNEL_ROUTES[parts[2]].get((method, resource))
    if target is None:
        return "/api/unknown-channel-route"
    return "/api/" + target + ("/" + rest[0] if rest else "")
