# Thesis Book Renamer

A standalone Windows desktop application that automatically analyzes and renames thesis book photographs using AI vision models. Packaged as a zero-install setup—no Python, Rust, or .NET installation required.

## Features

- **Zero-Install Windows Setup:** Bundled with the self-contained .NET 11 Desktop Runtime, compiled Rust engine (`thesis_renamer_engine.exe`), and standalone Python AI worker (`thesis_ai_worker.exe`).
- **Free-Tier Multi-Provider Fallback:** Automatically tries **Google Gemini** first, then falls back to **OpenRouter** (`openrouter/free` / `:free` models only) and **Groq** if a provider hits a rate limit.
- **No Surprise Charges:** Enforces free-tier usage only; if all configured providers hit their daily/minute quota, progress is saved and the batch pauses cleanly (exit code `3`) so you can resume later with **Retry Failed Only**.
- **Built-In API Key Manager:** Enter and save your own API keys once directly inside the app's **API Keys** window (stored locally in `src\ai_worker\.env`).
- **Standard Windows Integration:** Includes a custom application icon, automatic Desktop shortcut, Start Menu folder, and built-in uninstaller (`unins000.exe`) registered in Windows Settings → Apps.

## Installation

1. Go to the **Releases** section on the right side of this repository.
2. Download **`ThesisBookRenamer-Setup-v1.1.0.exe`**.
3. Run the installer (no administrator rights required). It automatically creates a Desktop shortcut and Start Menu entry.
4. Launch **Thesis Book Renamer**.

## First-Time Setup (API Keys)

Because this release does not include pre-loaded credentials, each user enters their own free-tier API keys once:

1. Open **Thesis Book Renamer** and click **API Keys**.
2. Paste your free **Google Gemini** API key (primary).
3. *(Optional)* Paste your free **OpenRouter** and **Groq** API keys as automatic backup providers.
4. Click **Save Keys**.

Your keys are saved locally to `%LOCALAPPDATA%\Programs\ThesisBookRenamer\src\ai_worker\.env` and are never committed or shared.

> **Note:** All API providers stay free unless you manually add billing information on their websites. If you hit rate limits, simply wait for the quota reset and click **Retry Failed Only**.

## Uninstalling

You can uninstall **Thesis Book Renamer** anytime through:
- **Start Menu → Thesis Book Renamer → Uninstall Thesis Book Renamer**
- **Windows Settings → Apps → Installed apps → Thesis Book Renamer → Uninstall**

## Project Structure

- `src/desktop/` — WPF desktop frontend (.NET 11, self-contained publish)
- `src/engine/` — Rust processing engine
- `src/ai_worker/` — Python AI vision worker (bundled via PyInstaller into `thesis_ai_worker.exe`)
- `installer.iss` — Inno Setup 7 script used to build `ThesisBookRenamer-Setup-v1.1.0.exe`

## Building from Source (Optional)

1. Build the Python worker with PyInstaller (`thesis_ai_worker.exe`).
2. Build the Rust engine in release mode (`cargo build --release`).
3. Publish the WPF app self-contained for `win-x64`.
4. Compile `installer.iss` using **Inno Setup 7** (`ISCC.exe`).
