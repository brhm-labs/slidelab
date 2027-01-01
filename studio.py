"""
SlideLab — Local Canva-style visual HTML slide editor & PNG exporter.
Zero third-party Python dependencies (Python 3 standard library only).

Usage:
    python studio.py
    python studio.py --folder examples/demo-carousel --port 5055
    python studio.py --host 127.0.0.1 --port 5050 --open
"""

import argparse
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STUDIO_DIR = Path(__file__).resolve().parent
STUDIO_HTML = STUDIO_DIR / "studio.html"
EXAMPLES_DIR = STUDIO_DIR / "examples"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5050
DEFAULT_WIDTH = 1080
DEFAULT_HEIGHT = 1350


def find_browser() -> str:
    """Locate Chrome, Chromium, or Edge across Windows, macOS, and Linux."""
    env_browser = os.environ.get("CHROME_PATH", "").strip()
    if env_browser and Path(env_browser).is_file():
        return env_browser

    candidates: list[str] = []
    if sys.platform == "win32":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            str(Path(program_files) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(program_files_x86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(local_app_data) / "Google" / "Chrome" / "Application" / "chrome.exe") if local_app_data else "",
            str(Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(program_files_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ]

    for path in candidates:
        if path and Path(path).is_file():
            return path

    for cmd in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "chrome"):
        found = shutil.which(cmd)
        if found:
            return found
    return ""


def missing_browser_message() -> str:
    if sys.platform == "win32":
        hint = "winget install Google.Chrome"
    elif sys.platform == "darwin":
        hint = "brew install --cask google-chrome"
    else:
        hint = "sudo apt install chromium-browser"
    return (
        "No Chromium-based browser (Chrome, Chromium, or Edge) was found for PNG export. "
        f"Install one with: `{hint}` (or set the CHROME_PATH environment variable)."
    )


def to_file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def detect_slide_dimensions(slides_dir: Path) -> tuple[int, int]:
    """Auto-detect slide width & height from CSS inside the first .html slide."""
    html_files = sorted([p for p in slides_dir.glob("*.html") if p.is_file()])
    if not html_files:
        return DEFAULT_WIDTH, DEFAULT_HEIGHT
    try:
        text = html_files[0].read_text(encoding="utf-8", errors="ignore")
        for pattern in (
            r"\.slide\s*\{[^}]*?width\s*:\s*(\d+)px[^}]*?height\s*:\s*(\d+)px",
            r"html\s*,\s*body\s*\{[^}]*?width\s*:\s*(\d+)px[^}]*?height\s*:\s*(\d+)px",
        ):
            m = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
            if m:
                w, h = int(m.group(1)), int(m.group(2))
                if 300 <= w <= 4000 and 300 <= h <= 4000:
                    return w, h
    except Exception:
        pass
    return DEFAULT_WIDTH, DEFAULT_HEIGHT


def resolve_project_folder(raw_folder: Path) -> dict:
    """
    Resolve either:
      - Structured layout: <folder>/html/ (or _html/), <folder>/assets/, <folder>/exports/
      - Direct html/_html subfolder: parent is project root
      - Flat folder containing *.html slides: exports go to <folder>/exports/
    """
    folder = raw_folder.resolve()
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Folder does not exist: {folder}")

    if folder.name in ("html", "_html"):
        slides_dir = folder
        project_dir = folder.parent
        exports_dir = project_dir / "exports"
        assets_dir = project_dir / "assets"
    elif (folder / "html").is_dir() and any((folder / "html").glob("*.html")):
        project_dir = folder
        slides_dir = folder / "html"
        exports_dir = project_dir / "exports"
        assets_dir = project_dir / "assets"
    elif (folder / "_html").is_dir() and any((folder / "_html").glob("*.html")):
        project_dir = folder
        slides_dir = folder / "_html"
        exports_dir = project_dir / "exports"
        assets_dir = project_dir / "assets"
    else:
        project_dir = folder
        slides_dir = folder
        exports_dir = project_dir / "exports"
        assets_dir = project_dir / "assets"

    html_files = sorted([p.name for p in slides_dir.glob("*.html") if p.is_file()])
    width, height = detect_slide_dimensions(slides_dir)
    return {
        "projectName": project_dir.name,
        "projectDir": project_dir,
        "slidesDir": slides_dir,
        "exportsDir": exports_dir,
        "assetsDir": assets_dir,
        "slides": html_files,
        "width": width,
        "height": height,
    }


def _count_html_in_folder(folder: Path) -> int:
    for sub in ("html", "_html"):
        d = folder / sub
        if d.is_dir():
            cnt = len([p for p in d.glob("*.html") if p.is_file()])
            if cnt > 0:
                return cnt
    return len([p for p in folder.glob("*.html") if p.is_file()])


def discover_projects(recent_paths: list[Path]) -> list[dict]:
    """List bundled examples plus any recently opened folders."""
    seen: set[str] = set()
    found: list[dict] = []

    def _add(folder: Path, group: str):
        try:
            resolved = folder.resolve()
        except Exception:
            return
        key = str(resolved).lower()
        if key in seen or not resolved.is_dir():
            return
        cnt = _count_html_in_folder(resolved)
        if cnt <= 0:
            return
        seen.add(key)
        found.append({
            "name": resolved.name,
            "group": group,
            "path": str(resolved),
            "slideCount": cnt,
        })

    for rp in recent_paths:
        _add(rp, "Opened Folders")

    if EXAMPLES_DIR.is_dir():
        for child in sorted(EXAMPLES_DIR.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir():
                _add(child, "Examples")

    return found


def pick_folder_dialog(initial_dir: Path) -> tuple[str, bool]:
    """
    Open a native OS folder picker (Windows, macOS, Linux).
    Returns (selected_path, supported).
    """
    start_dir = initial_dir if initial_dir.exists() else STUDIO_DIR

    if sys.platform == "win32":
        start_escaped = str(start_dir).replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$f.Description = 'Select a Carousel folder (flat or containing html/)'; "
            f"$f.SelectedPath = '{start_escaped}'; "
            "$f.ShowNewFolderButton = $false; "
            "$top = New-Object System.Windows.Forms.Form; "
            "$top.TopMost = $true; "
            "if ($f.ShowDialog($top) -eq [System.Windows.Forms.DialogResult]::OK) { "
            "  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "  Write-Output $f.SelectedPath "
            "}"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps_script], capture_output=True, text=True)
        return res.stdout.strip(), True

    if sys.platform == "darwin":
        script = 'POSIX path of (choose folder with prompt "Select a Carousel folder")'
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        return res.stdout.strip(), True

    # Linux: try zenity, kdialog, then tkinter
    if shutil.which("zenity"):
        res = subprocess.run(
            ["zenity", "--file-selection", "--directory", "--title=Select a Carousel folder", f"--filename={start_dir}/"],
            capture_output=True,
            text=True,
        )
        return res.stdout.strip(), True

    if shutil.which("kdialog"):
        res = subprocess.run(
            ["kdialog", "--getexistingdirectory", str(start_dir)],
            capture_output=True,
            text=True,
        )
        return res.stdout.strip(), True

    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        chosen = filedialog.askdirectory(initialdir=str(start_dir), title="Select a Carousel folder")
        root.destroy()
        return chosen or "", True
    except Exception:
        return "", False


