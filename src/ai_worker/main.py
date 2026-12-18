import argparse
import csv
import json
import os
import shutil
import sys
import time
from typing import Any, Dict, List

from dotenv import load_dotenv
from cache import AnalysisCache
from gemini_analyzer import AllProvidersLimitedError, analyze_book_image
from naming import build_front_cover_filename, build_spine_filename

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

CSV_FIELDS = [
    "index",
    "original_name",
    "new_filename",
    "category",
    "author",
    "year",
    "surname",
    "initials",
    "copies",
    "confidence",
    "provider",
    "status",
    "notes",
]


def _resolve_collision(directory: str, filename: str) -> str:
    """Prevent overwriting existing files by appending _2, _3, etc."""
    stem, ext = os.path.splitext(filename)
    candidate = filename
    counter = 2
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{stem}_{counter}{ext}"
        counter += 1
    return candidate


def _decide_filename(analysis: Dict[str, Any], extension: str):
    category = (analysis.get("category") or "unknown").lower()
    if category == "front_cover":
        return build_front_cover_filename(
            analysis.get("year"),
            analysis.get("author"),
            extension,
        )
    if category == "spine":
        copies = analysis.get("copies")
        try:
            copies_int = int(copies) if copies is not None else None
        except (TypeError, ValueError):
            copies_int = None
        return build_spine_filename(
            analysis.get("surname"),
            analysis.get("initials"),
            copies_int,
            extension,
        )
    return None


