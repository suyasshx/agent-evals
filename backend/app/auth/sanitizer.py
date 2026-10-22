import re
import html

# Regex patterns for dangerous payloads
HTML_TAGS_PATTERN = re.compile(r"<[^>]+>", re.IGNORECASE)
JAVASCRIPT_SCHEME_PATTERN = re.compile(r"javascript:\s*", re.IGNORECASE)
EVENT_HANDLER_PATTERN = re.compile(r"on\w+\s*=", re.IGNORECASE)

def sanitize_text(text: str) -> str:
    """Sanitizes text against XSS, stripping script tags, HTML tags, and escaping entities."""
    if not text:
        return ""
    
    # Remove null bytes
    cleaned = text.replace("\x00", "")
    
    # Strip javascript: schemes and event handlers (e.g. onerror=, onload=)
    cleaned = JAVASCRIPT_SCHEME_PATTERN.sub("", cleaned)
    cleaned = EVENT_HANDLER_PATTERN.sub("", cleaned)
    
    # Strip HTML tags
    cleaned = HTML_TAGS_PATTERN.sub("", cleaned)
    
    # Escape HTML special characters
    return html.escape(cleaned.strip())

def sanitize_identifier(id_str: str) -> str:
    """Validates and cleans IDs to allow only alphanumeric and hyphens/underscores."""
    if not id_str:
        return ""
    return re.sub(r"[^A-Za-z0-9_-]", "", id_str).strip().upper()