def rewrite_uris_for_preview(html: str, slides_dir: Path) -> str:
    """Rewrite local relative paths and file:/// URIs to /api/local-asset?path=... for iframe preview."""
    def _replace_file_uri(match: re.Match) -> str:
        prefix, raw_uri, suffix = match.group(1), match.group(2), match.group(3)
        local_path = urllib.parse.unquote(raw_uri[len("file:///"):])
        encoded = urllib.parse.quote(local_path, safe="")
        return f"{prefix}/api/local-asset?path={encoded}{suffix}"

    html = re.sub(
        r'''((?:src|href)\s*=\s*["'])(file:///[^"']+)(["'])''',
        _replace_file_uri,
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r'''(url\(\s*["']?)(file:///[^"')]+)(["']?\s*\))''',
        _replace_file_uri,
        html,
        flags=re.IGNORECASE,
    )

    def _replace_rel_src(match: re.Match) -> str:
        prefix, val, suffix = match.group(1), match.group(2), match.group(3)
        if val.startswith(("http://", "https://", "data:", "/", "file:", "#")):
            return match.group(0)
        candidate = (slides_dir / val).resolve()
        if candidate.is_file():
            encoded = urllib.parse.quote(candidate.as_posix(), safe="")
            return f"{prefix}/api/local-asset?path={encoded}{suffix}"
        return match.group(0)

    html = re.sub(
        r'''(\bsrc\s*=\s*["'])([^"']+)(["'])''',
        _replace_rel_src,
        html,
        flags=re.IGNORECASE,
    )
    return html