def _preflight_check() -> None:
    """Fail fast before processing hundreds of images."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key in ("your_gemini_api_key_here", "YOUR_ACTUAL_KEY"):
        print(
            json.dumps({
                "event": "fatal",
                "message": "GEMINI_API_KEY is missing or not configured. Add it in src/ai_worker/.env.",
            }),
            flush=True,
        )
        sys.exit(2)


def _save_reports(report_dir: str, summary: Dict[str, Any], rows: List[Dict[str, Any]]) -> str:
    report_json_path = os.path.join(report_dir, "report.json")
    with open(report_json_path, "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "items": rows}, f, indent=2, ensure_ascii=False)

    report_csv_path = os.path.join(report_dir, "report.csv")
    with open(report_csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    return report_csv_path


def process_manifest(
    manifest_path: str,
    min_confidence: float = 0.85,
    model: str = "gemini-3.5-flash-lite",
    delay_seconds: float = 4.2,
    retry_errors_only: bool = False,
) -> Dict[str, Any]:
    _preflight_check()
    start_time = time.time()

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    output_root = manifest["output_root"]
    renamed_dir = os.path.join(output_root, "RENAMED_THESIS_BOOKS")
    review_dir = os.path.join(output_root, "NEEDS_REVIEW")
    errors_dir = os.path.join(output_root, "ERRORS")
    report_dir = os.path.join(output_root, "PROCESSING_REPORT")

    for d in (renamed_dir, review_dir, errors_dir, report_dir):
        os.makedirs(d, exist_ok=True)

    images = manifest.get("images", [])
    existing_by_index: Dict[int, Dict[str, Any]] = {}
    report_json_path = os.path.join(report_dir, "report.json")

    if retry_errors_only and os.path.exists(report_json_path):
        with open(report_json_path, "r", encoding="utf-8") as f:
            prev = json.load(f)
        for item in prev.get("items", []):
            existing_by_index[int(item["index"])] = item

    hash_cache: Dict[str, Dict[str, Any]] = {}
    sqlite_cache = AnalysisCache()
    rows: List[Dict[str, Any]] = []
    counts = {
        "total": len(images),
        "renamed": 0,
        "needs_review": 0,
        "errors": 0,
        "duplicates_reused": 0,
        "skipped_existing": 0,
    }

    last_api_call = 0.0

    for img in images:
        idx = int(img["index"])
        original_name = img["original_name"]
        ext = img["extension"]
        src_path = img["extracted_path"]
        sha256 = img["sha256"]

        # Skip already-successful items in retry-errors-only mode
        if retry_errors_only and idx in existing_by_index:
            prev_row = existing_by_index[idx]
            if prev_row.get("status") != "ERROR":
                rows.append(prev_row)
                counts["skipped_existing"] += 1
                if prev_row.get("status") == "RENAMED":
                    counts["renamed"] += 1
                elif prev_row.get("status") == "NEEDS_REVIEW":
                    counts["needs_review"] += 1
                continue

        row: Dict[str, Any] = {
            "index": idx,
            "original_name": original_name,
            "new_filename": "",
            "category": "unknown",
            "author": "",
            "year": "",
            "surname": "",
            "initials": "",
            "copies": "",
            "confidence": 0.0,
            "provider": "",
            "status": "",
            "notes": "",
        }

        try:
            if sha256 in hash_cache:
                analysis = hash_cache[sha256]
                counts["duplicates_reused"] += 1
                row["notes"] = f"Duplicate of {img.get('is_duplicate_of') or 'earlier image'} (cached result reused)"
            else:
                cached = sqlite_cache.get(sha256, model)
                if cached is not None:
                    analysis = cached
                    hash_cache[sha256] = analysis
                    counts["duplicates_reused"] += 1
                    row["notes"] = "Loaded from persistent SQLite cache"
                else:
                    if delay_seconds > 0 and last_api_call > 0:
                        wait = delay_seconds - (time.time() - last_api_call)
                        if wait > 0:
                            time.sleep(wait)
                    analysis = analyze_book_image(src_path, model_name=model)
                    last_api_call = time.time()
                    hash_cache[sha256] = analysis
                    sqlite_cache.set(sha256, model, analysis)
                    row["notes"] = analysis.get("notes") or ""

            confidence = float(analysis.get("confidence") or 0.0)
            category = analysis.get("category") or "unknown"

            row["category"] = category
            row["author"] = analysis.get("author") or ""
            row["year"] = analysis.get("year") or ""
            row["surname"] = analysis.get("surname") or ""
            row["initials"] = analysis.get("initials") or ""
            row["copies"] = analysis.get("copies") if analysis.get("copies") is not None else ""
            row["confidence"] = round(confidence, 3)
            row["provider"] = analysis.get("provider") or model

            naming = _decide_filename(analysis, ext)

            if naming and naming.valid and confidence >= min_confidence:
                final_name = _resolve_collision(renamed_dir, naming.filename)
                shutil.copy2(src_path, os.path.join(renamed_dir, final_name))
                row["new_filename"] = final_name
                row["status"] = "RENAMED"
                counts["renamed"] += 1
            else:
                reason = naming.reason if naming and not naming.valid else (
                    f"Low confidence ({confidence:.2f} < {min_confidence:.2f})"
                    if naming and naming.valid
                    else "Unclassified image"
                )
                review_name = _resolve_collision(review_dir, original_name)
                shutil.copy2(src_path, os.path.join(review_dir, review_name))
                row["new_filename"] = review_name
                row["status"] = "NEEDS_REVIEW"
                row["notes"] = f"{reason}; {row['notes']}".strip("; ")
                counts["needs_review"] += 1

            # Clean up old error copy if retrying succeeded
            if retry_errors_only:
                old_err = os.path.join(errors_dir, original_name)
                if os.path.exists(old_err):
                    os.remove(old_err)

        except AllProvidersLimitedError as exc:
            err_name = _resolve_collision(errors_dir, original_name)
            if os.path.exists(src_path) and not os.path.exists(os.path.join(errors_dir, original_name)):
                shutil.copy2(src_path, os.path.join(errors_dir, err_name))
            row["status"] = "ERROR"
            row["notes"] = str(exc)
            counts["errors"] += 1
            rows.append(row)
            elapsed = round(time.time() - start_time, 2)
            summary = {
                **counts,
                "elapsed_seconds": elapsed,
                "min_confidence": min_confidence,
                "model": model,
                "paused": True,
            }
            report_csv_path = _save_reports(report_dir, summary, rows)
            print(
                json.dumps({
                    "event": "paused",
                    "warning": str(exc),
                    "summary": summary,
                    "report_csv": report_csv_path,
                }),
                flush=True,
            )
            sys.exit(3)

        except Exception as exc:
            err_name = _resolve_collision(errors_dir, original_name)
            if os.path.exists(src_path) and not os.path.exists(os.path.join(errors_dir, original_name)):
                shutil.copy2(src_path, os.path.join(errors_dir, err_name))
            row["status"] = "ERROR"
            row["notes"] = str(exc)
            counts["errors"] += 1

        rows.append(row)
        print(
            json.dumps({
                "event": "progress",
                "completed": len(rows),
                "total": len(images),
                "original_name": original_name,
                "status": row["status"],
                "new_filename": row["new_filename"],
                "notes": row["notes"],
            }),
            flush=True,
        )

    elapsed = round(time.time() - start_time, 2)
    summary = {
        **counts,
        "elapsed_seconds": elapsed,
        "min_confidence": min_confidence,
        "model": model,
    }

    report_csv_path = _save_reports(report_dir, summary, rows)
    print(json.dumps({"event": "complete", "summary": summary, "report_csv": report_csv_path}), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Thesis Book Renamer AI Worker")
    parser.add_argument("manifest", help="Path to manifest.json generated by the Rust engine")
    parser.add_argument("--min-confidence", type=float, default=0.85, help="Minimum confidence for auto-rename")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="Gemini model name")
    parser.add_argument("--delay", type=float, default=4.2, help="Seconds between API calls to stay under rate limits")
    parser.add_argument("--retry-errors", action="store_true", help="Only re-process items marked ERROR in report.json")
    args = parser.parse_args()

    if not os.path.exists(args.manifest):
        print(f"Error: manifest not found: {args.manifest}", file=sys.stderr)
        sys.exit(1)

    process_manifest(
        args.manifest,
        min_confidence=args.min_confidence,
        model=args.model,
        delay_seconds=args.delay,
        retry_errors_only=args.retry_errors,
    )


if __name__ == "__main__":
    main()


