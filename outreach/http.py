"""
Shared HTTP client: retries, exponential backoff, rate limiting, pagination.
All stage modules use this instead of raw requests calls.
"""
import logging
import time
from typing import Any, Callable, Dict, Generator, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


class APIError(Exception):
    def __init__(self, message: str, status_code: int = None, response_body: str = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class RateLimiter:
    """Token-bucket rate limiter — enforces a minimum gap between calls."""

    def __init__(self, calls_per_second: float = 1.0):
        self._min_interval = 1.0 / max(calls_per_second, 0.01)
        self._last_call = 0.0

    def wait(self) -> None:
        elapsed = time.monotonic() - self._last_call
        gap = self._min_interval - elapsed
        if gap > 0:
            time.sleep(gap)
        self._last_call = time.monotonic()


class HTTPClient:
    """
    Thin wrapper around requests.Session with:
      • automatic retries + exponential backoff on 429 / 5xx
      • Retry-After header support
      • optional per-client rate limiting
      • generic offset- and page-based pagination helpers
    """

    def __init__(
        self,
        base_url: str,
        headers: Optional[Dict[str, str]] = None,
        rate_limiter: Optional[RateLimiter] = None,
        max_retries: int = 3,
        backoff_factor: float = 1.5,
        timeout: int = 30,
    ):
        self.base_url = base_url.rstrip("/")
        self.rate_limiter = rate_limiter
        self.timeout = timeout

        self.session = requests.Session()
        if headers:
            self.session.headers.update(headers)

        retry = Retry(
            total=max_retries,
            backoff_factor=backoff_factor,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "PUT", "OPTIONS", "HEAD"],
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def _request(self, method: str, path: str, **kwargs) -> Any:
        if self.rate_limiter:
            self.rate_limiter.wait()

        url = f"{self.base_url}/{path.lstrip('/')}" if path else self.base_url
        logger.debug("%s %s", method, url)

        try:
            resp = self.session.request(method, url, timeout=self.timeout, **kwargs)
        except requests.exceptions.ConnectionError as exc:
            raise APIError(f"Connection error to {url}: {exc}")
        except requests.exceptions.Timeout:
            raise APIError(f"Timeout reaching {url}")
        except requests.exceptions.RequestException as exc:
            raise APIError(f"Request failed: {exc}")

        if not resp.ok:
            raise APIError(
                f"HTTP {resp.status_code} from {url}: {resp.text[:300]}",
                status_code=resp.status_code,
                response_body=resp.text,
            )

        if not resp.content:
            return {}

        try:
            return resp.json()
        except ValueError:
            raise APIError(f"Non-JSON response from {url}: {resp.text[:200]}")

    def get(self, path: str = "", **kwargs) -> Any:
        return self._request("GET", path, **kwargs)

    def post(self, path: str = "", **kwargs) -> Any:
        return self._request("POST", path, **kwargs)

    def paginate_offset(
        self,
        method: str,
        path: str,
        results_extractor: Callable[[Any], List],
        page_size: int = 25,
        max_results: int = 200,
        offset_param: str = "offset",
        limit_param: str = "limit",
        **kwargs,
    ) -> Generator:
        """Yield items across offset-based pages."""
        params = dict(kwargs.pop("params", {}))
        params[limit_param] = page_size
        offset = 0

        while offset < max_results:
            params[offset_param] = offset
            data = self._request(method, path, params=params, **kwargs)
            items = results_extractor(data)
            if not items:
                break
            yield from items
            if len(items) < page_size:
                break
            offset += len(items)

    def paginate_page(
        self,
        method: str,
        path: str,
        results_extractor: Callable[[Any], List],
        page_size: int = 25,
        max_pages: int = 5,
        page_param: str = "page",
        limit_param: str = "limit",
        **kwargs,
    ) -> Generator:
        """Yield items across page-number pages."""
        params = dict(kwargs.pop("params", {}))
        params[limit_param] = page_size

        for page in range(1, max_pages + 1):
            params[page_param] = page
            data = self._request(method, path, params=params, **kwargs)
            items = results_extractor(data)
            if not items:
                break
            yield from items
            if len(items) < page_size:
                break
