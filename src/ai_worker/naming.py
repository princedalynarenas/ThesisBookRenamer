import re
from dataclasses import dataclass
from typing import Optional

INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*]')
MULTI_SPACE = re.compile(r"\s+")
YEAR_RE = re.compile(r"^(19|20)\d{2}$")


@dataclass
class NamingResult:
    valid: bool
    filename: Optional[str]
    reason: Optional[str] = None


def sanitize_part(text: str, strip_trailing_dot: bool = True) -> str:
    cleaned = INVALID_WIN_CHARS.sub("", text)
    cleaned = MULTI_SPACE.sub(" ", cleaned).strip()
    if strip_trailing_dot:
        cleaned = cleaned.strip(".")
    return cleaned


def _normalize_ext(extension: str) -> str:
    ext = extension.strip().lstrip(".")
    return f".{ext}" if ext else ""


def build_front_cover_filename(
    year: Optional[str],
    author: Optional[str],
    extension: str,
) -> NamingResult:
    """Format: YEAR - AUTHOR NAME.<ext>"""
    if not year or not str(year).strip():
        return NamingResult(False, None, "Missing publication year")
    if not author or not author.strip():
        return NamingResult(False, None, "Missing author name")

    year_clean = str(year).strip()
    if not YEAR_RE.match(year_clean):
        return NamingResult(False, None, f"Invalid publication year: {year_clean}")

    author_clean = sanitize_part(author, strip_trailing_dot=True)
    if not author_clean:
        return NamingResult(False, None, "Author name empty after sanitization")

    ext = _normalize_ext(extension)
    return NamingResult(True, f"{year_clean} - {author_clean}{ext}")


def build_spine_filename(
    surname: Optional[str],
    initials: Optional[str],
    copies: Optional[int],
    extension: str,
) -> NamingResult:
    """Format: SURNAME, INITIALS - NUMBER COPIES.<ext>"""
    if not surname or not surname.strip():
        return NamingResult(False, None, "Missing author surname")
    if not initials or not initials.strip():
        return NamingResult(False, None, "Missing author initials")
    if copies is None or copies < 1:
        return NamingResult(False, None, "Missing or invalid copy count")

    surname_clean = sanitize_part(surname, strip_trailing_dot=True).upper()
    initials_clean = sanitize_part(initials, strip_trailing_dot=False).upper()
    if "," in surname_clean or len(surname_clean) > 40:
        return NamingResult(False, None, "Multiple authors detected on spine; needs manual review")
    if "," in surname_clean or len(surname_clean) > 40:
        return NamingResult(False, None, "Multiple authors detected on spine; needs manual review")
    if not surname_clean or not initials_clean:
        return NamingResult(False, None, "Surname or initials empty after sanitization")

    ext = _normalize_ext(extension)
    return NamingResult(True, f"{surname_clean}, {initials_clean} - {copies} {"COPY" if copies == 1 else "COPIES"}{ext}")



