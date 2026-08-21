import time

import requests

from tracking.config import CONTACT_EMAIL

USER_AGENT = f"trainingstracking-lit-review (mailto:{CONTACT_EMAIL or 'unknown@example.com'})"


def get_with_retry(url: str, params: dict | None = None, headers: dict | None = None,
                    max_retries: int = 5, timeout: int = 20) -> requests.Response:
    """GET with exponential backoff on 429/5xx, respecting Retry-After when present."""
    merged_headers = {"User-Agent": USER_AGENT}
    if headers:
        merged_headers.update(headers)

    delay = 2.0
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, params=params, headers=merged_headers, timeout=timeout)
        except requests.RequestException as exc:
            last_exc = exc
            time.sleep(delay)
            delay *= 2
            continue

        if resp.status_code == 429 or resp.status_code >= 500:
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after else delay
            time.sleep(wait)
            delay *= 2
            continue

        resp.raise_for_status()
        return resp

    if last_exc:
        raise last_exc
    resp.raise_for_status()
    return resp
