from __future__ import annotations

from urllib.parse import urlparse

PROVIDER_HOSTS: dict[str, frozenset[str]] = {
    # Accept common published-link hosts (including short links and www).
    "google": frozenset({"docs.google.com", "www.docs.google.com", "forms.gle"}),
    "microsoft": frozenset({"forms.office.com", "www.forms.office.com", "forms.cloud.microsoft"}),
}
PROVIDER_LABELS: dict[str, str] = {
    "google": "Google Forms",
    "microsoft": "Microsoft Forms",
}


def detect_provider(url: str) -> str | None:
    """Return the supported forms provider for a URL, if any."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower().strip()
    for provider, hosts in PROVIDER_HOSTS.items():
        if host in hosts:
            return provider
    # Be tolerant of regional/alias subdomains for official hosts.
    if host.endswith(".docs.google.com"):
        return "google"
    if host == "forms.gle" or host.endswith(".forms.gle"):
        return "google"
    if host.endswith(".forms.office.com") or host.endswith(".office.com") and "forms" in host:
        return "microsoft"
    return None


def normalize_form_link(
    url: str | None, provider: str | None = None
) -> tuple[str | None, str | None]:
    """Validate and normalize a published Google/Microsoft Forms link.

    Returns a ``(url, provider)`` pair. Both values are ``None`` when no link
    was supplied. A invalid link raises ``ValueError`` with a user-facing
    message.
    """
    value = (url or "").strip()
    if not value:
        return None, None

    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Use a full https link to the published form.")
    if not parsed.netloc:
        raise ValueError("Enter a valid form link.")

    detected = detect_provider(value)
    if detected is None:
        raise ValueError(
            "Only published Google Forms and Microsoft Forms links are supported."
        )
    if provider and provider != detected:
        raise ValueError("The form link does not match the selected provider.")

    path = parsed.path.lower()
    if detected == "google":
        host = (parsed.hostname or "").lower().strip()
        is_short = host == "forms.gle" or host.endswith(".forms.gle")
        # Accept published responder links (/forms/d/e/.../viewform) and short forms.gle links.
        # Also accept editor links that still point to a Google Form.
        if not is_short and "/forms/" not in path:
            raise ValueError(
                "Enter a valid Google Forms link (for example the published /viewform link)."
            )
        if is_short and not parsed.path.strip("/"):
            raise ValueError("Enter a valid Google Forms short link.")
    if detected == "microsoft" and not parsed.path.strip("/"):
        raise ValueError("Enter a valid Microsoft Forms link.")

    return value, detected


def provider_label(provider: str | None) -> str:
    return PROVIDER_LABELS.get(provider or "", "External form")
