# SlideLab

**A local, Canva-style visual editor for AI-generated HTML/CSS carousels.**  
Drag, resize, reorder layers, edit text inline, save clean HTML back to disk, and export pixel-perfect PNG slides—with zero `npm` or `pip` dependencies.

> Want an AI workflow to generate on-brand slides for SlideLab? Pair it with the **[SlideLab Carousel Skill](https://github.com/brhm-labs/slidelab-carousel-skill)**.

---

## Setup with Your AI Agent

Using **Antigravity, Cursor, Claude Code, OpenCode, or Cline**? Paste this prompt into your agent:

```text
Clone https://github.com/brhm-labs/slidelab into a local folder called slidelab, read AGENTS.md, verify that Python 3.10+ and a Chromium-based browser (Chrome, Chromium, or Edge) are available, and launch SlideLab so I can preview the demo carousel.
```

---

## Manual Quick Start

**Requirements:** Python 3.10+ (standard library only) and Google Chrome, Chromium, or Microsoft Edge (for PNG export).

### Windows (PowerShell)
```powershell
git clone https://github.com/brhm-labs/slidelab
cd slidelab
python studio.py --folder examples/demo-carousel --open
```
*(Or double-click `open-studio.bat`.)*

### macOS / Linux
```bash
git clone https://github.com/brhm-labs/slidelab
cd slidelab
python3 studio.py --folder examples/demo-carousel --open
```
*(Or run `chmod +x open-studio.sh && ./open-studio.sh`.)*

Then open **http://127.0.0.1:5050** in your browser.

---

## Features

- **Canva-style canvas editing:** Click to select, drag to move, 8 corner/edge resize handles, arrow-key nudging (`1px` / `Shift+Arrow` = `10px`), Undo/Redo (`Ctrl+Z` / `Ctrl+Y`), and Duplicate (`Ctrl+D`).
- **Layers panel:** Reorder `z-index` (Bring Forward / Send Backward), Hide/Show, Lock/Unlock, Duplicate, and Delete.
- **Inline text & RTL/LTR support:** Double-click any text to edit directly on the slide; adjust font size, weight, line height, letter spacing, alignment, colors, padding, radius, rotation, opacity, and toggle **RTL / LTR**.
- **Snap guides & safe-zone overlay:** Toggleable center snap guides and safe-margin overlay that auto-adapt to your slide dimensions (`1080×1350`, `1080×1440`, `1080×1080`, `1080×1920`, `1920×1080`, etc.).
- **Clean HTML saving:** Strips all editor overlays, scripts, and temporary attributes before writing back to disk—preserving portable relative asset paths.
- **Zero pip dependencies & local PNG export:** Runs on Python 3 standard library only and exports crisp, pixel-accurate PNGs via your local Chrome, Chromium, or Edge browser.
- **Built-in folder picker:** Switch between decks or click **Open** to load any flat or structured carousel folder on your machine.

---

## CLI Options & Environment Variables

| Option / Variable | Default | Description |
| --- | --- | --- |
| `--folder <path>` | `examples/demo-carousel` | Path to a carousel folder (flat or structured) to open on launch |
| `--port <number>` | `5050` | Local server port |
| `--host <address>` | `127.0.0.1` | Server bind address |
| `--open` | *(off)* | Automatically open the live URL in your default browser |
| `CHROME_PATH` | *(auto-detected)* | Optional env var pointing to a custom Chrome/Chromium/Edge binary |

---

## Project Folder Structure

SlideLab works with both structured carousel folders and flat folders containing `.html` files:

```text
my-carousel/
├── html/          # slide-01.html, slide-02.html, ... (flat *.html in root also supported)
├── assets/        # local images referenced with relative paths (e.g. ../assets/badge.svg)
└── exports/       # auto-created when you export PNG slides
```

---

## License

Released under the [MIT License](./LICENSE).
