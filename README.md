# Termux Read Aloud

A powerful, all-in-one **web-based Text-to-Speech (TTS) and accessibility tool for Termux**.

**Termux Read Aloud** can read webpages, pasted text, documents, images, videos, and audio files while providing a synchronized **word-by-word yellow highlighter** so you can follow exactly what is being spoken.

It is designed to turn an Android phone running Termux into a lightweight reading and accessibility workstation.

---

## ✨ Features

### 🌐 Webpage Reading

* Read articles and webpages directly from a URL.
* Uses **headless Chromium** to render JavaScript-heavy pages when necessary.
* Falls back to direct HTTP fetching when Chromium is unavailable.
* Automatically extracts readable page content while removing scripts and other non-content elements.

### 🔊 Dual TTS Engines

#### Microsoft Edge TTS

* High-quality Microsoft Neural voices.
* Natural-sounding speech.
* Supports configurable voice, speed, pitch, and volume.
* Requires an internet connection.

#### espeak / espeak-ng

* Fully offline TTS.
* Lightweight and reliable.
* Useful when internet access is unavailable.

### 🖼️ Image OCR

Automatically extracts text from images using **Tesseract OCR**.

Supported formats:

* `.jpg`
* `.jpeg`
* `.png`
* `.bmp`
* `.tiff`
* `.webp`

The extracted text is passed directly into the reader and TTS pipeline.

### 🎞️ Video Processing

Videos can be processed frame-by-frame using:

* **FFmpeg** for frame extraction.
* **Tesseract** for OCR.
* Smart text deduplication to reduce repeated text.
* Sampling approximately **one frame every two seconds**.

This makes it possible to extract and read subtitles, slides, captions, or other visible text from videos without manually pausing and reading every frame.

### 🎧 Audio Transcription

Audio files can be converted to text using **Google Speech Recognition**.

Supported formats include:

* `.mp3`
* `.wav`
* `.m4a`
* `.ogg`

Audio is temporarily converted to the required format with FFmpeg before transcription.

### 📄 Document Parsing

Supports direct text extraction from:

* `.pdf`
* `.txt`
* `.md`
* `.markdown`
* `.html`
* `.htm`

PDF files are parsed using `pypdf`.

### 📝 Markdown Support

Markdown files are rendered into readable HTML while preserving common formatting such as:

* Headings
* Bold text
* Code blocks
* Tables
* Other supported Markdown structures

Normal `.txt` files are treated as plain text without Markdown interpretation.

### 🟨 Synchronized Word Highlighter

The reader provides a live yellow word highlight synchronized with the generated audio.

Instead of estimating timing purely from word count, the application uses **`ffprobe` to measure the actual generated audio duration**, allowing the highlighter to stay synchronized with the spoken output.

Controls include:

* Previous word
* Next word
* Click any word to jump
* Pause / Resume
* Stop
* Reset

### 📱 Responsive Web Interface

The local web application provides:

* Dark-mode interface
* URL reading
* Text input
* File uploads
* Media previews
* Processing indicators
* TTS engine selection
* Voice selection
* Speed control
* Pitch control
* Volume control
* Playback controls
* Live word highlighting

---

## 📁 Supported File Types

| Category  | Supported formats                                   |
| --------- | --------------------------------------------------- |
| Documents | `.pdf`, `.txt`, `.md`, `.markdown`, `.html`, `.htm` |
| Images    | `.jpg`, `.jpeg`, `.png`, `.bmp`, `.tiff`, `.webp`   |
| Videos    | `.mp4`, `.mkv`, `.webm`, `.avi`, `.mov`             |
| Audio     | `.mp3`, `.wav`, `.m4a`, `.ogg`                      |

---

## 🚀 Installation

### Requirements

* Android device
* Termux
* Internet connection for Edge TTS and Google Speech Recognition
* Sufficient storage for Chromium, FFmpeg, Tesseract, and related dependencies

### Clone the Repository

```bash
git clone https://github.com/giriaryan694-a11y/Termux-Read-Aloud.git
cd Termux-Read-Aloud
```

### Run

```bash
python termux_read_aloud.py
```

The application automatically checks for missing dependencies when it starts.

Once the server is running, open:

```text
http://127.0.0.1:8000
```

or:

```text
http://localhost:8000
```

from a browser on the same device.

---

## ⚙️ Automatic Setup

On first launch, the application checks the environment and attempts to install missing dependencies.

### Python dependencies

The application can automatically install missing Python packages such as:

* `edge-tts`
* `beautifulsoup4`
* `pypdf`
* `pytesseract`
* `Pillow`
* `markdown`
* `SpeechRecognition`

### Termux dependencies

When running under Termux, it can detect and install required system tools including:

* `espeak-ng`
* `mpv`
* `ffmpeg`
* `tesseract`

Additional Termux repositories such as `x11-repo` and `tur-repo` may be enabled when required.

The goal is to use Termux-native packages for heavier dependencies where possible instead of forcing pip to compile large native libraries.

---

## 🧠 How It Works

