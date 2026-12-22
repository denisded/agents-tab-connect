"""Bound and filter the seven supported operations."""

import re
from urllib.parse import urlsplit

MAX_TEXT = 200_000
MAX_TEXT_BYTES = 700_000

FIELDS = {
    "list": set(),
    "read": {"tab_id", "offset", "limit"},
    "open": {"url"},
    "navigate": {"url", "tab_id"},
    "reload": {"tab_id"},
    "close": {"tab_id"},
    "closegroup": set(),
}

# An underscore separates a project prefix from a sensitive field (e.g. DB_PASSWORD).
# Hide the rest of the line: quoted JSON, multi-word passwords and header values
# must not leave a second fragment in the response.
_SECRET = re.compile(r"""(?ix)
    (
        (?:\b|(?<=_))(?:authorization|cookie|set-cookie|
            (?:x[-_])?api[-_]?key|
            (?:aws[-_]?)?access[-_]?key(?:[-_]?id)?|
            (?:client[-_]?)?secret(?:[-_](?:access[-_]|private[-_])?key)?|
            private[-_]?key|
            password|passwd|passphrase|
            session(?:[-_]?id)?|
            (?:access[-_]?|refresh[-_]?|id[-_]?|auth[-_]?)?token|
            credentials?|jwt)
        (?:\\?["'])?[ \t]*[:=][ \t]*
        | \bbearer[ \t]+
    )
    [^\r\n]*
    """)


def redact(content: str) -> str:
    """Mask sensitive values in page text and titles before returning them to a client."""
    return _SECRET.sub(r"\1[REDACTED]", content)


def validate(payload):
    operation = payload.get("operation") if isinstance(payload, dict) else None
    if not isinstance(operation, str) or operation not in FIELDS or set(payload) != FIELDS[operation] | {"operation"}:
        raise ValueError("Invalid browser operation")
    if "url" in payload:
        url = payload["url"]
        if not isinstance(url, str) or len(url) > 8192 or re.search(r"[\s\\\x00-\x1f\x7f\ud800-\udfff]", url):
            raise ValueError("Invalid URL")
        try:
            parts = urlsplit(url)
            if parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None:
                raise ValueError
            if parts.port == 0:
                raise ValueError
        except ValueError:
            raise ValueError("Use an absolute HTTP(S) URL without credentials") from None
    for field, low, high in (("tab_id", 0, 2**31 - 1), ("offset", 0, MAX_TEXT), ("limit", 1, 20_000)):
        if field in payload and (type(payload[field]) is not int or not low <= payload[field] <= high):
            raise ValueError("Invalid " + field)
    return {key: value for key, value in payload.items() if key not in ("offset", "limit")}


def summary(item):
    origin = item["origin"]
    validate({"operation": "open", "url": origin})
    if urlsplit(origin).path or "?" in origin or "#" in origin:
        raise ValueError("Invalid origin")
    validate({"operation": "close", "tab_id": item["tab_id"]})
    return {
        "tab_id": item["tab_id"],
        "origin": origin,
        "title": redact(item["title"])[:300].encode("utf-8", "replace").decode(),
        "active": item["active"] is True,
        "managed": item["managed"] is True,
    }


def filter_result(payload, result):
    if "error" in result:
        code = result["error"]["code"]
        return {"error": code if code in ("site_not_allowed", "tab_not_managed") else "tab_unavailable"}
    operation = payload["operation"]
    if operation == "list":
        return {"tabs": [summary(item) for item in result["tabs"][:500]], "truncated": result.get("truncated") is True}
    if operation == "closegroup":
        closed = result.get("closed")
        if type(closed) is not int or not 0 <= closed <= 10_000:
            raise ValueError("Invalid closed count")
        return {"operation": "closegroup", "ok": True, "closed": closed}
    tab_id = result["tab_id"]
    validate({"operation": "close", "tab_id": tab_id})
    if tab_id != payload.get("tab_id", tab_id):
        raise ValueError("Mismatched tab")
    if operation != "read":
        return {"tab_id": tab_id, "operation": operation, "ok": True}
    # Mask before slicing so a caller cannot skip the field name to retrieve its value.
    encoded = redact(result["text"][:MAX_TEXT]).encode("utf-8", "replace")
    capped = len(encoded) > MAX_TEXT_BYTES
    text = encoded[:MAX_TEXT_BYTES].decode("utf-8", "ignore")
    start = payload["offset"]
    end = start + payload["limit"]
    return {
        **summary(result),
        "text": text[start:end],
        "next_offset": end if end < len(text) else None,
        "truncated": result.get("truncated") is True or len(result["text"]) > MAX_TEXT or capped,
    }