def rewrite_preview_uris_for_save(html: str, slides_dir: Path, project_dir: Path) -> str:
    """
    Convert /api/local-asset?path=... back to clean portable relative paths when inside the project,
    or file:/// URIs if pointing outside the project directory.
    """
    def _restore(match: re.Match) -> str:
        prefix, encoded_path, suffix = match.group(1), match.group(2), match.group(3)
        local_path = Path(urllib.parse.unquote(encoded_path)).resolve()
        try:
            # Prefer portable relative path if the asset lives inside the project folder
            local_path.relative_to(project_dir.resolve())
            rel = os.path.relpath(str(local_path), str(slides_dir.resolve())).replace("\\", "/")
            return f"{prefix}{rel}{suffix}"
        except ValueError:
            return f"{prefix}{local_path.as_uri()}{suffix}"

    html = re.sub(
        r'''((?:src|href)\s*=\s*["'])(?:https?://[^/"']+)?/api/local-asset\?path=([^"']+)(["'])''',
        _restore,
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r'''(url\(\s*["']?)(?:https?://[^/"']+)?/api/local-asset\?path=([^"')]+)(["']?\s*\))''',
        _restore,
        html,
        flags=re.IGNORECASE,
    )
    return html


def sanitize_saved_html(html: str, slides_dir: Path, project_dir: Path) -> str:
    """Strip all editor overlays, styles, scripts, and transient attributes before saving."""
    html = re.sub(r"<style[^>]*data-studio-editor[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<script[^>]*data-studio-editor[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<div[^>]*data-studio-overlay[^>]*>.*?</div>", "", html, flags=re.DOTALL | re.IGNORECASE)
    for attr in ("data-studio-id", "data-studio-locked", "data-studio-hidden", "contenteditable", "spellcheck"):
        html = re.sub(rf'\s+{attr}(?:="[^"]*"|=\'[^\']*\')?', "", html, flags=re.IGNORECASE)
    html = rewrite_preview_uris_for_save(html, slides_dir, project_dir)
    return html


