# SlideLab — AI Agent Instructions

## What This Is
**SlideLab** is a local, Canva-style visual editor and PNG exporter for HTML/CSS carousel slides. It lets users visually adjust AI-generated `.html` slides (drag, resize, reorder layers, edit text inline, toggle RTL/LTR, tweak colors/spacing) and save clean, overlay-free HTML back to disk before exporting pixel-perfect PNGs.

## Requirements
- **Python 3.10+** — uses the Python standard library only (**zero `pip` packages required**).
- **Chromium-based browser** (for PNG export only) — Google Chrome, Chromium, or Microsoft Edge installed locally, or set the `CHROME_PATH` environment variable to the browser executable.

## How to Run
From the SlideLab directory:

```bash
# Default launch (opens bundled demo carousel at http://127.0.0.1:5050)
python studio.py

# Open a specific carousel folder on a custom port and launch the browser
python studio.py --folder <path> --port 5050 --open
```

Supported CLI flags:
- `--folder <path>` — Carousel folder to open on launch (flat or structured).
- `--port <port>` — Local HTTP port (default: `5050`).
- `--host <host>` — Bind address (default: `127.0.0.1`).
- `--open` — Automatically open the studio URL in the default browser.

## Standard Carousel Folder Structure
SlideLab supports **both** structured and flat folders:

```text
<project>/<carousel-name>/
  html/      # slide-01.html, slide-02.html, ... (or flat *.html files in the root)
  assets/    # local images referenced via relative paths (e.g. ../assets/image.png)
  exports/   # auto-created PNG exports (slide-01.png, slide-02.png, ...)
```

Slide authoring guidelines:
- Each slide should be a standalone `.html` file with a `.slide` container defining explicit `width` and `height` in pixels (e.g., `1080px × 1350px`, `1080px × 1440px`, `1080px × 1080px`, `1080px × 1920px`). SlideLab auto-detects dimensions from the slide CSS.
- Always reference local images using **relative paths** (e.g., `../assets/photo.png` from `html/`, or `assets/photo.png` from a flat folder) so the deck stays portable.
- For mixed RTL/LTR languages (Arabic, Hebrew, etc.), set `dir="rtl"` on the slide/container and isolate inline LTR tokens with `dir="ltr"` and `unicode-bidi: isolate`.

## Mandatory Preview-First Workflow Rule
Whenever the user asks you to create or edit a carousel:

1. **Generate or update the `.html` slide files first** inside `<carousel>/html/` (or the user's flat slide folder). Do **not** batch-export final PNGs yet.
2. **Start (or point) SlideLab** at that folder:
   ```bash
   python studio.py --folder <path-to-carousel>
   ```
3. **Share the exact local preview URL** with the user (default: `http://127.0.0.1:5050`).
4. **WAIT for the user to visually inspect, tweak, and approve** the slides in SlideLab before exporting final PNGs (or let them click **Export Slide** / **Export All** directly in the SlideLab UI).
5. **Never overwrite the user's saved SlideLab edits:** Once the user edits and saves slides in SlideLab, treat the `.html` files on disk as the source of truth—do not blindly overwrite them with a generator script unless the user explicitly asks to regenerate from scratch.
