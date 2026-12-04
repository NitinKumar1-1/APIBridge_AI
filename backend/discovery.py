"""APIBridge AI - OpenAPI Discovery Service

Asynchronously fetches OpenAPI specifications from running API base URLs,
enforces URL/SSRF security rules, validates OpenAPI documents, and extracts
structured API metadata for live compatibility comparison.
"""

from dataclasses import dataclass
import ipaddress
import json
import os
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from diff_engine import DiffSummary, OpenAPIDiffEngine


DEFAULT_CONNECT_TIMEOUT = float(os.getenv("DISCOVERY_CONNECT_TIMEOUT", "5.0"))
DEFAULT_READ_TIMEOUT = float(os.getenv("DISCOVERY_READ_TIMEOUT", "10.0"))

BLOCKED_METADATA_HOSTS = {
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "instance-data",
    "169.254.169.254",
    "169.254.170.2",
    "100.100.100.200",
    "fd00:ec2::254",
}

CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


class DiscoveryError(Exception):
    """Base error raised during OpenAPI discovery."""

    def __init__(self, detail: str, status_code: int = 500) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class InvalidTargetURLError(DiscoveryError):
    """Raised when a supplied API base URL is malformed or points to a blocked target."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=400)


class UnsafeRedirectError(DiscoveryError):
    """Raised when an upstream target responds with an HTTP redirect."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=400)


class InvalidOpenAPIDocumentError(DiscoveryError):
    """Raised when the fetched payload is not valid JSON or not a valid OpenAPI spec."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=400)


class UpstreamHTTPError(DiscoveryError):
    """Raised when the target /openapi.json endpoint returns a non-200 HTTP status."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=502)


class ServiceUnavailableError(DiscoveryError):
    """Raised when the target API service cannot be reached."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=503)


class DiscoveryTimeoutError(DiscoveryError):
    """Raised when connecting to or reading from the target API times out."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail=detail, status_code=504)


class DiscoveredAPIMetadata(BaseModel):
    """Metadata extracted from a discovered OpenAPI specification."""

    base_url: str = Field(description="Normalized base URL of the discovered API")
    openapi_url: str = Field(description="Exact OpenAPI document URL fetched")
    title: Optional[str] = Field(default=None, description="API title from info.title")
    version: Optional[str] = Field(default=None, description="API version from info.version")
    openapi_version: str = Field(description="OpenAPI or Swagger specification version")
    paths: List[str] = Field(description="Sorted list of available API paths")
    methods: Dict[str, List[str]] = Field(description="HTTP methods available per path")
    operations_count: int = Field(description="Total number of path/method operations")


class DiscoverAPIRequest(BaseModel):
    """Request DTO for discovering a single live API from its base URL."""

    base_url: str = Field(
        ...,
        min_length=1,
        description="Base URL of the target API service (e.g. http://127.0.0.1:8001)",
        examples=["http://127.0.0.1:8001"],
    )
    timeout_seconds: Optional[float] = Field(
        default=None,
        gt=0,
        le=60,
        description="Optional HTTP timeout override in seconds (max 60s)",
    )


class DiscoverAPIResponse(BaseModel):
    """Response DTO containing discovered API metadata and validated OpenAPI document."""

    metadata: DiscoveredAPIMetadata
    spec: Dict[str, Any]


class LiveDiffRequest(BaseModel):
    """Request DTO for comparing two live running APIs via OpenAPI discovery."""

    v1_base_url: str = Field(
        ...,
        min_length=1,
        description="Base URL of the V1 baseline API service (e.g. http://127.0.0.1:8001)",
        examples=["http://127.0.0.1:8001"],
    )
    v2_base_url: str = Field(
        ...,
        min_length=1,
        description="Base URL of the V2 target API service (e.g. http://127.0.0.1:8002)",
        examples=["http://127.0.0.1:8002"],
    )
    timeout_seconds: Optional[float] = Field(
        default=None,
        gt=0,
        le=60,
        description="Optional HTTP timeout override in seconds for each service (max 60s)",
    )


class LiveDiffResponse(BaseModel):
    """Response DTO combining discovered metadata for both APIs and the structural DiffSummary."""

    v1_metadata: DiscoveredAPIMetadata
    v2_metadata: DiscoveredAPIMetadata
    diff: DiffSummary


