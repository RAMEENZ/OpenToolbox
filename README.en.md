<p align="center">
  <a href="README.md">Français</a> · <b>English</b>
</p>

<p align="center">
  <img src="docs/banner.png" alt="OpenToolbox: 251 tools for your PDFs, images, videos, documents and files, with offline AI" width="100%">
</p>

<p align="center">
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest"><img src="https://img.shields.io/github/v/release/RAMEENZ/OpenToolbox?label=version&color=4f46e5" alt="Version"></a>
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases"><img src="https://img.shields.io/github/downloads/RAMEENZ/OpenToolbox/total?label=downloads&color=9333ea" alt="Downloads"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-2563eb" alt="Windows | macOS | Linux">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/RAMEENZ/OpenToolbox?label=license&color=16a34a" alt="MIT License"></a>
  <a href="https://github.com/RAMEENZ/OpenToolbox/actions/workflows/build.yml"><img src="https://github.com/RAMEENZ/OpenToolbox/actions/workflows/build.yml/badge.svg" alt="Build"></a>
</p>

<h1 align="center">OpenToolbox</h1>

<p align="center">
<b>251 desktop tools</b> for Windows, macOS and Linux, in English and French.<br>
Merge PDFs, resize a folder of photos or transcribe a recording on your computer. Free, with no ads or account.
</p>

<p align="center">
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-windows.zip"><img src="https://img.shields.io/badge/Download-Windows-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Download for Windows"></a>
  &nbsp;
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-macos-arm64.zip"><img src="https://img.shields.io/badge/Download-macOS-000000?style=for-the-badge&logo=apple&logoColor=white" alt="Download for macOS"></a>
  &nbsp;
  <a href="https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-linux-x86_64.tar.gz"><img src="https://img.shields.io/badge/Download-Linux-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Download for Linux"></a>
</p>

---

> **Language:** the interface is available in **English** and French. Choose it in **Preferences** (Ctrl+,) ›
> **Langue / Language**; it applies the next time OpenToolbox starts. Some calculators (income tax, French
> payroll, unemployment benefits…) follow French rules, as they were written for France.

