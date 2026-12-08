"""Cloudflare Turnstile check: one documented `siteverify` call.

https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
"""

import logging

import httpx

log = logging.getLogger(__name__)


async def verify_turnstile(http: httpx.AsyncClient, *, verify_url: str, secret: str, token: str | None) -> bool:
    if not token:
        return False
    data = {"secret": secret, "response": token}
    try:
        r = await http.post(verify_url, data=data, timeout=10)
        r.raise_for_status()
        result = r.json()
    except (httpx.HTTPError, ValueError):
        log.exception("Turnstile siteverify call failed")
        return False
    if not result.get("success"):
        log.info("Turnstile rejected a token: %s", result.get("error-codes"))
        return False
    return True