@dataclass(frozen=True)
class ValidatedTargetURL:
    base_url: str
    openapi_url: str


def _validate_host(hostname: str) -> None:
    """Validate destination hostname/IP against SSRF and cloud metadata rules.

    Explicitly permits loopback (127.0.0.1, ::1, localhost) for local demo services
    while blocking cloud metadata endpoints, link-local, unspecified, multicast,
    and private non-loopback network addresses.
    """
    normalized_host = hostname.strip().rstrip(".").lower()
    if not normalized_host:
        raise InvalidTargetURLError("Target URL must contain a valid hostname.")

    if normalized_host in BLOCKED_METADATA_HOSTS or normalized_host.endswith(".internal"):
        raise InvalidTargetURLError(
            f"Target host '{hostname}' is blocked for security reasons (cloud metadata or internal domain)."
        )

    # Allow explicit localhost loopback name for local services
    if normalized_host == "localhost":
        return

    try:
        ip_obj = ipaddress.ip_address(normalized_host)
    except ValueError:
        # Domain name (not an IP literal); disallow whitespace/control characters
        if any(ch.isspace() for ch in normalized_host):
            raise InvalidTargetURLError("Target hostname contains invalid whitespace.")
        return

    # Explicitly allow loopback addresses (e.g., 127.0.0.1, ::1) for local demo services
    if ip_obj.is_loopback:
        return

    if (
        ip_obj.is_link_local
        or ip_obj.is_unspecified
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_private
        or (isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in CGNAT_NETWORK)
    ):
        raise InvalidTargetURLError(
            f"Target IP address '{hostname}' is blocked (link-local, private, or metadata range)."
        )


def validate_and_build_openapi_url(raw_url: str) -> ValidatedTargetURL:
    """Validate an API base URL and build its normalized /openapi.json endpoint URL."""
    if not raw_url or not isinstance(raw_url, str) or not raw_url.strip():
        raise InvalidTargetURLError("Target base URL must not be empty.")

    candidate = raw_url.strip()
    try:
        parsed = urlparse(candidate)
    except ValueError as exc:
        raise InvalidTargetURLError(f"Malformed target URL: {exc}") from exc

    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise InvalidTargetURLError(
            f"Unsupported URL scheme '{parsed.scheme or ''}'. Only 'http' and 'https' are allowed."
        )

    if parsed.username is not None or parsed.password is not None:
        raise InvalidTargetURLError("Target URL must not include embedded credentials.")

    if not parsed.netloc or not parsed.hostname:
        raise InvalidTargetURLError("Target URL must include a valid host.")

    try:
        _ = parsed.port
    except ValueError as exc:
        raise InvalidTargetURLError(f"Target URL contains an invalid port: {exc}") from exc

    if parsed.query or parsed.fragment:
        raise InvalidTargetURLError("Target base URL must not contain query parameters or fragments.")

    _validate_host(parsed.hostname)

    clean_path = parsed.path.rstrip("/")
    if clean_path.endswith("/openapi.json"):
        base_path = clean_path[: -len("/openapi.json")]
        base_url = f"{scheme}://{parsed.netloc}{base_path}"
        openapi_url = f"{scheme}://{parsed.netloc}{clean_path}"
    else:
        base_url = f"{scheme}://{parsed.netloc}{clean_path}"
        openapi_url = f"{base_url}/openapi.json"

    return ValidatedTargetURL(base_url=base_url, openapi_url=openapi_url)