**[Installation](#installation)** · [Quick start](#quick-start) · [Tool catalog in French](docs/OUTILS.md) ·
[Run from source](#run-from-source) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md)

## Quick start

Press **Ctrl+K** to find a tool or drop files onto the home screen to see compatible tools.

- **Merge PDFs** takes two or more files. Drag them into order, choose a file name and click **Run**.
- In **Resize images**, choose **Longest side** and enter `1600`. Smaller images keep their size by default.
- In **JSON formatter**, paste `{"b":2,"a":1}` and sort the keys to see the formatted result as you type.

Open **File › Open results folder** to find the dated output folders. The default location is
`Downloads/OpenToolbox` or `OpenToolbox` in your home folder if Downloads is missing. In **Preferences**
you can change the location or save results alongside the originals.

## ✨ Why OpenToolbox?

| | |
|---|---|
| 🔒 **Local processing** | The app runs on your computer without telemetry. If you connect an external assistant, it receives the results of its tool calls. |
| 📦 **Full archive** | FFmpeg, 7-Zip, OCR, LibreOffice and AI models are included. Tools requiring Internet access display 🌐. |
| 🧰 **251 tools, one app** | PDF, images, video, audio, documents, text, files, system and everyday calculations. |
| ⚡ **Simple and fast** | Drop your files in and the app suggests the right tools. Batch processing, progress and cancel. |
| 🇫🇷 **Made in France** | Numbers in words, VAT, IBAN/SIRET, public holidays, gross ↔ net salary, invoices… |
| 🌓 **Light or dark** | Follows your system theme, or pick one yourself. |

## 📸 Screenshots

<p align="center">
  <img src="docs/screenshots/home-light.png" width="49%" alt="Home (light theme)">
  <img src="docs/screenshots/home-dark.png" width="49%" alt="Home (dark theme)">
</p>

| Merge PDFs | Convert videos |
|---|---|
| ![Merge PDFs](docs/screenshots/pdf-merge.png) | ![Convert videos](docs/screenshots/video.png) |
| **Photo filters** | **Loan calculator** |
| ![Photo filters](docs/screenshots/images.png) | ![Loan calculator](docs/screenshots/loan.png) |

## 🧰 The tools

<details>
<summary><b>📄 PDF</b> — 40 tools</summary>

merge, split, extract/reorder, delete pages, reverse, rotate, compress, protect (AES-256), remove password, PDF ↔ images, extract text, metadata (remove / edit title and author), information, page numbers, watermark, OCR, several pages per sheet, foldable booklet, standardise page size (A4…), sign with an image, extract images, crop margins, blank pages (remove / insert), black and white, flatten, repair, compare two versions, **redact** (IBANs, e-mails, names…), **fill in a form** (and in bulk from a CSV), **bookmarks** (create, edit, split by chapter), **tables to Excel**, insert a PDF into another, headers and footers, **annotate** (highlight, PAID / COPY stamp, note), **verify an electronic signature**, **PDF/A** (archiving), **document scanner** (phone photos → straightened, searchable PDF)

</details>
<details>
<summary><b>🖼️ Images</b> — 31 tools</summary>

convert (PNG, JPEG, WebP, AVIF, GIF, BMP, TIFF, ICO; HEIC as input), resize, compress, rotate, strip EXIF/GPS, adjust, information, watermark, collage, crop, app icons, OCR, animated GIF/WebP, split into a grid, beautify a screenshot, SVG → PNG, filters (sepia, vintage, sketch, duotone…), solid background → transparent, text / meme / caption, compare two images, ASCII art, Base64, web gallery, **ID photo** (35 × 45, passport, visa; 10 × 15 print sheet), **blur / hide areas**, 🤖 **remove the background** (AI), 🤖 **upscale ×2 / ×4** (AI), 🤖 **magic eraser** (erase an object or a person, AI), 🤖 **colorise a black-and-white photo** (AI), red eyes and tilted horizon, **favicon kit** for a website

</details>
<details>
<summary><b>🎬 Video and audio</b> — 45 tools</summary>

convert, compress, trim, extract audio, mute, replace the soundtrack, video → GIF, resize, rotate/crop, speed, merge, extract frames, burned-in subtitles, contact sheet, download (yt-dlp), watermark / logo, reverse, loop, stabilise, reduce noise, frame rate, fades, background music, photo slideshow → video, convert audio, clean up audio, merge audio, normalise / boost volume, audio fade, pitch, reverse, ringtone (MP3/OGG/iPhone M4R), waveform / spectrogram, tags and cover art, split on silences, information, **screen recorder**, **voice recorder**, **timelapse**, 🤖 **transcribe speech to text or subtitles** (Whisper, AI), 🤖 **automatic subtitles** (translated, burned in), 🤖 **separate vocals and music** (karaoke, AI), chapters from scene changes, **prepare a podcast** (−16 LUFS, tags, cover art), **compress to a target size** (8, 16, 25 MB…)

</details>
<details>
<summary><b>📝 Documents</b> — 17 tools</summary>

Office → PDF, office conversions, PDF → Word, Markdown → PDF/HTML, **invoices and quotes**, text/HTML → PDF, CSV → Excel (.xlsx), extract text (Word, PowerPoint, EPUB, HTML), shift / convert subtitles, mail merge (CSV + template → PDF), **EPUB e-book** (Markdown, text, HTML), 🤖 **translate files** (text, Markdown, subtitles; offline AI), **Factur-X e-invoice** (EN 16931, French 2026 reform), compare two documents (Word, PDF), spreadsheet to printable PDF, saved web page → PDF or EPUB, 🤖 **summarise a document** (offline AI)

</details>
<details>
<summary><b>🔤 Text and dev</b> — 48 tools</summary>

JSON, Base64, URL, tracking links, case, cleanup, lines, word counter, Unicode, hash, JWT, timestamps, passwords, UUID, Lorem ipsum, regex, diff, colours, QR code, CSV ↔ JSON/Markdown/XML, HTML entities, escaping (JSON, SQL, shell…), slug, Morse, Caesar/ROT13/Vigenère/Rail Fence, Roman numerals, number bases, numbers in words (cheques), YAML/TOML ↔ JSON, SQL formatter, extraction (e-mails, links, phone numbers, IBANs…), find/replace, spelling alphabets (Alpha, Bravo…), styled text for social media, chmod, CIDR subnets, HTTP codes, IBAN/SIRET/card/French social security/VAT number checks, encrypt a message, cron, fake test data, random draw, **barcodes**, Punycode (international domains), **.htpasswd and Basic Auth**, **vCard business card**, 🤖 **offline translator** (7 languages, AI)

</details>
<details>
<summary><b>🗂️ Files</b> — 19 tools</summary>

batch rename, duplicates, ZIP, archive extraction, tidy a folder, disk usage, encryption (AES-256-GCM), split/join, compare two folders, empty folders, export a folder tree, identify a file's real type, sort photos by date (EXIF), fix encoding (broken accents), find/replace in files, merge text/CSV files, **secure delete**, **action chain** (chain several tools, saved chains), **test a USB stick or SD card** (fake capacity)

</details>
<details>
<summary><b>🖥️ System</b> — 18 tools</summary>

stay awake, dead pixels / keyboard cleaning, disk speed, Internet speed, system information, clipboard, text-to-speech, network tools, process manager and open ports, speaker test / tone generator, microphone test, webcam test, keyboard test, **startup programs**, **clean temporary files**, **installed software** (export, uninstall), **disk health** (SMART), **saved Wi-Fi passwords** (and a QR code to share them)

</details>
<details>
<summary><b>🧰 Utilities</b> — 33 tools</summary>

unit converter, date calculator, calculator, everyday calculations (VAT, percentages, bill splitting, trip, gross ↔ net salary), loan and savings calculator, world clock, timer / stopwatch / Pomodoro, notepad, ratio and resolution, **income tax** (French 2026 brackets), **mileage allowance**, **paid leave**, **severance pay / mutual termination**, **rent review (IRL)**, **BMI and calories**, **recipe: scale the quantities**, French simulators for **unemployment benefits (ARE)**, **pension**, **prime d'activité**, **employer cost of an employee**, **micro-enterprise or SASU**, **property capital gains**, **notary fees**, **expense sharing** between friends, **cost of a trip**, arithmetic (GCD, prime factors, quadratic equations), **statistics of a series**, **resistor color code**, quick physics (Ohm's law, storm distance, free fall, half-life), **sunrise, sunset and Moon phase**, **timesheet hours**, **electric car: charging and cost**, **calendar event (.ics)**

</details>

## Installation

The full archives include Python and the main components. Choose the archive for your system,
[verify the download](#verify-the-download-recommended) and extract the entire archive before starting the app.

### Windows
1. Download **[OpenToolbox-windows.zip](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-windows.zip)**.
2. Right-click › **Extract All**, then run `OpenToolbox.exe` in the extracted folder.

> Windows may display a SmartScreen warning. Check the archive's origin and checksum before allowing it to run.
> Discard the archive if the checksum differs.

### macOS (Apple Silicon, macOS 15 or later)
1. Download **[OpenToolbox-macos-arm64.zip](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-macos-arm64.zip)**
   and open it: **OpenToolbox.app** appears. Drag it into the **Applications** folder.
2. First launch: since the app is not signed by Apple (signing costs money), macOS says
   "Apple could not verify…". Click **Done**, then open **System Settings › Privacy & Security**, scroll down to
   "OpenToolbox was blocked" and click **Open Anyway** (only once).

Microsoft Office for Mac is not used: conversions go through LibreOffice, which is included.

### Linux
1. Download **[OpenToolbox-linux-x86_64.tar.gz](https://github.com/RAMEENZ/OpenToolbox/releases/latest/download/OpenToolbox-linux-x86_64.tar.gz)** and extract it.
2. Run `OpenToolbox/OpenToolbox`, or run `OpenToolbox/install.sh` to add it to the applications menu
   (no `sudo`; `install.sh --remove` to remove it).

Built on Ubuntu 22.04: works on most recent 64-bit (x86_64) distributions.

### Verify the download (recommended)
OpenToolbox opens your PDFs and personal files: before the first launch, check that the archive is the one
published by the project. SHA-256 checksums are shown on the [release page](https://github.com/RAMEENZ/OpenToolbox/releases/latest)
and in `SHA256SUMS.txt`.

1. **Checksum** (detects a file damaged or altered during download): compare the result with the published
   checksum.
   - Windows (PowerShell): `Get-FileHash .\OpenToolbox-windows.zip`
   - macOS: `shasum -a 256 OpenToolbox-macos-arm64.zip`
   - Linux: download `SHA256SUMS.txt` next to the archive, then `sha256sum -c SHA256SUMS.txt --ignore-missing`
2. **Provenance** (proves the archive was built by GitHub Actions from this repository, even if the release page
   had been altered): `gh attestation verify OpenToolbox-linux-x86_64.tar.gz -R RAMEENZ/OpenToolbox`
3. **Project signature** (the check the app performs before every update; OpenSSL 3): save the public key
   below as `opentoolbox.pem`, download the archive's `.sig2` file, then (macOS: `shasum -a 256` instead of
   `sha256sum`):
   ```sh
   F=OpenToolbox-linux-x86_64.tar.gz; V=1.12.1   # archive name and version number
   printf '%s\n%s\n%s\n' "$F" "$V" "$(sha256sum "$F" | cut -d' ' -f1)" > message
   base64 -d "$F.sig2" > signature
   openssl pkeyutl -verify -pubin -inkey opentoolbox.pem -rawin -in message -sigfile signature
   ```
   "Signature Verified Successfully": the archive comes from the project. Public key (Ed25519):
   ```
   -----BEGIN PUBLIC KEY-----
   MCowBQYDK2VwAyEAxKevDfW9Egi3r9Ot9f0zIFimlz5JJeoGnynYJ5pRs8Y=
   -----END PUBLIC KEY-----
   ```

### Updates
No need to come back to GitHub: **Help › Updates…** downloads the new version, checks its **signature** and its
SHA-256 hash, then installs it in a few seconds on restart (or on exit, if you prefer to wait). Settings,
favourites, components and AI models are kept; if anything goes wrong, the previous version is put back.

- **Light updates** (Windows, Linux): when FFmpeg, LibreOffice, OCR and the models have not changed, only the app
  is downloaded (under 0.5 GB instead of 1.8 GB); components already installed are reused, with no copy and no
  extra space. On Mac, since the app is signed as a whole, the full archive is downloaded.
- **Signature**: every published file is signed (Ed25519) with a key only the project holds. Even if the GitHub
  account or a release were compromised, a version not signed with that key would be rejected. Hashes
  (`SHA256SUMS.txt`) and a GitHub provenance attestation come with every version.
- From version 1.8.6 or earlier, the built-in update does not work: download the new version manually once; the
  following ones will be done from the app.

On first launch, OpenToolbox asks whether it may check by itself, once a day, for a new version: only the list of
versions published on GitHub is read; nothing is sent or installed without your consent. When driven by an AI
(MCP), it never checks anything.

## 🧩 Everything is included

One download: nothing else to install, and **247 of the 251 tools work without the Internet** from the first
launch. The 4 tools that need the Internet are marked 🌐 in the app: video download, speed test, network tools
(ping, DNS, ports, websites) and voice / music separation (its model is downloaded on first use, see below).

**Checked before every release, with the network cut off.** `tests/offline_test.py` runs the built app on Linux in
an empty network namespace (`unshare -rn`: neither the app nor FFmpeg, LibreOffice or Tesseract has any network),
and also blocks every connection opened from Python, recording which tool tried. With the bundled components and
models, every tool is run on sample files, every interactive page is built and filled in, and the main window
opens every tool. A single connection attempt, or a single failing tool, blocks the release. To check it
yourself: `python tests/offline_test.py --app <OpenToolbox folder>`, or simply turn off your Wi-Fi.

What this test does not cover: pages that use hardware (webcam, microphone, speakers, screen) are built but not
operated, and buttons on interactive pages are not clicked. The optional "larger model" or "other language"
settings download their model the first time you pick them.

| Component | Used for | In the downloaded version |
|---|---|---|
| FFmpeg | video and audio | ✅ included |
| 7-Zip | 7Z, RAR, protected ZIP archives | ✅ included |
| Tesseract (OCR) | reading text in scans and images | ✅ included, 28 languages |
| LibreOffice | Word, Excel, PowerPoint, OpenDocument ↔ PDF | ✅ included |
| Microsoft Office | the same conversions, with the most faithful rendering | 🔎 **detected automatically** on Windows: if installed, Word, Excel and PowerPoint are used first (macros disabled, files opened read-only) |
| AI models | transcription (Whisper), background removal, upscaling, magic eraser, colorisation, summary (Qwen2.5), French ↔ English translation | ✅ included (one model per tool) |
| Larger models | accurate transcription, 1.5B summary, Spanish, German, Italian, Portuguese, Dutch translation | ➕ optional: **Help › Components**, only when you ask |
| Vocal / music separation | Kim Vocal 2 model (Ultimate Vocal Remover) | ➕ downloaded on first use, from the Ultimate Vocal Remover repository: its author published no license, so OpenToolbox cannot redistribute it |

### 🔒 Security and privacy

- Conversions run on your computer. When you enable MCP, the assistant receives the requested results,
  which may include text extracted from your files.
- The only connections are the ones you ask for: network tools (speed test, video download, website check),
  update checks (with your consent) and optional models.
- **Components and models are verified** against their SHA-256 hashes. A modified or unexpected
  file is rejected and deleted. If a component's original address disappears, a backup copy hosted by the project
  is used, verified against the same hash.
- **Updates** must carry the project's signature (see "Updates"): otherwise they are rejected.
- Office documents are converted **without running their macros** and without loading remote images or links;
  videos are read without following the links they contain (booby-trapped playlists); archives are extracted
  without being able to write outside the chosen folder.
- When driven by an AI (MCP), OpenToolbox **never** goes online: web addresses and network shares are refused.
  By default, the AI can only reach your Documents, Desktop, Downloads, Pictures, Videos and Music folders
  (and the results folder); you can choose other folders, or lift the limit.
  If you restrict access, include the results folder in your list or specify an allowed `output_dir`.
  The same restrictions apply to dated output folders.

## 🎯 Ease of use

- **Quick search (Ctrl+K)** from anywhere: tools and commands, ranked results, typos and synonyms tolerated
  ("conpress", "remove the background"). Arrow keys to choose, Enter to open.
- **Card-based home screen** with a **"Getting started"** selection of 10 tools on first launch, then your
  **favourites** (★ or Ctrl+D) and **recent tools**.
- **Drop files anywhere** in the window: the app suggests the compatible tools. Also works with "Open with…".
- **Settings remembered** for each tool (except passwords), **clickable results**, a notification when long jobs
  finish.
- Results in a **dated folder** or **next to the original files** (Preferences, Ctrl+,).
- **System tray icon**: favourites, "Stay awake" in one click, running in the background.

## 🤖 Using OpenToolbox from an AI (MCP)

OpenToolbox runs entirely locally. **Only if you want to**, it can also serve as a tool for an AI assistant —
Claude, ChatGPT, Mistral or a local model — through the [MCP](https://modelcontextprotocol.io) protocol: the
assistant runs OpenToolbox **on your computer** to merge PDFs, convert videos, transcribe a recording, resize
images…

Open **Help › Connect to an AI (MCP)…**, pick your assistant and copy the suggested configuration:

| Assistant | Configuration |
|---|---|
| Claude Code | `claude mcp add --scope user opentoolbox -- /path/to/OpenToolbox --mcp` |
| Claude Desktop | `mcpServers` block in `claude_desktop_config.json` (Settings › Developer) |
| ChatGPT desktop / Codex | `codex mcp add opentoolbox -- /path/to/OpenToolbox --mcp` (or `~/.codex/config.toml`) |
| Mistral Vibe | `vibe mcp add opentoolbox --transport stdio --command /path/to/OpenToolbox --arg=--mcp` |
| Others (Cursor, LM Studio, Jan…) | `{ "mcpServers": { "opentoolbox": { "command": "/path/to/OpenToolbox", "args": ["--mcp"] } } }` |

Web versions (claude.ai, chatgpt.com, Le Chat in the browser) are not supported: they require a server reachable
from the Internet, which OpenToolbox deliberately refuses to open.

**Privacy**

- When driven by an AI, OpenToolbox **never connects to the Internet**: no downloads (components and AI models are
  installed from the app), and every network connection is blocked. It only talks to the assistant, over standard
  input and output; no port is opened.
- The assistant itself runs at its provider: what the tools reply (file names, extracted text, transcript…) is
  sent to it like the rest of the conversation. For nothing to leave your computer, use a local model
  (LM Studio, Jan, Ollama…).
- **You stay in control**: choose which categories are accessible; original files are never modified unless you
  explicitly allow it.

The MCP server works in French (the source language), whatever the interface language.

**Details**: 202 tools exposed (file processing, text, generators; not the interactive pages).
Compact mode (`--mcp --compact`) exposes only 3 tools (`find_tools`, `get_tool_schema`, `run_tool`), for clients
that load the whole list into their context.

**Know exactly what the assistant can call**: in **Help › Connect to an AI**, the **"See what the assistant
receives"** button shows the server's exact responses (instructions, list of tools and their parameters), computed
with your settings, and the limits OpenToolbox enforces that the assistant cannot change (folders, blocked network,
original files). From the command line: `OpenToolbox --mcp-preview` (JSON; `--compact` for compact mode; a file
name to save it, required on Windows where the app has no console). A test checks that this preview is identical to what the real server responds.

## 🛠️ For developers

### Run from source

The project requires Python 3.12 or newer. Use Python 3.12 to match CI. You will need Git,
`venv`, `pip` and a graphical session for the Qt interface.

```bash
git clone https://github.com/RAMEENZ/OpenToolbox.git
cd OpenToolbox
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip install --no-deps --no-build-isolation -e .
python -m pip check
python -m opentoolbox
```

On Windows, use `py -3.12 -m venv .venv`, skip activation and replace `python` on the following lines
with `.\.venv\Scripts\python.exe`. Use **Help › Components** to prepare external tools and models for offline use.

```sh
python -m opentoolbox --selftest selftest.txt
python packaging/tool_list.py --check
python tests/run_all.py mcp regress
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for other Python versions and tests.

### Build an executable

PyInstaller does not cross-compile: build each version **on its own system**.

- **Linux**: `./build_linux.sh` produces `dist/OpenToolbox/` (with FFmpeg, 7-Zip and OCR) and a `.tar.gz` archive.
  `./install_linux.sh` installs it in the applications menu.
- **Windows**: `powershell -ExecutionPolicy Bypass -File build_windows.ps1 -WithFFmpeg`.
- **GitHub Actions** runs tests on pull requests and pushes to `main`. Each `v*` tag builds and checks the three versions, signs them
  (`OTB_SIGNING_KEY` secret) and publishes them in a Release. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (in French).

### Add a tool

Each tool is a class registered with `@register` in `opentoolbox/tools/<category>/*.py` (full list:
[docs/OUTILS.md](docs/OUTILS.md), generated by `python packaging/tool_list.py`):

- `BatchTool`: list of files + declarative options (`Opt`) + `process()`. Queue, progress, cancel and output
  folder are handled automatically.
- `TransformTool`: text input, result updated live (`transform()`).
- `GeneratorTool`: options, then `generate()`.
- `Tool`: fully custom page (`create_widget()`).

`BatchTool`, `TransformTool` and `GeneratorTool` tools are **automatically exposed to the MCP server**
(`opentoolbox/mcp_server.py`): their `Opt`s become the JSON schema of the parameters. If an option modifies or
deletes the original files, declare it in `modifies_inputs`; `mcp_exclude = True` removes a tool from the server.

The code and its comments are written in French, which is the source language. Interface texts go through `tr()`;
the English translation lives in `opentoolbox/i18n/en.json`.

Contributions are welcome, in English or French: open an *issue* to suggest a tool or report a problem.

## 📜 License

OpenToolbox code: [MIT](LICENSE) © 2026 Arthur Spinazzola.

The downloadable versions include third-party software under their own licenses, including
[FFmpeg](https://ffmpeg.org) (GPL v3, build by [BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds)),
[LibreOffice](https://www.libreoffice.org) (MPL 2.0), [7-Zip](https://www.7-zip.org) (LGPL, unRAR restriction),
[Tesseract](https://github.com/tesseract-ocr/tesseract) (Apache 2.0), [Qt / PySide6](https://www.qt.io/qt-for-python)
(LGPL v3), [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), [PDFium](https://pdfium.googlesource.com/pdfium/)
and [pypdf](https://github.com/py-pdf/pypdf) (BSD), as well as AI models (Whisper, Qwen2.5, Real-ESRGAN, LaMa,
DDColor…).

The full list (exact version, license and source address of every component, Python library and model) and the
license texts ship with the app, in the **`THIRD_PARTY_LICENSES`** folder (on macOS:
`OpenToolbox.app/Contents/Resources/THIRD_PARTY_LICENSES`).
