from __future__ import annotations

import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.config import settings


def detect_chromium_binary(explicit_path: str | None = None) -> str | None:
    """Auto-detect local Chrome, Edge, or Chromium across Windows, macOS, and Linux."""
    env_override = (explicit_path or settings.chrome_path or "").strip()
    if env_override and Path(env_override).is_file():
        return str(Path(env_override))

    system = platform.system().lower()
    candidates: list[str] = []

    if system == "windows":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates.extend(
            [
                os.path.join(program_files, "Google", "Chrome", "Application", "chrome.exe"),
                os.path.join(program_files_x86, "Google", "Chrome", "Application", "chrome.exe"),
                os.path.join(local_app_data, "Google", "Chrome", "Application", "chrome.exe"),
                os.path.join(program_files, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(program_files_x86, "Microsoft", "Edge", "Application", "msedge.exe"),
                os.path.join(local_app_data, "Microsoft", "Edge", "Application", "msedge.exe"),
            ]
        )
    elif system == "darwin":
        candidates.extend(
            [
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
            ]
        )
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                return found

    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


class PDFExportUnavailableError(RuntimeError):
    """Raised when no local Chrome/Edge/Chromium binary is available for headless PDF rendering."""


def render_html_to_pdf_bytes(html_content: str, explicit_chrome_path: str | None = None) -> bytes:
    """Render standalone HTML (sharing cv-print.css) to ATS-friendly selectable PDF via headless Chromium."""
    binary = detect_chromium_binary(explicit_chrome_path)
    if not binary:
        raise PDFExportUnavailableError(
            "No local Chrome, Edge, or Chromium browser was found. Use the Print view or set CHROME_PATH in .env."
        )

    with tempfile.TemporaryDirectory(prefix="cv_tailor_pdf_") as tmpdir:
        tmp = Path(tmpdir)
        html_path = tmp / "document.html"
        pdf_path = tmp / "document.pdf"
        user_data_dir = tmp / "profile"
        html_path.write_text(html_content, encoding="utf-8")

        base_flags = [
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-crash-reporter",
            "--no-pdf-header-footer",
            f"--user-data-dir={user_data_dir}",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        attempts = [
            [binary, "--headless=new", *base_flags],
            [binary, "--headless=new", "--no-sandbox", *base_flags],
            [binary, "--headless", "--no-sandbox", *base_flags],
        ]
        last_err = ""
        for cmd in attempts:
            result = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if pdf_path.is_file() and pdf_path.stat().st_size > 0:
                return pdf_path.read_bytes()
            last_err = (result.stderr or result.stdout or "").strip()

        raise PDFExportUnavailableError(
            f"Headless PDF rendering failed (falling back to Print view): {last_err[:300]}"
        )
