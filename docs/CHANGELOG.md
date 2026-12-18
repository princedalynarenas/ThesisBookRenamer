# Changelog - Thesis Book Renamer

## [Unreleased]

### Milestone 0 – Environment Verification (Completed)
- Verified project directory `D:\ThesisBookRenamer`.
- Verified Git 2.56.1, .NET SDK 11.0.101 (with WPF template), Python 3.13.11 / pip 26.3, Rust 1.100.1 / Cargo 1.100.1.
- Installed and verified C++ Build Tools (Visual Studio Community 2026) for Rust MSVC toolchain.

### Milestone 1 – Project Initialization (Completed)
- Initialized Git repository and added `.gitignore` (protecting `.env`, secrets, build artifacts, databases, and sample outputs).
- Created project folder structure (`src/desktop`, `src/engine`, `src/ai_worker`, `docs`, `tests`).
- Initialized Rust processing engine (`src/engine/thesis_renamer_engine`) and verified `cargo run`.
- Initialized C# WPF desktop app (`src/desktop/ThesisBookRenamer.Desktop`) and verified `dotnet build`.
- Created Python AI worker virtual environment (`src/ai_worker/.venv`), upgraded `pip`, added `main.py`, and verified execution.

## Milestone 2 – Core Processing
- Built Rust engine for safe ZIP extraction, SHA-256 duplicate detection, and manifest generation.
- Built Python AI worker with Gemini 3.5 Flash-Lite structured JSON extraction (front covers and spines).
- Added strict filename generator/validator (naming.py) with 1 COPY / N COPIES pluralization and unit tests.
- Added automatic retry with exponential backoff for transient 429/503 API errors.
- Built C# WPF Desktop UI with live progress bar, speed, dynamic ETA, and detailed error logging.
- Verified on full 323-image batch (242 renamed, 5 needs review, 76 transient 429/503 now handled by retry).

## Milestone 3 – AI Accuracy & Recovery (Part 1)
- Added --retry-errors and --delay (4.2s) pacing to src/ai_worker/main.py.
- Recovered all 76 previously failed 429/503 images from the 323-image batch.
- Verified final batch result: 311 RENAMED, 12 NEEDS_REVIEW, 0 ERRORS.

## Milestone 3 – AI Accuracy (Completed)
- Tightened SYSTEM_PROMPT in gemini_analyzer.py to reject multi-author shelf photos and ignore background books.
- Added letter-confusion double-check guidance (G/C, Y/N, I/L, Q/G).
- Added multi-author safety guard in naming.py (routes comma-separated or overly long surnames to NEEDS_REVIEW).

## Milestone 4 – Performance & Persistent Caching (Completed)
- Added persistent SQLite SHA-256 cache (src/ai_worker/cache.py).
- Wired AnalysisCache into main.py to skip redundant API calls across batches and ZIP files.
- Updated .gitignore to exclude local *.db cache files.

## Milestone 5 – Desktop Interface Upgrades (Completed)
- Added Options bar in MainWindow.xaml: Min Confidence (0.85), API Delay (4.2s), and Retry Failed Only (--retry-errors).
- Wired options controls into Python AI worker arguments in MainWindow.xaml.cs.
- Preserved existing live progress bar, speed, dynamic ETA, Cancel, and Open Output Folder controls.
- Updated footer to Milestone 5 Build.

## Milestone 6 – Reliability & Testing (Completed)
- Added unit tests for SQLite AnalysisCache (src/ai_worker/test_cache.py).
- Fixed Windows SQLite handle leak in cache.py using contextlib.closing().
- Verified 6/6 Python unit tests passing, Rust engine compiles/tests clean, and WPF Release build succeeds.

## Multi-Provider Free-Tier Fallback (Pre-Milestone 7)
- Added free-tier fallback chain in gemini_analyzer.py: Gemini -> OpenRouter (:free) -> Groq (free).
- Enforced strict no-paid-mode guard (AllProvidersLimitedError).
- Updated main.py to save progress immediately, emit a 'paused' warning event, and exit cleanly (code 3) when all configured free providers hit their limit.
- Documented optional fallback keys in .env.example.

## Milestone 7 – Release (Completed)
- Added WPF warning dialog and paused state for exit code 3 (all free-tier API providers reached limit).
- Replaced hardcoded D:\ThesisBookRenamer paths with relative path resolution in MainWindow.xaml.cs.
- App now automatically prefers the optimized Rust release binary when available.
- Built optimized Rust engine (release) and WPF Desktop App (Release) as v1.0.0.

## v1.1.0 – In-App API Keys Dialog
- Added ApiKeysWindow (WPF) so all users can configure and permanently save their Gemini (primary), OpenRouter (:free), and Groq (free) API keys without editing .env files manually.
- Added API Keys button next to Open Output Folder in MainWindow.xaml.
- Verified clean Release build (0 errors).

## v1.1.0 – In-App API Keys Dialog & Scrollable Layout
- Added ApiKeysWindow (WPF) so all users can configure and permanently save their Gemini (primary), OpenRouter (:free), and Groq (free) API keys without editing .env files manually.
- Wrapped API Keys form in a ScrollViewer and made the dialog resizable so no fields are clipped.
- Added API Keys button next to Open Output Folder in MainWindow.xaml.
- Verified clean Release build (0 errors).
