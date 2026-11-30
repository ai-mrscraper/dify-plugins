from __future__ import annotations

import math
import re
from typing import Any
from urllib.parse import urlsplit


class ParameterValidationError(ValueError):
    """Raised when public tool parameters violate the operation contract."""


def nonblank_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ParameterValidationError(f"{name} must be a nonblank string.")
    return value.strip()


def optional_string(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ParameterValidationError(f"{name} must be a string.")
    stripped = value.strip()
    return stripped or None


def web_url(value: Any, name: str = "url") -> str:
    result = nonblank_string(value, name)
    try:
        parsed = urlsplit(result)
        valid = parsed.scheme.lower() in {"http", "https"} and bool(parsed.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise ParameterValidationError(f"{name} must be an absolute HTTP or HTTPS URL.")
    return result


def integer(
    value: Any,
    name: str,
    *,
    default: int | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    candidate = default if value is None or value == "" else value
    if isinstance(candidate, bool) or not isinstance(candidate, int | float):
        raise ParameterValidationError(f"{name} must be an integer.")
    if isinstance(candidate, float) and (
        not math.isfinite(candidate) or not candidate.is_integer()
    ):
        raise ParameterValidationError(f"{name} must be an integer.")
    result = int(candidate)
    if minimum is not None and result < minimum:
        raise ParameterValidationError(f"{name} must be at least {minimum}.")
    if maximum is not None and result > maximum:
        raise ParameterValidationError(f"{name} must be at most {maximum}.")
    return result


def optional_integer(value: Any, name: str, *, minimum: int | None = None) -> int | None:
    if value is None or value == "":
        return None
    return integer(value, name, minimum=minimum)


def boolean(value: Any, name: str, *, default: bool) -> bool:
    candidate = default if value is None else value
    if not isinstance(candidate, bool):
        raise ParameterValidationError(f"{name} must be a boolean.")
    return candidate


def optional_country_code(value: Any, name: str) -> str | None:
    """Return a lowercase two-letter code, or None when the input is empty."""
    candidate = optional_string(value, name)
    if candidate is None:
        return None
    if len(candidate) != 2 or not candidate.isascii() or not candidate.isalpha():
        raise ParameterValidationError(f"{name} must be a two-letter country code.")
    return candidate.lower()


def optional_bounded_string(value: Any, name: str, *, max_length: int) -> str | None:
    result = optional_string(value, name)
    if result is not None and len(result) > max_length:
        raise ParameterValidationError(f"{name} must be at most {max_length} characters.")
    return result


def optional_tristate(value: Any, name: str) -> bool | None:
    """Map auto or an empty input to None (omitted), and true/false to booleans."""
    if value is None or value == "" or value == "auto":
        return None
    if isinstance(value, bool):
        return value
    # Check the type first: set membership raises TypeError for unhashable values.
    if isinstance(value, str) and value in {"true", "false"}:
        return value == "true"
    raise ParameterValidationError(f"{name} must be auto, true, or false.")


# ASCII digits only, matched against the whole value (fullmatch) so a trailing newline or
# non-ASCII digits are rejected.
_VIEWPORT = re.compile(r"([0-9]{3,4})x([0-9]{3,4})(?:-([0-9]{2,3}))?")


_AREA_HINT = (
    "WIDTHxHEIGHT from 100 to 3840 pixels with an optional -ZOOM from 25 to 300, "
    "such as 1280x800 or 1920x1080-75"
)


def _is_screenshot_area(value: Any) -> bool:
    """True for full, top, or a WIDTHxHEIGHT viewport with an optional -ZOOM percent."""
    if not isinstance(value, str):
        return False
    if value in {"full", "top"}:
        return True
    match = _VIEWPORT.fullmatch(value)
    if not match:
        return False
    width, height = int(match[1]), int(match[2])
    zoom = 100 if match[3] is None else int(match[3])
    return 100 <= width <= 3840 and 100 <= height <= 3840 and 25 <= zoom <= 300


def screenshot_flag(value: Any, name: str) -> bool:
    """Accept a boolean or the strings true and false in any case; an empty input is false.

    A saved capture value (full, top, or a WIDTHxHEIGHT viewport with an optional -ZOOM)
    counts as true, so workflows that saved one keep capturing a screenshot.
    """
    if value is None or value == "":
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    if _is_screenshot_area(value):
        return True
    raise ParameterValidationError(f"{name} must be true or false.")


def screenshot_area(value: Any, name: str) -> str:
    """Accept full (also for an empty input), top, or WIDTHxHEIGHT with an optional -ZOOM."""
    if value is None or value == "":
        return "full"
    if _is_screenshot_area(value):
        return value
    raise ParameterValidationError(f"{name} must be full, top, or {_AREA_HINT}.")