```text
                           ┌──────────────────┐
                           │   Web Browser    │
                           │   Local Web UI   │
                           └────────┬─────────┘
                                    │
                                    ▼
                           ┌──────────────────┐
                           │ Python HTTP      │
                           │ Server           │
                           └────────┬─────────┘
                                    │
                ┌───────────────────┼───────────────────┐
                │                   │                   │
                ▼                   ▼                   ▼
          Webpage Input       File Processing      Text Input
                │                   │                   │
                ▼                   ▼                   ▼
            Chromium        PDF / OCR / FFmpeg    Plain Text
                │                   │                   │
                └───────────────────┼───────────────────┘
                                    ▼
                           ┌──────────────────┐
                           │ Text Processing  │
                           │ & Word Parsing   │
                           └────────┬─────────┘
                                    │
                                    ▼
                           ┌──────────────────┐
                           │    TTS Engine    │
                           │ Edge-TTS / eSpeak │
                           └────────┬─────────┘
                                    │
                                    ▼
                           ┌──────────────────┐
                           │ Temporary Audio  │
                           └────────┬─────────┘
                                    │
                       ┌────────────┴────────────┐
                       ▼                         ▼
                ┌─────────────┐          ┌──────────────┐
                │     mpv     │          │   ffprobe    │
                │   Playback  │          │ Audio Timing │
                └──────┬──────┘          └──────┬───────┘
                       │                         │
                       └────────────┬────────────┘
                                    ▼
                           ┌──────────────────┐
                           │ Word Highlighter │
                           │ Live Sync        │
                           └──────────────────┘
```

---

## 🔄 Processing Pipeline

### 1. Webpages

```text
URL
 ↓
Chromium / HTTP Fetch
 ↓
HTML Sanitization
 ↓
Text Extraction
 ↓
Word Parsing
 ↓
TTS
 ↓
Audio Playback
```

### 2. Images

```text
Image
 ↓
Tesseract OCR
 ↓
Extracted Text
 ↓
TTS
 ↓
Audio Playback
```

### 3. Videos

```text
Video
 ↓
FFmpeg
 ↓
Frame Extraction
 ↓
Tesseract OCR
 ↓
Text Deduplication
 ↓
Combined Text
 ↓
TTS
```

### 4. Audio

```text
Audio File
 ↓
FFmpeg
 ↓
Temporary WAV
 ↓
Speech Recognition
 ↓
Extracted Text
 ↓
TTS
```

### 5. Documents

```text
PDF / TXT / Markdown / HTML
 ↓
Document Parser
 ↓
Plain Text / HTML
 ↓
Word Parsing
 ↓
TTS
```

---

## 🎛️ TTS Controls

The web interface provides independent controls for:

| Setting |  Range |
| ------- | -----: |
| Speed   | 50–200 |
| Pitch   | 50–150 |
| Volume  | 50–200 |

Settings are saved locally and restored automatically on subsequent launches.

---

## 🧩 Web UI Modes

### URL Mode

Enter a webpage URL and press **Read URL**.

Best for:

* Articles
* Documentation
* Blogs
* Online notes
* JavaScript-rendered pages

### Paste Text

Paste arbitrary text and press **Read Text**.

Useful for:

* Lecture notes
* Messages
* Research
* Code explanations
* Study material

### File Mode

Upload a supported document, image, video, or audio file and let the processing pipeline extract readable text automatically.

---

## 🔒 Local Architecture

The application runs its HTTP server on:

```text
127.0.0.1:8000
```

By default, this means the interface is intended for local access on the device.

The server also uses several HTTP security headers, including:

* `X-Content-Type-Options`
* `X-Frame-Options`
* `Referrer-Policy`
* `Content-Security-Policy`
* `Cross-Origin-Opener-Policy`
* `Cross-Origin-Resource-Policy`

Uploaded files are stored temporarily while being processed and are removed after processing where applicable.

---

## ⚡ Performance Design

The application uses background threads for long-running operations such as:

* Webpage fetching
* File extraction
* OCR
* Video processing
* Speech recognition
* TTS playback

This keeps the web interface responsive while heavy processing continues in the background.

Audio is generated in batches instead of attempting to synthesize an entire document at once.

---

## 🛠️ Command-Line Options

The application accepts several optional parameters:

```bash
python termux_read_aloud.py --help
```

### Custom Port

```bash
python termux_read_aloud.py --port 8080
```

### Custom Host

```bash
python termux_read_aloud.py --host 127.0.0.1
```

### Custom Chromium Binary

```bash
python termux_read_aloud.py --chromium /path/to/chromium
```

### Custom espeak Binary

```bash
python termux_read_aloud.py --espeak /path/to/espeak
```

---

## 📂 Runtime Data

Application settings and temporary data are stored under:

```text
~/.termux_web_reader/
```

This includes locally stored settings and temporary upload data used during processing.

---

## ⚠️ Notes

### Edge TTS

Edge TTS requires network connectivity because speech synthesis is performed through Microsoft's online service.

### Google Speech Recognition

Audio transcription requires network connectivity.

### OCR

OCR accuracy depends heavily on image quality, font size, contrast, and text layout.

### Chromium

Some webpages may behave differently in headless Chromium than in a normal browser.

### Resource Usage

Video OCR and large documents can be CPU- and memory-intensive, especially on mobile devices.

---

## 🤝 Contributing

Contributions, bug reports, ideas, and improvements are welcome.

Recommended contribution flow:

```bash
git clone https://github.com/giriaryan694-a11y/Termux-Read-Aloud.git
cd Termux-Read-Aloud

git checkout -b feature/your-feature
```

Make your changes, test them on Termux, and submit a pull request.

---

## 📜 License

This project is open-source and intended for **personal and educational use**.

See the repository for the applicable license and project terms.

---

## 👤 Author

**Aryan Giri**

GitHub:
https://github.com/giriaryan694-a11y

Project:
https://github.com/giriaryan694-a11y/Termux-Read-Aloud

---

> **Termux Read Aloud** — turn your Android terminal into a powerful personal reading and accessibility workstation. 🔊📱
