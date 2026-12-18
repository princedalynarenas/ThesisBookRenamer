import io
import json
import os
import re
import time
from typing import Any, Dict

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageOps

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

SYSTEM_PROMPT = """
You are an expert archivist analyzing photographs of university thesis and reference books.
Classify the image and extract ONLY clearly visible text and counts.

Rules:
1. category:
   - "front_cover" if the image primarily shows the front cover of a book.
   - "spine" if the image primarily shows the side/spine(s) of one or more books.
   - "unknown" if neither can be determined clearly.
2. For "front_cover":
   - Extract "year" as a 4-digit publication year (e.g. "2021"), or null if not clearly visible.
   - Extract "author" preserving the exact spelling shown on the cover (e.g. "Joyce C. Rosanes"). Handle multiple authors if clearly listed. Return null if unreadable.
   - Never guess or invent missing years or names.
3. For "spine":
   - ONLY extract "surname" and "initials" if the image clearly focuses on a SINGLE book or a single matching stack of the SAME author (e.g. held in hand or bundled together).
   - If the photo is a shelf shot showing MULTIPLE DIFFERENT authors with no single focal stack, return "surname": null, "initials": null, "copies": null, and "confidence": 0.4 so it goes to manual review. NEVER concatenate multiple authors into one surname/initials string.
   - Count ONLY physical copies belonging to that SAME author; ignore neighboring different books in the background.
   - Double-check visually similar letters (e.g. G vs C, Y vs N, I vs L, Q vs G) against the exact pixels before outputting.
   - Do not confuse the book title with the author's name.
4. Set "confidence" between 0.0 and 1.0 reflecting how certain you are about ALL extracted fields.
5. Put any ambiguity, glare, blur, or missing info in "notes".

Respond strictly with valid JSON matching this schema:
{
  "category": "front_cover" | "spine" | "unknown",
  "year": "string or null",
  "author": "string or null",
  "surname": "string or null",
  "initials": "string or null",
  "copies": integer or null,
  "confidence": number,
  "notes": "string"
}
""".strip()

RETRY_DELAY_RE = re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+)", re.IGNORECASE)


def _prepare_image_bytes(image_path: str, max_side: int = 1600) -> bytes:
    """Fix EXIF orientation and resize very large images while keeping text readable."""
    with Image.open(image_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        if max(img.size) > max_side:
            img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return buf.getvalue()


def _get_retry_wait(err_text: str, attempt: int) -> float:
    """Use server-suggested retryDelay if available, otherwise exponential backoff."""
    match = RETRY_DELAY_RE.search(err_text)
    if match:
        return float(match.group(1)) + 2.0
    return min(60.0, 5.0 * (2 ** (attempt - 1)))


def analyze_book_image(
    image_path: str,
    model_name: str = "gemini-3.5-flash-lite",
    max_retries: int = 4,
) -> Dict[str, Any]:
    """Analyze a single thesis book image using the Gemini API with retry/backoff."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Create src/ai_worker/.env from .env.example and add your key."
        )

    image_bytes = _prepare_image_bytes(image_path)
    client = genai.Client(api_key=api_key)

    last_exc = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[
                    SYSTEM_PROMPT,
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            data = json.loads(response.text)
            data["provider"] = model_name
            return data
        except Exception as exc:
            last_exc = exc
            err_text = str(exc)
            is_retryable = any(code in err_text for code in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE"))
            if is_retryable and attempt < max_retries:
                wait_s = _get_retry_wait(err_text, attempt)
                time.sleep(wait_s)
                continue
            raise

    raise last_exc


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python gemini_analyzer.py <path-to-image>")
        sys.exit(1)

    result = analyze_book_image(sys.argv[1])
    print(json.dumps(result, indent=2))