def validate_and_extract_openapi_metadata(
    doc: Any,
    target: ValidatedTargetURL,
) -> DiscoveredAPIMetadata:
    """Validate an OpenAPI/Swagger JSON object and extract API metadata."""
    if not isinstance(doc, dict):
        raise InvalidOpenAPIDocumentError("Fetched OpenAPI response must be a JSON object.")

    raw_openapi_ver = doc.get("openapi") or doc.get("swagger")
    if not isinstance(raw_openapi_ver, str) or not raw_openapi_ver.strip():
        raise InvalidOpenAPIDocumentError(
            "Fetched JSON is not a valid OpenAPI document (missing 'openapi' or 'swagger' version field)."
        )

    paths_obj = doc.get("paths")
    if not isinstance(paths_obj, dict):
        raise InvalidOpenAPIDocumentError(
            "Fetched JSON is not a valid OpenAPI document (missing or invalid 'paths' object)."
        )

    info_obj = doc.get("info") if isinstance(doc.get("info"), dict) else {}
    title = str(info_obj["title"]) if info_obj.get("title") is not None else None
    version = str(info_obj["version"]) if info_obj.get("version") is not None else None

    sorted_paths = sorted(str(p) for p in paths_obj.keys())
    methods_by_path: Dict[str, List[str]] = {}
    operations_count = 0

    for path_key in sorted_paths:
        path_item = paths_obj.get(path_key)
        if not isinstance(path_item, dict):
            methods_by_path[path_key] = []
            continue
        http_methods = sorted(
            key.upper()
            for key in path_item.keys()
            if isinstance(key, str) and key.lower() in OpenAPIDiffEngine.HTTP_METHODS
        )
        methods_by_path[path_key] = http_methods
        operations_count += len(http_methods)

    return DiscoveredAPIMetadata(
        base_url=target.base_url,
        openapi_url=target.openapi_url,
        title=title,
        version=version,
        openapi_version=raw_openapi_ver.strip(),
        paths=sorted_paths,
        methods=methods_by_path,
        operations_count=operations_count,
    )


class OpenAPIDiscoveryService:
    """Asynchronous OpenAPI discovery client with timeout, redirect, and schema guards."""

    def __init__(
        self,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.transport = transport

    async def _fetch_json_url(
        self,
        url: str,
        timeout_seconds: Optional[float] = None,
    ) -> Any:
        """Internal SSRF-safe async JSON GET helper shared across discovery operations."""
        effective_read = timeout_seconds if timeout_seconds is not None else self.read_timeout
        effective_connect = min(self.connect_timeout, effective_read)
        timeout_cfg = httpx.Timeout(timeout=effective_read, connect=effective_connect)

        client_kwargs: Dict[str, Any] = {
            "timeout": timeout_cfg,
            "follow_redirects": False,
            "trust_env": False,
        }
        if self.transport is not None:
            client_kwargs["transport"] = self.transport

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(
                    url,
                    headers={"Accept": "application/json"},
                )
        except httpx.TimeoutException as exc:
            raise DiscoveryTimeoutError(
                f"Timed out fetching JSON payload from '{url}'."
            ) from exc
        except httpx.ConnectError as exc:
            raise ServiceUnavailableError(
                f"Unable to connect to target API at '{url}'."
            ) from exc
        except httpx.RequestError as exc:
            raise ServiceUnavailableError(
                f"Network request failed while calling '{url}'."
            ) from exc

        if 300 <= response.status_code < 400:
            raise UnsafeRedirectError(
                f"Blocked HTTP redirect (status {response.status_code}) from '{url}'."
            )

        if response.status_code != 200:
            raise UpstreamHTTPError(
                f"Target endpoint '{url}' returned HTTP {response.status_code}."
            )

        try:
            return response.json()
        except ValueError as exc:
            raise InvalidOpenAPIDocumentError(
                f"Response from '{url}' is not valid JSON."
            ) from exc

    async def fetch_json_endpoint(
        self,
        base_url: str,
        endpoint_path: str,
        timeout_seconds: Optional[float] = None,
    ) -> Any:
        """Fetch an arbitrary JSON endpoint on a validated target base URL."""
        target = validate_and_build_openapi_url(base_url)
        clean_ep = "/" + endpoint_path.lstrip("/")
        return await self._fetch_json_url(f"{target.base_url}{clean_ep}", timeout_seconds=timeout_seconds)

    async def discover(
        self,
        base_url: str,
        timeout_seconds: Optional[float] = None,
    ) -> Tuple[DiscoveredAPIMetadata, Dict[str, Any], str]:
        """Fetch /openapi.json from base_url and return (metadata, spec_dict, raw_json_str)."""
        target = validate_and_build_openapi_url(base_url)
        parsed_doc = await self._fetch_json_url(target.openapi_url, timeout_seconds=timeout_seconds)
        metadata = validate_and_extract_openapi_metadata(parsed_doc, target)
        raw_spec = json.dumps(parsed_doc)
        return metadata, parsed_doc, raw_spec