def export_slides_headless(browser_path: str, slide_paths: list[Path], exports_dir: Path, width: int, height: int) -> list[dict]:
    if not browser_path:
        raise RuntimeError(missing_browser_message())

    exports_dir.mkdir(parents=True, exist_ok=True)
    results = []
    prof = tempfile.mkdtemp(prefix="slidelab_export_")
    try:
        for html_path in slide_paths:
            png_path = exports_dir / f"{html_path.stem}.png"
            cmd = [
                browser_path,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                f"--user-data-dir={prof}",
                f"--window-size={width},{height}",
                "--virtual-time-budget=4000",
                f"--screenshot={png_path}",
                to_file_uri(html_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            ok = res.returncode == 0 and png_path.exists()
            results.append({
                "slide": html_path.name,
                "ok": ok,
                "output": str(png_path),
                "url": f"/api/exports/{png_path.name}",
                "error": "" if ok else (res.stderr.strip() or f"Browser exited with code {res.returncode}"),
            })
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    return results


class StudioServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, *, initial_project: dict | None, browser_path: str):
        super().__init__(server_address, handler_cls)
        self.browser_path = browser_path
        self.recent_projects: list[Path] = []
        self.project_name = ""
        self.project_dir: Path | None = None
        self.slides_dir: Path | None = None
        self.exports_dir: Path | None = None
        self.assets_dir: Path | None = None
        self.width = DEFAULT_WIDTH
        self.height = DEFAULT_HEIGHT
        if initial_project:
            self.apply_project(initial_project)

    def apply_project(self, proj: dict):
        self.project_name = proj["projectName"]
        self.project_dir = proj["projectDir"]
        self.slides_dir = proj["slidesDir"]
        self.exports_dir = proj["exportsDir"]
        self.assets_dir = proj["assetsDir"]
        self.width = proj["width"]
        self.height = proj["height"]
        if self.project_dir not in self.recent_projects:
            self.recent_projects.insert(0, self.project_dir)

    def get_config_dict(self) -> dict:
        return {
            "projectName": self.project_name,
            "projectDir": str(self.project_dir) if self.project_dir else "",
            "slidesDir": str(self.slides_dir) if self.slides_dir else "",
            "exportsDir": str(self.exports_dir) if self.exports_dir else "",
            "width": self.width,
            "height": self.height,
            "browserFound": bool(self.browser_path),
            "browserHint": "" if self.browser_path else missing_browser_message(),
        }


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[studio] {self.address_string()} {fmt % args}")

    def _send_json(self, data: dict | list, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _safe_slide_path(self, name: str) -> Path | None:
        if not self.server.slides_dir:
            return None
        clean = os.path.basename(urllib.parse.unquote(name))
        if not clean.endswith(".html"):
            return None
        target = (self.server.slides_dir / clean).resolve()
        if target.parent != self.server.slides_dir:
            return None
        return target

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/studio.html"):
            if not STUDIO_HTML.exists():
                self._send_json({"error": "studio.html not found"}, 404)
                return
            self._send_bytes(STUDIO_HTML.read_bytes(), "text/html; charset=utf-8")
            return

        if path == "/api/config":
            self._send_json(self.server.get_config_dict())
            return

        if path == "/api/projects":
            self._send_json({
                "projects": discover_projects(self.server.recent_projects),
                "current": str(self.server.project_dir) if self.server.project_dir else "",
            })
            return

        if path == "/api/slides":
            if not self.server.slides_dir:
                self._send_json({"slides": []})
                return
            slides = sorted([p.name for p in self.server.slides_dir.glob("*.html") if p.is_file()])
            self._send_json({"slides": slides})
            return

        if path.startswith("/api/slides/"):
            name = path[len("/api/slides/"):]
            slide_path = self._safe_slide_path(name)
            if not slide_path or not slide_path.exists():
                self._send_json({"error": "Slide not found"}, 404)
                return
            raw_html = slide_path.read_text(encoding="utf-8")
            preview_html = rewrite_uris_for_preview(raw_html, self.server.slides_dir)
            self._send_bytes(preview_html.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/api/local-asset":
            raw_p = qs.get("path", [""])[0]
            if not raw_p:
                self._send_json({"error": "Missing path"}, 400)
                return
            local_path = Path(urllib.parse.unquote(raw_p)).resolve()
            allowed_ext = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif", ".woff2", ".woff", ".ttf"}
            if not local_path.is_file() or local_path.suffix.lower() not in allowed_ext:
                self._send_json({"error": f"Asset not found or disallowed: {raw_p}"}, 404)
                return
            ctype, _ = mimetypes.guess_type(str(local_path))
            self._send_bytes(local_path.read_bytes(), ctype or "application/octet-stream")
            return

        if path.startswith("/api/exports/"):
            if not self.server.exports_dir:
                self._send_json({"error": "No active project"}, 400)
                return
            fname = os.path.basename(urllib.parse.unquote(path[len("/api/exports/"):]))
            target = (self.server.exports_dir / fname).resolve()
            if target.parent != self.server.exports_dir or not target.is_file():
                self._send_json({"error": "Export not found"}, 404)
                return
            ctype, _ = mimetypes.guess_type(str(target))
            self._send_bytes(target.read_bytes(), ctype or "image/png")
            return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/open-project":
            try:
                payload = self._read_json_body()
                raw_path = payload.get("path", "").strip()
                if not raw_path:
                    self._send_json({"ok": False, "error": "Missing folder path"}, 400)
                    return
                proj = resolve_project_folder(Path(raw_path).expanduser())
                if not proj["slides"]:
                    self._send_json({"ok": False, "error": f"No .html slides found in {proj['slidesDir']}"}, 400)
                    return
                self.server.apply_project(proj)
                self._send_json({
                    "ok": True,
                    "config": self.server.get_config_dict(),
                    "slides": proj["slides"],
                })
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 400)
            return

        if path == "/api/pick-folder":
            try:
                start = self.server.project_dir or EXAMPLES_DIR
                chosen, supported = pick_folder_dialog(start)
                if not supported:
                    self._send_json({"ok": False, "unsupported": True, "error": "Native folder dialog unavailable on this OS."})
                    return
                if not chosen:
                    self._send_json({"ok": False, "cancelled": True})
                    return
                proj = resolve_project_folder(Path(chosen))
                if not proj["slides"]:
                    self._send_json({"ok": False, "error": f"No .html slides found in {proj['slidesDir']}"}, 400)
                    return
                self.server.apply_project(proj)
                self._send_json({
                    "ok": True,
                    "config": self.server.get_config_dict(),
                    "slides": proj["slides"],
                })
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if path.startswith("/api/slides/") and path.endswith("/save"):
            name = path[len("/api/slides/"):-len("/save")]
            slide_path = self._safe_slide_path(name)
            if not slide_path:
                self._send_json({"ok": False, "error": "Invalid slide name"}, 400)
                return
            try:
                payload = self._read_json_body()
                html = payload.get("html", "")
                if not html.strip():
                    self._send_json({"ok": False, "error": "Empty HTML payload"}, 400)
                    return
                clean_html = sanitize_saved_html(html, self.server.slides_dir, self.server.project_dir)
                slide_path.write_text(clean_html, encoding="utf-8")
                self._send_json({"ok": True, "slide": slide_path.name, "bytes": len(clean_html.encode("utf-8"))})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/export":
            if not self.server.slides_dir or not self.server.exports_dir:
                self._send_json({"ok": False, "error": "Open a carousel folder first."}, 400)
                return
            try:
                payload = self._read_json_body()
                export_all = bool(payload.get("all"))
                requested = payload.get("slides") or []
                if export_all:
                    targets = sorted([p for p in self.server.slides_dir.glob("*.html") if p.is_file()])
                else:
                    targets = []
                    for name in requested:
                        sp = self._safe_slide_path(name)
                        if sp and sp.exists():
                            targets.append(sp)
                if not targets:
                    self._send_json({"ok": False, "error": "No slides selected to export."}, 400)
                    return
                results = export_slides_headless(
                    self.server.browser_path,
                    targets,
                    self.server.exports_dir,
                    self.server.width,
                    self.server.height,
                )
                all_ok = all(r["ok"] for r in results)
                self._send_json({"ok": all_ok, "results": results, "exportsDir": str(self.server.exports_dir)})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        if path == "/api/upload-asset":
            if not self.server.assets_dir:
                self._send_json({"ok": False, "error": "Open a carousel folder first."}, 400)
                return
            try:
                payload = self._read_json_body()
                filename = os.path.basename(payload.get("filename", "image.png"))
                filename = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
                data_url = payload.get("dataUrl", "")
                if "," not in data_url:
                    self._send_json({"ok": False, "error": "Invalid dataUrl"}, 400)
                    return
                _, b64 = data_url.split(",", 1)
                raw = base64.b64decode(b64)
                self.server.assets_dir.mkdir(parents=True, exist_ok=True)
                dest = (self.server.assets_dir / filename).resolve()
                dest.write_bytes(raw)
                encoded = urllib.parse.quote(dest.as_posix(), safe="")
                self._send_json({
                    "ok": True,
                    "path": str(dest),
                    "previewUrl": f"/api/local-asset?path={encoded}",
                })
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, 500)
            return

        self._send_json({"error": "Not found"}, 404)


def main():
    parser = argparse.ArgumentParser(description="SlideLab — local visual HTML slide editor")
    parser.add_argument("--folder", help="Path to a carousel folder (flat or containing html/)")
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"Bind address (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Server port (default: {DEFAULT_PORT})")
    parser.add_argument("--open", action="store_true", help="Open the studio URL in your default browser")
    args = parser.parse_args()

    initial_proj: dict | None = None
    if args.folder:
        folder_path = Path(args.folder).expanduser()
        if not folder_path.is_absolute():
            # Try relative to CWD first, then relative to STUDIO_DIR
            cwd_candidate = (Path.cwd() / folder_path).resolve()
            folder_path = cwd_candidate if cwd_candidate.exists() else (STUDIO_DIR / folder_path).resolve()
        try:
            initial_proj = resolve_project_folder(folder_path)
            if not initial_proj["slides"]:
                print(f"[warning] No .html slides found in: {initial_proj['slidesDir']}")
        except FileNotFoundError as err:
            print(f"[error] {err}")
            sys.exit(1)
    else:
        # Default to bundled demo carousel if present
        demo_dir = EXAMPLES_DIR / "demo-carousel"
        if demo_dir.is_dir():
            try:
                initial_proj = resolve_project_folder(demo_dir)
            except Exception:
                initial_proj = None

    browser = find_browser()

    try:
        server = StudioServer(
            (args.host, args.port),
            StudioHandler,
            initial_project=initial_proj,
            browser_path=browser,
        )
    except OSError as err:
        print(f"[error] Could not start server on {args.host}:{args.port} ({err}). Try a different --port.")
        sys.exit(1)

    url = f"http://{args.host}:{args.port}"
    print(f"SlideLab running at {url}")
    if initial_proj:
        print(f"  Folder  : {server.project_dir}")
        print(f"  Slides  : {len(initial_proj['slides'])} slide(s) ({server.width}x{server.height})")
        print(f"  Exports : {server.exports_dir}")
    else:
        print("  Folder  : None loaded — click 'Open' in the toolbar to select a carousel folder.")

    if browser:
        print(f"  Browser : {browser}")
    else:
        print(f"  Warning : {missing_browser_message()}")

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SlideLab...")
        server.server_close()


if __name__ == "__main__":
    main()
