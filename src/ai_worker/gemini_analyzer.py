import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageOps

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

SYSTEM_PROMPT = """
You are an expert archivist analyzing photographs of university thesis and reference books.
Classify the image and extract ONLY clearly visible text and counts.

Rules:
0. Orientation:
   - The photograph may be upside down or rotated 90°/180°/270° (with no EXIF rotation tag).
   - Mentally rotate the image so all text is upright and readable BEFORE extracting the author, year, title, or copy count.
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
   - Count ONLY physical copies that belong to the PRIMARY/TOP thesis book — verify that EACH counted spine shares the EXACT same author name, title text, AND publication year.
   - DO NOT count unrelated books, different titles, different years, or partially hidden spines peeking out from underneath, behind, or beside the main stack.
   - Double-check visually similar letters (e.g. G vs C, Y vs N, I vs L, Q vs G) against the exact pixels before outputting.
   - Do not confuse the book title with the author's name.
4. Set "confidence" between 0.0 and 1.0 reflecting how certain you are about ALL extracted fields.
5. Put any ambiguity, glare, blur, rotation, or missing info in "notes".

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


class AllProvidersLimitedError(RuntimeError):
    """Raised when every configured free-tier API provider has reached its rate/quota limit."""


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
    match = RETRY_DELAY_RE.search(err_text)
    if match:
        return float(match.group(1)) + 2.0
    return min(60.0, 5.0 * (2 ** (attempt - 1)))


def _is_limit_error(err_text: str) -> bool:
    upper = err_text.upper()
    return any(tok in upper for tok in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "RATE_LIMIT", "QUOTA"))


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _call_gemini(image_bytes: bytes, model_name: str, api_key: str, max_retries: int) -> Dict[str, Any]:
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
            data = _extract_json_object(response.text)
            data["provider"] = model_name
            return data
        except Exception as exc:
            last_exc = exc
            err_text = str(exc)
            if _is_limit_error(err_text) and attempt < max_retries:
                time.sleep(_get_retry_wait(err_text, attempt))
                continue
            raise
    raise last_exc


def _call_openai_compat(
    image_bytes: bytes,
    url: str,
    api_key: str,
    model_name: str,
    provider_label: str,
    extra_headers: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": model_name,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": SYSTEM_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    },
                ],
            }
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        data = _extract_json_object(content)
        data["provider"] = provider_label
        return data
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {exc.code} from {provider_label}: {detail}") from exc


def analyze_book_image(
    image_path: str,
    model_name: str = "gemini-3.5-flash-lite",
    max_retries: int = 3,
) -> Dict[str, Any]:
    """Analyze a book image using free-tier providers only.

    Order: Gemini -> OpenRouter (:free) -> Groq (free).
    Never switches to paid mode; raises AllProvidersLimitedError if all configured
    free providers hit their rate/quota limit.
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    openrouter_model = os.getenv("OPENROUTER_FREE_MODEL", "openrouter/free").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    groq_model = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct").strip()

    image_bytes = _prepare_image_bytes(image_path)
    errors: List[str] = []
    limit_hits = 0
    configured = 0

    # 1. Primary: Gemini (Free Tier)
    if gemini_key and gemini_key not in ("your_gemini_api_key_here", "YOUR_ACTUAL_KEY"):
        configured += 1
        try:
            return _call_gemini(image_bytes, model_name, gemini_key, max_retries=max_retries)
        except Exception as exc:
            err_text = str(exc)
            errors.append(f"Gemini: {err_text}")
            if _is_limit_error(err_text):
                limit_hits += 1
            else:
                raise

    # 2. Fallback 1: OpenRouter (:free models ONLY)
    if openrouter_key and not openrouter_key.startswith("your_"):
        if not (openrouter_model.endswith(":free") or openrouter_model == "openrouter/free"):
            openrouter_model = "openrouter/free"
        configured += 1
        try:
            return _call_openai_compat(
                image_bytes,
                url="[https://openrouter.ai/api/v1/chat/completions](https://openrouter.ai/api/v1/chat/completions)",
                api_key=openrouter_key,
                model_name=openrouter_model,
                provider_label=f"openrouter:{openrouter_model}",
                extra_headers={"X-Title": "Thesis Book Renamer"},
            )
        except Exception as exc:
            err_text = str(exc)
            errors.append(f"OpenRouter: {err_text}")
            if _is_limit_error(err_text):
                limit_hits += 1

    # 3. Fallback 2: Groq (Free Tier)
    if groq_key and not groq_key.startswith("your_"):
        configured += 1
        try:
            return _call_openai_compat(
                image_bytes,
                url="[https://api.groq.com/openai/v1/chat/completions](https://api.groq.com/openai/v1/chat/completions)",
                api_key=groq_key,
                model_name=groq_model,
                provider_label=f"groq:{groq_model}",
            )
        except Exception as exc:
            err_text = str(exc)
            errors.append(f"Groq: {err_text}")
            if _is_limit_error(err_text):
                limit_hits += 1

    if configured == 0:
        raise RuntimeError(
            "No free-tier API key configured. Add GEMINI_API_KEY (and optional OPENROUTER_API_KEY / GROQ_API_KEY) to src/ai_worker/.env."
        )

    if limit_hits >= configured:
        raise AllProvidersLimitedError(
            "ALL API PROVIDERS REACHED THEIR LIMIT. Batch paused safely (no paid mode used). "
            "Wait until quota resets, then re-run with 'Retry Failed Only' checked. Details: "
            + " | ".join(errors)
        )

    raise RuntimeError("All configured API providers failed: " + " | ".join(errors))


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python gemini_analyzer.py <path-to-image>")
        sys.exit(1)

    result = analyze_book_image(sys.argv[1])
    print(json.dumps(result, indent=2))
