#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
termux_read_aloud.py
Made By Aryan Giri | giriaryan694-a11y
"""

import argparse
import asyncio
import base64
import html as html_lib
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.parse
import importlib
import mimetypes
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    HAS_EDGE_TTS = False

try:
    from bs4 import BeautifulSoup, NavigableString
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

try:
    import speech_recognition as sr
    HAS_SR = True
except ImportError:
    HAS_SR = False

try:
    from readability import Document
    HAS_READABILITY = True
except ImportError:
    HAS_READABILITY = False

APP_NAME = "Termux Read Aloud"
BASE_DIR = os.path.expanduser("~/.termux_web_reader")
SETTINGS_FILE = os.path.join(BASE_DIR, "settings.json")
LOG_FILE = os.path.join(BASE_DIR, "termux_read_aloud.log")
LOGGING_ENABLED = False

DEFAULT_SETTINGS = {
    "engine": "edge-tts" if HAS_EDGE_TTS else "espeak",
    "voice": "en-US-ChristopherNeural",
    "speed": 100, "pitch": 100, "volume": 100,
    "ua_mode": "desktop",
    "reader_mode": "off"
}

ALLOWED_EXTENSIONS = {'.pdf', '.txt', '.md', '.markdown', '.html', '.htm', '.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp', '.mp4', '.mkv', '.webm', '.avi', '.mov', '.mp3', '.wav', '.m4a', '.ogg'}

def setup_logging():
    global LOGGING_ENABLED
    LOGGING_ENABLED = True
    os.makedirs(BASE_DIR, exist_ok=True)
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.INFO,
        format='%(asctime)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

def log(*args):
    msg = " ".join(str(a) for a in args)
    print("[read-aloud]", msg, flush=True)
    if LOGGING_ENABLED:
        logging.info(msg)

def is_termux():
    return 'com.termux' in os.environ.get('PREFIX', '') or os.path.exists('/data/data/com.termux')

def open_browser(url):
    try:
        if is_termux():
            if shutil.which("termux-open-url"):
                subprocess.Popen(["termux-open-url", url])
            elif shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", url])
            else:
                subprocess.Popen(["am", "start", "-a", "android.intent.action.VIEW", "-d", url])
        else:
            if shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", url])
            elif shutil.which("open"): 
                subprocess.Popen(["open", url])
            else:
                import webbrowser
                webbrowser.open(url)
    except Exception as e:
        log(f"Could not auto-open browser: {e}. Please open {url} manually.")

def run_auto_setup():
    log("Running automatic dependency setup...")
    
    pip_mapping = {
        "edge-tts": "edge_tts",
        "beautifulsoup4": "bs4",
        "pypdf": "pypdf",
        "packaging": "packaging",
        "markdown": "markdown",
        "SpeechRecognition": "speech_recognition",
        "lxml": "lxml",
        "readability-lxml": "readability"
    }
    
    missing_py = []
    for pip_name, import_name in pip_mapping.items():
        try:
            importlib.import_module(import_name)
        except ImportError:
            missing_py.append(pip_name)
            
    try:
        import pytesseract
        has_pytesseract = True
    except ImportError:
        has_pytesseract = False

    try:
        import PIL
        has_pil = True
    except ImportError:
        has_pil = False
        
    if is_termux():
        sys_pkgs = {
            "espeak": "espeak",
            "mpv": "mpv",
            "ffmpeg": "ffmpeg",
            "tesseract": "tesseract",
            "wget": "wget"
        }
        
        if not has_pil:
            sys_pkgs["python-pillow"] = "python-pillow"
            
        repos_added = False
        for cmd_name, pkg_name in sys_pkgs.items():
            should_install = False
            if cmd_name == "python-pillow":
                should_install = not has_pil
            else:
                should_install = shutil.which(cmd_name) is None
                
            if should_install:
                if not repos_added:
                    log("Adding Termux repos (x11-repo, tur-repo)...")
                    subprocess.run(["pkg", "install", "-y", "x11-repo", "tur-repo"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    repos_added = True
                log(f"Installing system package: {pkg_name}")
                try:
                    subprocess.check_call(["pkg", "install", "-y", pkg_name])
                    if pkg_name == "python-pillow":
                        has_pil = True
                except Exception:
                    log(f"Warning: Failed to install {pkg_name}.")

        # Piper TTS Auto-Install
        piper_found = shutil.which("piper-tts") or shutil.which("piper")
        if not piper_found:
            log("Installing Piper TTS for Termux...")
            deb_url = "https://github.com/gyroing/piper-tts-for-termux/releases/download/v1.2-android-termux/piper-tts-cli-1.2.deb"
            deb_path = os.path.join(BASE_DIR, "piper-tts.deb")
            os.makedirs(BASE_DIR, exist_ok=True)
            try:
                subprocess.run(["wget", "-q", "-O", deb_path, deb_url], check=True)
                subprocess.run(["dpkg", "-i", deb_path], check=True)
                if os.path.exists(deb_path): os.remove(deb_path)
            except Exception as e:
                log(f"Warning: Failed to install Piper TTS: {e}")

        piper_voices_dir = os.path.expanduser("~/piper-voices")
        os.makedirs(piper_voices_dir, exist_ok=True)
        onnx_path = os.path.join(piper_voices_dir, "en_US-lessac-medium.onnx")
        json_path = os.path.join(piper_voices_dir, "en_US-lessac-medium.onnx.json")
        
        if not os.path.exists(onnx_path):
            log("Downloading Piper default voice (en_US-lessac-medium)...")
            voice_url = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx?download=true"
            try: subprocess.run(["wget", "-q", "-O", onnx_path, voice_url], check=True)
            except Exception: pass
            
        if not os.path.exists(json_path):
            voice_json_url = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json?download=true"
            try: subprocess.run(["wget", "-q", "-O", json_path, voice_json_url], check=True)
            except Exception: pass

    if missing_py:
        log(f"Installing missing Python packages: {', '.join(missing_py)}")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
            
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--break-system-packages"] + missing_py)
        except Exception:
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install"] + missing_py)
            except Exception as e:
                log(f"Failed to install Python packages: {e}")

    if not has_pytesseract:
        log("Installing pytesseract (skipping dependencies to avoid Pillow build crash)...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--break-system-packages", "--no-deps", "pytesseract"])
        except Exception:
            try:
                subprocess.check_call([sys.executable, "-m", "pip", "install", "--no-deps", "pytesseract"])
            except Exception as e:
                log(f"Warning: Failed to install pytesseract: {e}")

    global HAS_EDGE_TTS, HAS_BS4, HAS_SR, HAS_READABILITY
    try:
        import edge_tts
        HAS_EDGE_TTS = True
    except ImportError:
        HAS_EDGE_TTS = False
        
    try:
        from bs4 import BeautifulSoup, NavigableString
        HAS_BS4 = True
    except ImportError:
        HAS_BS4 = False
        
    try:
        import speech_recognition as sr
        HAS_SR = True
    except ImportError:
        HAS_SR = False

    try:
        from readability import Document
        HAS_READABILITY = True
    except ImportError:
        HAS_READABILITY = False
        
    log("Setup complete.")

def get_audio_duration(filepath):
    try:
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", filepath]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return float(result.stdout.strip())
    except Exception:
        return 0.0

def clamp(value, lo, hi, default):
    try: value = int(float(value))
    except Exception: return default
    return max(lo, min(hi, value))

def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f: data = json.load(f)
        out = dict(DEFAULT_SETTINGS)
        out.update({k: data.get(k, v) for k, v in DEFAULT_SETTINGS.items()})
        
        eng = out.get("engine", "edge-tts")
        voice = out.get("voice", "")
        if eng == "espeak" and ("Neural" in voice or "lessac" in voice or not voice):
            out["voice"] = "en-us"
        elif eng == "piper" and ("Neural" in voice or voice == "en-us" or not voice):
            out["voice"] = "en_US-lessac-medium"
        elif eng == "edge-tts" and ("lessac" in voice or voice == "en-us" or not voice):
            out["voice"] = "en-US-ChristopherNeural"
            
        return out
    except Exception: return dict(DEFAULT_SETTINGS)

def save_settings(settings):
    try:
        os.makedirs(BASE_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f: json.dump(settings, f, indent=2)
    except Exception: pass

def which_any(names):
    for name in names:
        path = shutil.which(name)
        if path: return path
    return None

def find_espeak(override=None):
    if override and os.path.isfile(override) and os.access(override, os.X_OK): return override
    return which_any(["espeak-ng", "espeak"])

def find_piper():
    return which_any(["piper-tts", "piper"])

def find_chromium(override=None):
    if override and os.path.isfile(override) and os.access(override, os.X_OK): return override
    return which_any(["chromium", "chromium-browser", "chrome", "google-chrome", "headless_shell"])

def find_player():
    path = which_any(["mpv", "ffplay", "paplay", "aplay"])
    if path: return path
    for c in ["/data/data/com.termux/files/usr/bin/mpv", "/data/data/com.termux/files/usr/bin/ffplay"]:
        if os.path.isfile(c) and os.access(c, os.X_OK): return c
    return None

def map_settings(ui_speed, ui_pitch, ui_volume):
    espeak_speed = int(170 * (ui_speed / 100))
    edge_rate = f"{ui_speed - 100:+d}%"
    espeak_pitch = int(50 * (ui_pitch / 100))
    edge_pitch = f"{ui_pitch - 100:+d}Hz"
    espeak_vol = int(100 * (ui_volume / 100))
    edge_vol = f"{ui_volume - 100:+d}%"
    return {"espeak": {"speed": espeak_speed, "pitch": espeak_pitch, "volume": espeak_vol},
            "edge": {"rate": edge_rate, "pitch": edge_pitch, "volume": edge_vol}}

def get_player_cmd(player_bin, filepath):
    if not player_bin: return None
    name = os.path.basename(player_bin).lower()
    if "mpv" in name: return [player_bin, "--no-video", "--really-quiet", "--no-terminal", filepath]
    elif "ffplay" in name: return [player_bin, "-nodisp", "-autoexit", "-loglevel", "quiet", filepath]
    else: return [player_bin, filepath]

def clean_text_for_tts(text):
    if not text: return ""
    text = re.sub(r'https?://', '', text, flags=re.IGNORECASE)
    text = re.sub(r'!\[.*?\]\(.*?\)', '', text)
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def is_url(word):
    clean = re.sub(r'^[.,!?;:"\'()]+|[.,!?;:"\'()]+$', '', word)
    return bool(re.match(r'^(www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b([-a-zA-Z0-9()@:%_\+.~#?&//=]*)$', clean))

def sanitize_html(html_content):
    if not HAS_BS4: return html_lib.escape(html_content)
    soup = BeautifulSoup(html_content, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "object", "embed", "form", "input", "button", "link", "meta"]):
        tag.decompose()
    for tag in soup.find_all(True):
        attrs = dict(tag.attrs)
        for attr in attrs:
            if attr.lower().startswith("on") or attr.lower() in ["srcdoc", "formaction", "xlink:href"]:
                del tag.attrs[attr]
            elif attr.lower() in ["href", "src", "action", "poster", "data"]:
                val = attrs[attr]
                if isinstance(val, str) and val.strip().lower().startswith("javascript:"):
                    del tag.attrs[attr]
    return str(soup)

def extract_plain_text_from_html(html):
    if HAS_BS4:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
            tag.decompose()
        return soup.get_text(" ")
    else:
        return html_to_text_fallback(html)

def build_plain_text_display(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    paragraphs = text.split('\n\n')
    
    html_parts = []
    word_idx = 0
    words_list = []
    
    for para in paragraphs:
        if not para.strip():
            continue
        lines = para.split('\n')
        para_html = []
        for line in lines:
            words = line.split()
            for word in words:
                clean_word = clean_text_for_tts(word)
                if not clean_word: continue
                
                classes = ["tts-word"]
                data_url = ""
                if is_url(clean_word) or is_url(word):
                    classes.append("url-word")
                    link_url = clean_word
                    if not link_url.startswith('http'): link_url = 'https://' + link_url
                    data_url = f' data-url="{html_lib.escape(link_url)}"'
                    
                span = f'<span class="{" ".join(classes)}" id="w-{word_idx}"{data_url}>{html_lib.escape(clean_word)}</span>'
                para_html.append(span)
                words_list.append(clean_word)
                word_idx += 1
        
        if para_html:
            html_parts.append(f"<p>{' '.join(para_html)}</p>")
        
    return "".join(html_parts), words_list

def build_rich_display_html(html_content):
    if not HAS_BS4:
        return build_plain_text_display(html_lib.unescape(html_content))

    soup = BeautifulSoup(html_content, "html.parser")
        
    word_idx = 0
    words_list = []
    
    for element in soup.find_all(string=True):
        text = str(element)
        parts = re.split(r'(\s+)', text)
        new_nodes = []
        for part in parts:
            if not part: continue
            if part.isspace():
                new_nodes.append(NavigableString(part))
            else:
                clean_word = clean_text_for_tts(part)
                if not clean_word:
                    new_nodes.append(NavigableString(part))
                    continue
                    
                classes = ["tts-word"]
                data_url = ""
                if is_url(clean_word) or is_url(part):
                    classes.append("url-word")
                    link_url = clean_word
                    if not link_url.startswith('http'): link_url = 'https://' + link_url
                    data_url = link_url
                    
                span = soup.new_tag("span", **{"class": " ".join(classes), "id": f"w-{word_idx}", "data-url": data_url})
                span.string = clean_word
                new_nodes.append(span)
                words_list.append(clean_word)
                word_idx += 1
        if new_nodes:
            element.replace_with(*new_nodes)
            
    for pre in soup.find_all(["pre", "code"]):
        pre["class"] = pre.get("class", []) + ["md-code-block"]
        
    for img in soup.find_all("img"):
        img["class"] = img.get("class", []) + ["md-image"]
        
    if not words_list:
        text = soup.get_text(" ")
        return build_plain_text_display(text)
        
    return str(soup), words_list

def process_input(raw_content, content_type):
    if content_type == 'md':
        try:
            import markdown
            html = markdown.markdown(raw_content, extensions=['extra', 'fenced_code', 'tables'])
            html = sanitize_html(html)
            return build_rich_display_html(html)
        except ImportError:
            return build_plain_text_display(raw_content)
    else:
        if content_type == 'html':
            text = extract_plain_text_from_html(raw_content)
        else:
            text = raw_content
        return build_plain_text_display(text)

SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "iframe", "object", "video", "audio", "canvas", "img"}
BLOCK_TAGS = {"address", "article", "aside", "blockquote", "br", "dd", "details", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section", "summary", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul"}

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip_depth, self.in_title, self.title = [], 0, False, ""
    def handle_starttag(self, tag, attrs):
        if tag == "title": self.in_title = True
        if tag in SKIP_TAGS: self.skip_depth += 1
        elif tag in BLOCK_TAGS or tag == "br": self.parts.append("\n")
    def handle_startendtag(self, tag, attrs):
        if tag == "br": self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag == "title": self.in_title = False
        if tag in SKIP_TAGS and self.skip_depth > 0: self.skip_depth -= 1
        elif tag in BLOCK_TAGS: self.parts.append("\n")
    def handle_data(self, data):
        if self.in_title: self.title += data
        elif self.skip_depth == 0: self.parts.append(data)

def html_to_text_fallback(html):
    title, text = "", ""
    parser = TextExtractor(); parser.feed(html); parser.close()
    title = parser.title.strip(); text = "".join(parser.parts)
    text = re.sub(r"\s+", " ", text).replace("\r", "\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    text = "\n".join(lines)
    if title and not text.startswith(title): text = f"{title}\n\n{text}"
    return text.strip()

def fetch_with_chromium(url, chromium_bin, ua):
    base_args = ["--no-sandbox", "--disable-gpu", "--disable-extensions", "--disable-background-networking", "--headless=new", "--dump-dom", f"--user-agent={ua}"]
    proc = subprocess.run([chromium_bin] + base_args + [url], capture_output=True, timeout=75)
    return proc.stdout.decode("utf-8", "replace")

def fetch_url(url, chromium_bin, ua_mode="desktop"):
    if not re.match(r"^https?://", url, re.I): url = "https://" + url
    
    if ua_mode == "mobile":
        ua = "Mozilla/5.0 (Linux; Android 10; SM-G996B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36"
    else:
        ua = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

    if chromium_bin:
        try: return fetch_with_chromium(url, chromium_bin, ua), "chromium", url
        except Exception as exc: log("Chromium failed:", exc)
        
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=35) as resp:
        return resp.read().decode(resp.headers.get_content_charset() or "utf-8", "replace"), "urllib", url

def get_edge_voices():
    if not HAS_EDGE_TTS: return []
    async def fetch(): return await edge_tts.list_voices()
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        voices = loop.run_until_complete(fetch())
        loop.close()
        res = [{"value": v["ShortName"], "language": v.get("Locale", ""), "age_gender": v.get("Gender", ""), "name": v.get("ShortName", "")} for v in voices]
        res.sort(key=lambda x: x["language"].lower())
        return res
    except Exception: return []

def get_espeak_voices(espeak_bin):
    if not espeak_bin: return []
    try:
        proc = subprocess.run([espeak_bin, "--voices"], capture_output=True, text=True, timeout=15)
        res = []
        for line in proc.stdout.splitlines()[1:]:
            parts = line.split(None, 4)
            if len(parts) >= 4: res.append({"value": parts[1], "language": parts[1], "age_gender": parts[2], "name": parts[3]})
        return res
    except Exception: return []

def get_piper_voices():
    voices_dir = os.path.expanduser("~/piper-voices")
    voices = []
    if os.path.isdir(voices_dir):
        for f in os.listdir(voices_dir):
            if f.endswith(".onnx") and not f.endswith(".json"):
                name = f.replace(".onnx", "")
                voices.append({"value": name, "language": name.split("_")[0] if "_" in name else "unknown", "age_gender": "Neural", "name": name})
    if not voices:
        voices.append({"value": "en_US-lessac-medium", "language": "en", "age_gender": "Neural", "name": "en_US-lessac-medium"})
    return voices

def transcribe_audio_google(wav_path):
    if not HAS_SR:
        raise RuntimeError("SpeechRecognition is not installed.")
        
    r = sr.Recognizer()
    try:
        with sr.AudioFile(wav_path) as source:
            audio = r.record(source)
        text = r.recognize_google(audio)
        return text.strip()
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as e:
        raise RuntimeError(f"Google Speech API request failed: {e}. Check internet connection.")
    except Exception as e:
        raise RuntimeError(f"Transcription failed: {e}")

def extract_text_from_file(filepath, filename):
    ext = os.path.splitext(filename)[1].lower()
    raw_text = ""
    
    if ext in ['.txt', '.md', '.markdown']:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            raw_text = f.read()
    elif ext in ['.html', '.htm']:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            raw_text = f.read()
    elif ext == '.pdf':
        try:
            import pypdf
            reader = pypdf.PdfReader(filepath)
            raw_text = "".join([page.extract_text() + "\n" for page in reader.pages])
        except Exception as e:
            raise RuntimeError(f"PDF extraction failed. Error: {e}")
    elif ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp']:
        try:
            import pytesseract
            from PIL import Image
            raw_text = pytesseract.image_to_string(Image.open(filepath))
        except Exception as e:
            raise RuntimeError(f"Image OCR failed. Error: {e}")
            
    elif ext in ['.mp4', '.mkv', '.webm', '.avi', '.mov']:
        frames_dir = filepath + "_frames"
        os.makedirs(frames_dir, exist_ok=True)
        try:
            subprocess.run([
                "ffmpeg", "-y", "-i", filepath, "-vf", "fps=1/2", "-q:v", "2", 
                os.path.join(frames_dir, "frame_%04d.jpg")
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            shutil.rmtree(frames_dir, ignore_errors=True)
            raise RuntimeError(f"Video frame extraction failed. Make sure ffmpeg is installed. Error: {e}")
            
        extracted_texts = []
        seen_texts = set()
        try:
            import pytesseract
            from PIL import Image
            
            frame_files = sorted([f for f in os.listdir(frames_dir) if f.endswith('.jpg')])
            if not frame_files:
                raise RuntimeError("No frames could be extracted from the video.")
                
            for frame_file in frame_files:
                frame_path = os.path.join(frames_dir, frame_file)
                try:
                    with Image.open(frame_path) as img:
                        text = pytesseract.image_to_string(img)
                        lines = [line.strip() for line in text.split('\n') if line.strip()]
                        for line in lines:
                            if line not in seen_texts:
                                seen_texts.add(line)
                                extracted_texts.append(line)
                except Exception:
                    pass 
        except Exception as e:
            shutil.rmtree(frames_dir, ignore_errors=True)
            raise RuntimeError(f"Video OCR failed. Make sure tesseract and python-pillow are installed. Error: {e}")
        finally:
            shutil.rmtree(frames_dir, ignore_errors=True)
            
        raw_text = "\n".join(extracted_texts).strip()
        if not raw_text:
            raw_text = "No text found in video frames."

    elif ext in ['.mp3', '.wav', '.m4a', '.ogg']:
        wav_path = filepath + ".wav"
        try:
            subprocess.run(["ffmpeg", "-y", "-i", filepath, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", wav_path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            raise RuntimeError(f"FFmpeg audio extraction failed. Error: {e}")
        try:
            raw_text = transcribe_audio_google(wav_path)
            if not raw_text:
                raw_text = "No speech found in audio file."
        finally:
            if os.path.exists(wav_path): os.remove(wav_path)
    else:
        raise RuntimeError(f"Unsupported file type: {ext}")
        
    return raw_text

class SpeechManager:
    def __init__(self, espeak_override=None, chromium_override=None):
        self.lock = threading.RLock()
        self.state, self.error, self.words, self.total_words, self.current_word_index, self.proc, self.session_id = "idle", None, [], 0, -1, None, 0
        self.display_html = ""
        self.media_url = None
        self.media_type = None
        self.stop_event, self.skip_event = threading.Event(), threading.Event()
        self.settings = load_settings()
        self.espeak_bin = find_espeak(espeak_override)
        self.chromium_bin = find_chromium(chromium_override)
        self.player_bin = find_player()
        self.piper_bin = find_piper()
        
        piper_model_default = os.path.expanduser("~/piper-voices/en_US-lessac-medium.onnx")
        self.has_piper = self.piper_bin is not None and os.path.exists(piper_model_default)

    def update_settings(self, data):
        with self.lock:
            if data.get("engine") in ("espeak", "edge-tts", "piper"): self.settings["engine"] = data["engine"]
            if data.get("voice"): self.settings["voice"] = data["voice"]
            self.settings["speed"] = clamp(data.get("speed", self.settings["speed"]), 50, 200, 100)
            self.settings["pitch"] = clamp(data.get("pitch", self.settings["pitch"]), 50, 150, 100)
            self.settings["volume"] = clamp(data.get("volume", self.settings["volume"]), 50, 200, 100)
            if data.get("ua_mode") in ("desktop", "mobile"): self.settings["ua_mode"] = data["ua_mode"]
            if data.get("reader_mode") in ("on", "off"): self.settings["reader_mode"] = data["reader_mode"]
            save_settings(self.settings)
            return dict(self.settings)

    def status(self):
        with self.lock:
            return {"state": self.state, "error": self.error, "current_word_index": self.current_word_index, 
                    "total_words": self.total_words, "settings": dict(self.settings),
                    "has_edge_tts": HAS_EDGE_TTS, "has_espeak": self.espeak_bin is not None, "has_piper": self.has_piper, 
                    "session_id": self.session_id,
                    "can_pause": self.state == "speaking", "can_resume": self.state == "paused", 
                    "can_stop": self.state in ("speaking", "paused", "fetching", "extracting")}

    def get_text(self):
        with self.lock: 
            return {
                "display_html": self.display_html, 
                "words": self.words, 
                "total": self.total_words, 
                "session_id": self.session_id,
                "media_url": self.media_url,
                "media_type": self.media_type
            }

    def _terminate_proc(self):
        if not self.proc: return
        try: self.proc.send_signal(signal.SIGCONT)
        except Exception: pass
        try: 
            self.proc.terminate()
            time.sleep(0.05)
            if self.proc.poll() is None:
                self.proc.kill() # Force kill immediately if terminate fails
        except Exception: pass
        self.proc = None

    def stop(self):
        with self.lock:
            self.stop_event.set(); self.skip_event.clear(); self._terminate_proc()
            self.current_word_index = -1; self.state = "idle"
            return True

    def start(self):
        with self.lock:
            if self.total_words == 0: return False
            self.current_word_index = 0
            self.skip_event.set(); self._terminate_proc(); self.stop_event.clear()
            self.session_id += 1
            self.state = "speaking"
            threading.Thread(target=self._worker, args=(self.session_id,), daemon=True).start()
            return True

    def reset_tool(self):
        with self.lock:
            self.stop()
            self.words, self.total_words, self.current_word_index, self.state, self.error, self.display_html = [], 0, -1, "idle", None, ""
            self.media_url = None
            self.media_type = None
            
            upload_dir = os.path.join(BASE_DIR, "uploads")
            if os.path.exists(upload_dir):
                for f in os.listdir(upload_dir):
                    try: os.remove(os.path.join(upload_dir, f))
                    except: pass
        return True

    def prev_word(self):
        with self.lock:
            if self.total_words == 0: return False
            self.current_word_index = max(0, self.current_word_index - 1)
            self.skip_event.set(); self._terminate_proc(); self.stop_event.clear()
            if self.state in ("paused", "idle"):
                self.session_id += 1; self.state = "speaking"
                threading.Thread(target=self._worker, args=(self.session_id,), daemon=True).start()
            return True

    def next_word(self):
        with self.lock:
            if self.total_words == 0: return False
            self.current_word_index = min(self.total_words - 1, self.current_word_index + 1)
            self.skip_event.set(); self._terminate_proc(); self.stop_event.clear()
            if self.state in ("paused", "idle"):
                self.session_id += 1; self.state = "speaking"
                threading.Thread(target=self._worker, args=(self.session_id,), daemon=True).start()
            return True

    def jump_to_word(self, index):
        with self.lock:
            if self.total_words == 0: return False
            self.current_word_index = max(0, min(self.total_words - 1, int(index)))
            self.skip_event.set(); self._terminate_proc(); self.stop_event.clear()
            if self.state in ("paused", "idle"):
                self.session_id += 1; self.state = "speaking"
                threading.Thread(target=self._worker, args=(self.session_id,), daemon=True).start()
            return True

    def speak_text(self, display_html, words, source="pasted text"):
        if not words: raise RuntimeError("No readable text found")
        with self.lock:
            self.session_id += 1
            new_session = self.session_id
            self._terminate_proc()
            self.stop_event.set()
            time.sleep(0.05)
            self.stop_event.clear()
            
            self.display_html = display_html
            self.words = words
            self.total_words = len(words)
            self.current_word_index = 0
            self.source = source
            self.media_url = None
            self.media_type = None
            self.state = "speaking"
            threading.Thread(target=self._worker, args=(new_session,), daemon=True).start()

    def speak_url_async(self, url):
        with self.lock: 
            self.session_id += 1
            new_session = self.session_id
            self._terminate_proc()
            self.stop_event.set()
            time.sleep(0.05)
            self.stop_event.clear()
            self.state, self.source, self.error = "fetching", url, None
            self.media_url = None
            self.media_type = None
            
            self.display_html = ""
            self.words = []
            self.total_words = 0
            self.current_word_index = -1
            
            s = self.settings
            
        def task():
            try:
                html_raw, engine, final_url = fetch_url(url, self.chromium_bin, s.get("ua_mode", "desktop"))
                
                # Reading Mode Logic
                if s.get("reader_mode", "off") == "on" and HAS_READABILITY:
                    try:
                        doc = Document(html_raw)
                        summary_html = doc.summary()
                        # Fallback if readability chopped too much text (common issue with Readability algorithm)
                        if len(summary_html) < len(html_raw) * 0.15:
                            log("Reader mode extracted too little text, falling back to full page.")
                        else:
                            html_raw = summary_html
                    except Exception as e:
                        log(f"Reader mode failed: {e}")
                        
                display_html, words = process_input(html_raw, 'html')
                if not words: raise RuntimeError("No readable text found")
                with self.lock:
                    if self.session_id == new_session and not self.stop_event.is_set():
                        self.display_html = display_html
                        self.words = words
                        self.total_words = len(words)
                        self.current_word_index = 0
                        self.source = final_url
                        self.state = "speaking"
                        threading.Thread(target=self._worker, args=(new_session,), daemon=True).start()
                    else:
                        self.state = "idle"
            except Exception as exc:
                with self.lock: 
                    if self.session_id == new_session:
                        self.state, self.error = "error", str(exc)
        threading.Thread(target=task, daemon=True).start()

    def speak_file_async(self, filename, file_data, ext):
        with self.lock:
            self.session_id += 1
            new_session = self.session_id
            self._terminate_proc()
            self.stop_event.set()
            time.sleep(0.05)
            self.stop_event.clear()
            self.state, self.source, self.error = "extracting", filename, None
            self.media_url = None
            self.media_type = None
            
            self.display_html = ""
            self.words = []
            self.total_words = 0
            self.current_word_index = -1
            
        def task():
            try:
                upload_dir = os.path.join(BASE_DIR, "uploads")
                os.makedirs(upload_dir, exist_ok=True)
                
                for f in os.listdir(upload_dir):
                    try: os.remove(os.path.join(upload_dir, f))
                    except: pass
                    
                filepath = os.path.join(upload_dir, filename)
                with open(filepath, "wb") as f:
                    f.write(file_data)
                    
                media_type = None
                if ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp']:
                    media_type = "image"
                elif ext in ['.mp4', '.mkv', '.webm', '.avi', '.mov']:
                    media_type = "video"
                elif ext in ['.mp3', '.wav', '.m4a', '.ogg']:
                    media_type = "audio"
                    
                if media_type:
                    safe_name = urllib.parse.quote(filename)
                    with self.lock:
                        self.media_url = f"/media/{safe_name}"
                        self.media_type = media_type
                
                raw_text = extract_text_from_file(filepath, filename)
                content_type = 'md' if ext in ['.md', '.markdown'] else ('html' if ext in ['.html', '.htm'] else 'txt')
                display_html, words = process_input(raw_text, content_type)
                if not words: raise RuntimeError("No readable text found in file.")
                
                with self.lock:
                    if self.session_id == new_session and not self.stop_event.is_set():
                        self.display_html = display_html
                        self.words = words
                        self.total_words = len(words)
                        self.current_word_index = 0
                        self.state = "speaking"
                        threading.Thread(target=self._worker, args=(new_session,), daemon=True).start()
                    else:
                        self.state = "idle"
            except Exception as exc:
                with self.lock:
                    if self.session_id == new_session:
                        self.state, self.error = "error", str(exc)
                    else:
                        self.state = "idle"
                    
        threading.Thread(target=task, daemon=True).start()

    def _worker(self, session):
        BATCH_SIZE = 25
        while self.current_word_index < self.total_words:
            try:
                if session != self.session_id or self.stop_event.is_set(): break
                start_idx = self.current_word_index
                end_idx = min(self.total_words, start_idx + BATCH_SIZE)
                batch_words = self.words[start_idx:end_idx]
                if not batch_words: break
                
                batch_text = " ".join(batch_words).strip()
                # Sanitize control characters that crash TTS engines
                batch_text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', batch_text)
                
                if not batch_text: 
                    self.current_word_index = start_idx + len(batch_words)
                    continue
                
                s = self.settings
                engine = s.get("engine", "espeak")
                mapped = map_settings(s["speed"], s["pitch"], s["volume"])
                
                suffix = ".mp3" if (engine == "edge-tts" and HAS_EDGE_TTS) else ".wav"
                tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
                tmp.close()
                
                if engine == "edge-tts" and HAS_EDGE_TTS:
                    async def gen():
                        comm = edge_tts.Communicate(batch_text, s["voice"], rate=mapped["edge"]["rate"], volume=mapped["edge"]["volume"], pitch=mapped["edge"]["pitch"])
                        await asyncio.wait_for(comm.save(tmp.name), timeout=30.0)
                    try: 
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(gen())
                        loop.close()
                    except Exception as exc: 
                        log(f"Edge-TTS exception on batch {start_idx}: {exc}")
                        log(f"Batch text: {batch_text[:100]}...")
                        self.error = f"Edge-TTS failed: {str(exc)}"
                        with self.lock: self.state = "error"
                        return
                    
                elif engine == "piper" and self.piper_bin:
                    voice_name = s.get('voice', 'en_US-lessac-medium')
                    model_path = os.path.expanduser(f"~/piper-voices/{voice_name}.onnx")
                    voices_dir = os.path.expanduser("~/piper-voices")
                    
                    piper_success = False
                    attempts = []

                    try:
                        res = subprocess.run([self.piper_bin, "-m", voice_name, "-f", tmp.name, "--", batch_text], 
                                             capture_output=True, text=True, cwd=voices_dir)
                        if res.returncode == 0 and os.path.exists(tmp.name) and os.path.getsize(tmp.name) > 0:
                            piper_success = True
                        else:
                            attempts.append(f"Attempt 1 (-f wav): {res.stderr.strip()}")
                    except Exception as e:
                        attempts.append(f"Attempt 1 Exception: {e}")

                    if not piper_success:
                        try:
                            res = subprocess.run([self.piper_bin, "-m", model_path, "-f", tmp.name, "--", batch_text], 
                                                 capture_output=True, text=True)
                            if res.returncode == 0 and os.path.exists(tmp.name) and os.path.getsize(tmp.name) > 0:
                                piper_success = True
                            else:
                                attempts.append(f"Attempt 2 (abs path): {res.stderr.strip()}")
                        except Exception as e:
                            attempts.append(f"Attempt 2 Exception: {e}")

                    if not piper_success:
                        try:
                            with open(tmp.name, 'wb') as f_out:
                                res = subprocess.run([self.piper_bin, "-m", voice_name, "-p", "--", batch_text], 
                                                     stdout=f_out, stderr=subprocess.PIPE, cwd=voices_dir)
                            if res.returncode == 0 and os.path.exists(tmp.name) and os.path.getsize(tmp.name) > 0:
                                piper_success = True
                            else:
                                attempts.append(f"Attempt 3 (-p stdout): {res.stderr.decode('utf-8', errors='ignore').strip()}")
                        except Exception as e:
                            attempts.append(f"Attempt 3 Exception: {e}")

                    if not piper_success:
                        err_msg = "Piper TTS failed all attempts.\n" + "\n".join(attempts)
                        log(err_msg)
                        self.error = "Piper TTS failed. Check logs for details."
                        with self.lock: self.state = "error"
                        return
                            
                else:
                    if not self.espeak_bin: 
                        self.error = "espeak not found"
                        log("Espeak binary not found.")
                        with self.lock: self.state = "error"
                        return
                    e = mapped["espeak"]
                    try:
                        res = subprocess.run(
                            [self.espeak_bin, "-v", s["voice"], "-s", str(e["speed"]), "-p", str(e["pitch"]), "-a", str(e["volume"]), "-w", tmp.name, "--", batch_text],
                            capture_output=True, text=True
                        )
                        if res.returncode != 0:
                            log(f"Espeak failed: {res.stderr}")
                            self.error = f"espeak failed: {res.stderr}"
                            with self.lock: self.state = "error"
                            return
                    except Exception as exc: 
                        log(f"Espeak exception: {exc}")
                        self.error = str(exc)
                        with self.lock: self.state = "error"
                        return

                actual_duration = get_audio_duration(tmp.name)
                
                cmd = get_player_cmd(self.player_bin, tmp.name)
                if not cmd: 
                    self.error = "No audio player"
                    with self.lock: self.state = "error"
                    return
                try: self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception as exc: 
                    self.error = str(exc)
                    with self.lock: self.state = "error"
                    return

                if self.state == "paused" and self.proc:
                    try: self.proc.send_signal(signal.SIGSTOP)
                    except Exception: pass

                weights = []
                for w in batch_words:
                    w_len = len(w)
                    base = 1.5 + (0.15 * w_len) 
                    if w.endswith((',', '.', '!', '?', ';', ':')):
                        base += 0.5
                    weights.append(base)
                total_weight = sum(weights)
                
                if actual_duration and actual_duration > 0.1:
                    total_time = actual_duration + 0.1 
                else:
                    wpm = s["speed"] if engine == "espeak" else 150 * (s["speed"] / 100)
                    total_time = (len(batch_words) / wpm) * 60.0 if wpm > 0 else 10.0
                    
                time_per_weight = total_time / total_weight if total_weight > 0 else 0.1

                skipped = False
                for i, w in enumerate(batch_words):
                    self.current_word_index = start_idx + i
                    start_word_time = time.time()
                    paused_accumulator = 0.0
                    pause_start_time = None
                    word_duration = weights[i] * time_per_weight

                    while True:
                        if session != self.session_id or self.stop_event.is_set(): 
                            self._terminate_proc()
                            return
                        if self.skip_event.is_set(): 
                            self.skip_event.clear()
                            self._terminate_proc()
                            skipped = True
                            break
                        
                        if self.state == "paused":
                            if pause_start_time is None: pause_start_time = time.time()
                            time.sleep(0.02)
                            continue
                        else:
                            if pause_start_time is not None:
                                paused_accumulator += time.time() - pause_start_time
                                pause_start_time = None

                        elapsed = (time.time() - start_word_time) - paused_accumulator
                        if elapsed >= word_duration: break
                            
                        time.sleep(0.02)
                        
                    if skipped:
                        break
                
                if not skipped:
                    self.current_word_index = start_idx + len(batch_words)
                        
                if not skipped and self.proc:
                    while self.proc.poll() is None:
                        if session != self.session_id or self.stop_event.is_set() or self.skip_event.is_set():
                            self._terminate_proc()
                            break
                        if self.state == "paused":
                            time.sleep(0.05)
                            continue
                        time.sleep(0.02)
                        
                self._terminate_proc()
                try:
                    if os.path.exists(tmp.name): os.remove(tmp.name)
                except Exception: pass
                
            except Exception as e:
                # CRITICAL CATCH-ALL: Prevents silent thread death on Python 3.14
                log(f"Worker thread crashed on batch {self.current_word_index}: {e}")
                with self.lock:
                    self.error = f"Playback crashed: {str(e)}"
                    self.state = "error"
                return
                
        with self.lock:
            if session == self.session_id and not self.stop_event.is_set(): 
                self.state = "idle"
                self.current_word_index = -1

    def pause(self):
        with self.lock:
            if self.state == "speaking":
                if self.proc:
                    try: self.proc.send_signal(signal.SIGSTOP)
                    except Exception: pass
                self.state = "paused"
                return True
        return False

    def resume(self):
        with self.lock:
            if self.state == "paused":
                if self.proc:
                    try: self.proc.send_signal(signal.SIGCONT)
                    except Exception: pass
                self.state = "speaking"
                return True
        return False

HTML_PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Termux Read Aloud</title>
<style>
* { box-sizing: border-box; }
:root{--bg:#0b1020;--card:rgba(17,24,39,0.92);--text:#e5e7eb;--accent:#3b82f6;--accent-2:#8b5cf6;--danger:#ef4444;--success:#10b981}
body{margin:0;min-height:100vh;color:var(--text);font-family:Inter,system-ui;background:linear-gradient(180deg,#070b14,#0b1020 40%,#070b14)}
.container{max-width:820px;margin:0 auto;padding:18px}
h1{margin:0;font-size:28px;background:linear-gradient(90deg,#dbeafe,#c4b5fd);-webkit-background-clip:text;color:transparent;display:inline-block}
.credit{color:#94a3b8;font-size:13px;font-weight:600;margin-top:4px}
header{text-align:center;margin-bottom:20px}
.card{background:var(--card);border:1px solid rgba(148,163,184,0.14);border-radius:18px;padding:20px;margin:16px 0;box-shadow:0 10px 30px rgba(0,0,0,0.25)}
.tabs{display:flex;gap:8px;margin:14px 0}
.tab-btn{flex:1;border:0;border-radius:14px;padding:12px;background:rgba(31,41,55,0.72);color:#cbd5e1;font-weight:700;cursor:pointer;transition:all 0.2s}
.tab-btn.active{background:linear-gradient(135deg,var(--accent),var(--accent-2));color:white;box-shadow:0 4px 12px rgba(59,130,246,0.3)}
label{display:block;margin:10px 0 8px;color:#dbeafe;font-size:13px;font-weight:700}
input,textarea,select{width:100%;background:rgba(15,23,42,0.90);color:var(--text);border:1px solid rgba(71,85,105,0.85);border-radius:12px;padding:12px;font-size:16px;outline:none}
textarea{min-height:180px;resize:vertical;line-height:1.5}
.btn{border:0;border-radius:12px;padding:14px 8px;font-weight:700;font-size:15px;color:white;cursor:pointer;background:#334155;transition:transform 0.1s, opacity 0.2s;width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.btn:active{transform:scale(0.98)}
.btn:disabled{opacity:0.45;cursor:not-allowed}
.primary{margin-top:12px;background:linear-gradient(135deg,var(--accent),var(--accent-2))}
.danger{background:linear-gradient(135deg,#dc2626,#7f1d1d)}
.success{background:linear-gradient(135deg,#10b981,#059669)}
.controls{display:grid;grid-template-columns:repeat(auto-fit, minmax(90px, 1fr));gap:8px;margin-top:12px}
.status-pill{display:inline-block;padding:7px 11px;border-radius:999px;font-size:12px;font-weight:900;background:rgba(148,163,184,0.14);color:#cbd5e1}
.status-speaking{background:rgba(34,197,94,0.15);color:#4ade80}
.status-paused{background:rgba(245,158,11,0.15);color:#fbbf24}
.status-fetching{background:rgba(59,130,246,0.15);color:#60a5fa}
.status-extracting{background:rgba(139,92,246,0.15);color:#c4b5fd}
.status-error{background:rgba(239,68,68,0.15);color:#f87171}
.processing-bar {
    margin-bottom: 12px;
    background: linear-gradient(90deg, rgba(59,130,246,0.1), rgba(139,92,246,0.1));
    border: 1px solid rgba(96, 165, 250, 0.3);
    border-radius: 14px;
    padding: 16px;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 12px;
    animation: pulse-bg 2s infinite;
}
.hidden { display: none !important; }
.processing-bar-inner {
    display: flex;
    align-items: center;
    gap: 12px;
    font-weight: 700;
    color: #93c5fd;
    font-size: 15px;
    letter-spacing: 0.5px;
}
.spinner {
    width: 22px;
    height: 22px;
    border: 3px solid rgba(147, 197, 253, 0.3);
    border-top-color: #93c5fd;
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
}
@keyframes spin {
    to { transform: rotate(360deg); }
}
@keyframes pulse-bg {
    0%, 100% { background: linear-gradient(90deg, rgba(59,130,246,0.05), rgba(139,92,246,0.05)); border-color: rgba(96, 165, 250, 0.2); }
    50% { background: linear-gradient(90deg, rgba(59,130,246,0.15), rgba(139,92,246,0.15)); border-color: rgba(96, 165, 250, 0.5); }
}
.media-preview {
    margin-bottom: 12px;
    background: rgba(15,23,42,0.90);
    border: 1px solid rgba(51,65,85,0.72);
    border-radius: 14px;
    padding: 16px;
    text-align: center;
}
.media-preview img, .media-preview video, .media-preview audio {
    max-width: 100%;
    max-height: 400px;
    border-radius: 8px;
    outline: none;
}
.now{min-height:150px;max-height:500px;overflow-y:auto;border-radius:14px;padding:16px;background:rgba(15,23,42,0.90);border:1px solid rgba(51,65,85,0.72);color:#dbeafe;line-height:1.8;font-size:18px;white-space:pre-wrap;overflow-wrap:anywhere;text-align:justify}
.now p{margin:0 0 16px 0}
.tts-word{display:inline;cursor:pointer;transition:all 0.2s ease;border-radius:4px;padding:0 2px}
.tts-word:hover{background:rgba(255,255,255,0.1)}
.highlight{background:#facc15!important;color:#000!important;font-weight:bold;box-shadow:0 0 10px rgba(250,204,21,0.6)}
.url-word{color:#60a5fa!important;text-decoration:underline;cursor:pointer}
.md-image{max-width:100%;border-radius:12px;margin:16px 0;display:block;border:1px solid rgba(148,163,184,0.2);box-shadow:0 4px 12px rgba(0,0,0,0.2)}
.md-code-block{background:rgba(0,0,0,0.4);padding:12px;border-radius:8px;font-family:monospace;font-size:14px;color:#94a3b8;overflow-x:auto;margin:12px 0;white-space:pre-wrap}
.slider-row{display:grid;grid-template-columns:78px 1fr 56px;gap:10px;align-items:center;margin:12px 0}
input[type="range"]{padding:0;height:32px;accent-color:var(--accent);background:transparent;border:0}
.file-upload-wrapper{display:flex;align-items:center;gap:12px;margin-bottom:12px;background:rgba(15,23,42,0.90);border:1px dashed rgba(71,85,105,0.85);border-radius:12px;padding:12px}
.upload-btn{margin:0;padding:12px 20px;background:linear-gradient(135deg,#3b82f6,#8b5cf6);white-space:nowrap;cursor:pointer;border-radius:10px;font-weight:700;font-size:15px;color:white;text-align:center;display:inline-block;box-shadow:0 4px 12px rgba(59,130,246,0.3)}
.upload-btn:hover{opacity:0.9}
.file-name{color:#cbd5e1;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1}
footer{text-align:center;margin-top:30px;color:#94a3b8;font-size:12px;padding:20px 0}
.url-options{display:grid; grid-template-columns: 1fr 1fr; gap:10px; margin:10px 0;}
.url-options label{margin:0 0 4px 0; font-size:12px;}
.url-options select{margin:0; padding:10px;}
</style></head><body><div class="container"><header><h1>Termux Read Aloud</h1><div class="credit">Made By Aryan Giri | giriaryan694-a11y</div></header>
<div class="tabs"><button class="tab-btn active" id="urlBtn" onclick="showTab('url')">URL Mode</button><button class="tab-btn" id="textBtn" onclick="showTab('text')">Paste Text</button><button class="tab-btn" id="fileBtn" onclick="showTab('file')">File Mode</button></div>
<div class="card" id="urlTab">
    <label>Web URL</label>
    <input id="url" type="url" placeholder="https://example.com/article">
    <div class="url-options">
        <div>
            <label>Device View</label>
            <select id="ua_mode" onchange="pushSettings()">
                <option value="desktop">Desktop</option>
                <option value="mobile">Mobile</option>
            </select>
        </div>
        <div>
            <label>Reader Mode</label>
            <select id="reader_mode" onchange="pushSettings()">
                <option value="off">Off (Full Page)</option>
                <option value="on">On (Article Only)</option>
            </select>
        </div>
    </div>
    <button class="btn primary" id="readUrlBtn" onclick="speakUrl()">Read URL</button>
</div>
<div class="card" id="textTab" style="display:none;"><label>Paste Text</label><textarea id="text" placeholder="Paste text..."></textarea><button class="btn primary" id="readTextBtn" onclick="speakText()">Read Text</button></div>
<div class="card" id="fileTab" style="display:none;">
    <label>Upload Document or Media</label>
    <div class="file-upload-wrapper">
        <label for="fileInput" class="upload-btn">📁 Select File</label>
        <span id="fileName" class="file-name">No file selected</span>
    </div>
    <input type="file" id="fileInput" accept=".pdf,.txt,.md,.markdown,.html,.htm,.jpg,.jpeg,.png,.bmp,.webp,.mp4,.mkv,.webm,.mp3,.wav,.m4a,.ogg" style="display:none;">
    <button class="btn primary" id="readFileBtn" onclick="speakFile()">Read File</button>
</div>
<div class="card"><div style="display:flex;justify-content:space-between;margin-bottom:10px"><div class="status-pill" id="status">IDLE</div><div id="progress" style="font-weight:700;color:#94a3b8">0 / 0</div></div>
<div id="media-preview" class="media-preview hidden"></div>
<div id="processing-bar" class="processing-bar hidden">
    <div class="processing-bar-inner">
        <div class="spinner"></div>
        <span id="processing-text">Processing...</span>
    </div>
</div>
<div class="now" id="words_container">Nothing is playing.</div>
<div class="controls">
    <button class="btn success" id="startBtn" onclick="doStart()" disabled>▶ Start</button>
    <button class="btn" id="prevBtn" onclick="doPrev()" disabled>⏪ Prev</button>
    <button class="btn" id="nextWordBtn" onclick="doNextWord()" disabled>Next ⏩</button>
    <button class="btn" id="pauseBtn" onclick="doPause()" disabled>Pause</button>
    <button class="btn danger" id="stopBtn" onclick="doStop()" disabled>Stop</button>
    <button class="btn" id="resetBtn" onclick="doReset()" style="background:#b45309">Reset</button>
</div></div>
<div class="card"><label>TTS Engine</label><select id="engine_sel" onchange="changeEngine()"></select><label>Voice</label><select id="voice" onchange="pushSettings()"></select>
<div class="slider-row"><label>Speed</label><input id="speed" type="range" min="50" max="200" step="5" value="100" oninput="updateLabels()" onchange="pushSettings()"><span id="speedVal">100</span></div>
<div class="slider-row"><label>Pitch</label><input id="pitch" type="range" min="50" max="150" step="1" value="100" oninput="updateLabels()" onchange="pushSettings()"><span id="pitchVal">100</span></div>
<div class="slider-row"><label>Volume</label><input id="volume" type="range" min="50" max="200" step="5" value="100" oninput="updateLabels()" onchange="pushSettings()"><span id="volumeVal">100</span></div></div>
<footer>Made By Aryan Giri | giriaryan694-a11y</footer></div>
<script>
const state = { settings: { engine: "edge-tts", voice: "", speed: 100, pitch: 100, volume: 100, ua_mode: "desktop", reader_mode: "off" } };
let loaded_text_session = -1, last_highlighted = -1;
function $(id) { return document.getElementById(id); }
$("fileInput").addEventListener("change", function() {
    $("fileName").textContent = this.files[0] ? this.files[0].name : "No file selected";
});
async function api(path, method="GET", body=null) {
  const opts = {method, headers:{"Accept":"application/json"}};
  if(body) {opts.headers["Content-Type"]="application/json"; opts.body=JSON.stringify(body);}
  const res = await fetch(path, opts); 
  if (!res.ok) { const errData = await res.json().catch(()=>({})); throw new Error(errData.error || "HTTP " + res.status); }
  return await res.json();
}
function showTab(name) {
  $("urlTab").style.display = name === "url" ? "block" : "none";
  $("textTab").style.display = name === "text" ? "block" : "none";
  $("fileTab").style.display = name === "file" ? "block" : "none";
  $("urlBtn").classList.toggle("active", name === "url");
  $("textBtn").classList.toggle("active", name === "text");
  $("fileBtn").classList.toggle("active", name === "file");
}
function updateLabels() { $("speedVal").textContent = $("speed").value; $("pitchVal").textContent = $("pitch").value; $("volumeVal").textContent = $("volume").value; }
async function loadEngines() {
  const st = await api("/api/status"); const sel = $("engine_sel"); sel.innerHTML = "";
  if (st.has_edge_tts) sel.add(new Option("Edge TTS (Neural)", "edge-tts"));
  if (st.has_espeak) sel.add(new Option("espeak (Offline)", "espeak"));
  if (st.has_piper) sel.add(new Option("Piper TTS (Local Neural)", "piper"));
  
  sel.value = st.settings.engine || "edge-tts";
  if (!sel.value && sel.options.length > 0) {
      sel.value = sel.options[0].value;
  }
}
async function loadVoices() {
  const data = await api("/api/voices"); const sel = $("voice"); sel.innerHTML = "";
  data.voices.forEach(v => sel.add(new Option(v.language + " - " + v.name, v.value)));
  if (state.settings.voice) sel.value = state.settings.voice;
}
async function changeEngine() { 
    const newEngine = $("engine_sel").value;
    await api("/api/settings", "POST", {engine: newEngine}); 
    await loadVoices(); 
    
    const sel = $("voice");
    if (newEngine === "espeak") {
        sel.value = "en-us";
    } else if (newEngine === "piper") {
        sel.value = "en_US-lessac-medium";
    } else if (newEngine === "edge-tts") {
        sel.value = "en-US-ChristopherNeural";
    }
    
    if (!sel.value && sel.options.length > 0) {
        sel.value = sel.options[0].value;
    }
    
    await pushSettings(); 
}
async function pushSettings() { 
    await api("/api/settings", "POST", { 
        voice: $("voice").value, 
        speed: +$("speed").value, 
        pitch: +$("pitch").value, 
        volume: +$("volume").value,
        ua_mode: $("ua_mode").value,
        reader_mode: $("reader_mode").value
    }); 
}
async function speakUrl() { 
    if(!$("url").value) return; 
    $("readUrlBtn").disabled=true; 
    $("readUrlBtn").textContent = "Fetching...";
    try { await api("/api/speak/url", "POST", {url: $("url").value}); } 
    catch(e) {} 
    finally { $("readUrlBtn").disabled=false; $("readUrlBtn").textContent = "Read URL"; }
}
async function speakText() { if(!$("text").value.trim()) return; $("readTextBtn").disabled=true; await api("/api/speak/text", "POST", {text: $("text").value}); $("readTextBtn").disabled=false; }
async function speakFile() {
  const fileInput = $("fileInput");
  const file = fileInput.files[0]; 
  if (!file) { alert("Please select a file first."); return; }
  
  const allowedExts = ['.pdf','.txt','.md','.markdown','.html','.htm','.jpg','.jpeg','.png','.bmp','.webp','.mp4','.mkv','.webm','.mp3','.wav','.m4a','.ogg'];
  const ext = '.' + file.name.split('.').pop().toLowerCase();
  
  if (!allowedExts.includes(ext)) {
    alert("Unsupported file type: " + ext + "\nPlease select a valid document, image, or media file.");
    return;
  }

  $("readFileBtn").disabled = true; 
  $("readFileBtn").textContent = "Extracting...";
  const reader = new FileReader();
  reader.onload = async function(e) {
    const base64 = e.target.result.split(',')[1];
    try { await api("/api/upload", "POST", {filename: file.name, data: base64}); } 
    catch(err) { alert("Error: " + err.message); } 
    finally { $("readFileBtn").disabled = false; $("readFileBtn").textContent = "Read File"; }
  }; 
  reader.readAsDataURL(file);
}
async function doPause() { const st = await api("/api/status"); if (st.state === "paused") await api("/api/resume", "POST"); else await api("/api/pause", "POST"); }
async function doStop() { await api("/api/stop", "POST"); }
async function doStart() { await api("/api/start", "POST"); }
async function doReset() { if(confirm("Reset everything?")) await api("/api/reset", "POST"); }
async function doPrev() { await api("/api/prev", "POST"); }
async function doNextWord() { await api("/api/next_word", "POST"); }
async function jumpToWord(i) { await api("/api/jump", "POST", {index: i}); }
function renderDisplay(html) {
    const cont = $("words_container");
    cont.innerHTML = html;
    
    cont.querySelectorAll(".url-word").forEach(el => {
        el.onclick = function(e) {
            e.stopPropagation();
            let url = el.getAttribute('data-url');
            if (url && confirm(`Do you want to leave and visit this page?\n\n${url}`)) {
                window.open(url, '_blank');
            }
        };
    });
    
    cont.querySelectorAll(".tts-word:not(.url-word)").forEach(el => {
        el.onclick = function() {
            const idx = parseInt(el.id.split('-')[1]);
            jumpToWord(idx);
        };
    });
}
let isPolling = false;
async function poll() {
  if (isPolling) return;
  isPolling = true;
  try {
      const st = await api("/api/status");
      $("status").textContent = st.state.toUpperCase(); 
      $("status").className = "status-pill status-" + st.state;
      
      const processingBar = $("processing-bar");
      const processingText = $("processing-text");
      
      if (st.state === "fetching") {
          processingBar.classList.remove("hidden");
          processingText.textContent = "Fetching webpage and extracting text...";
          $("words_container").innerHTML = "";
      } else if (st.state === "extracting") {
          processingBar.classList.remove("hidden");
          processingText.textContent = "Processing file and extracting text...";
          $("words_container").innerHTML = "";
      } else {
          processingBar.classList.add("hidden");
      }
      
      if (st.total_words > 0 && loaded_text_session !== st.session_id) { 
          const text_data = await api("/api/text"); 
          renderDisplay(text_data.display_html); 
          loaded_text_session = st.session_id; 
          
          const mediaPreview = $("media-preview");
          if (text_data.media_url && text_data.media_type) {
              mediaPreview.classList.remove("hidden");
              if (text_data.media_type === "image") {
                  mediaPreview.innerHTML = `<img src="${text_data.media_url}" alt="Uploaded Image">`;
              } else if (text_data.media_type === "video") {
                  mediaPreview.innerHTML = `<video src="${text_data.media_url}" controls playsinline></video>`;
              } else if (text_data.media_type === "audio") {
                  mediaPreview.innerHTML = `<audio src="${text_data.media_url}" controls></audio>`;
              }
          } else {
              mediaPreview.classList.add("hidden");
              mediaPreview.innerHTML = "";
          }
      }
      
      if (st.total_words > 0) {
          if (st.current_word_index >= 0) {
              $("progress").textContent = (st.current_word_index + 1) + " / " + st.total_words + " words";
          } else {
              $("progress").textContent = st.total_words + " / " + st.total_words + " words (Completed)";
          }
      } else if (st.state === "fetching" || st.state === "extracting") {
          $("progress").textContent = "0 / 0";
      } else if (st.state === "error") {
          $("progress").textContent = "0 / 0";
          $("words_container").innerHTML = `<span style="color:#f87171;">Error: ${st.error || "Unknown error"}</span>`;
      } else { 
          $("progress").textContent = "0 / 0"; 
          if(loaded_text_session !== -1 && st.state === "idle") { 
              $("words_container").innerHTML = "Nothing is playing."; 
              $("media-preview").classList.add("hidden");
              $("media-preview").innerHTML = "";
              loaded_text_session = -1; 
          } 
      }
      
      if (last_highlighted !== st.current_word_index) {
        if (last_highlighted >= 0) { const oldEl = document.getElementById("w-" + last_highlighted); if (oldEl) oldEl.classList.remove("highlight"); }
        if (st.current_word_index >= 0) { const el = document.getElementById("w-" + st.current_word_index); if (el) { el.classList.add("highlight"); el.scrollIntoView({behavior: "smooth", block: "center"}); } }
        last_highlighted = st.current_word_index;
      }
      $("pauseBtn").textContent = st.state === "paused" ? "Resume" : "Pause";
      $("pauseBtn").disabled = !(st.state === "speaking" || st.state === "paused");
      $("stopBtn").disabled = !st.can_stop;
      $("startBtn").disabled = !(st.total_words > 0);
      $("prevBtn").disabled = !(st.state === "speaking" || st.state === "paused" || st.total_words > 0);
      $("nextWordBtn").disabled = !(st.state === "speaking" || st.state === "paused" || st.total_words > 0);
      if (st.settings) {
        state.settings = st.settings;
        if (document.activeElement !== $("engine_sel")) $("engine_sel").value = st.settings.engine;
        if (document.activeElement !== $("voice")) $("voice").value = st.settings.voice;
        $("speed").value = st.settings.speed; $("pitch").value = st.settings.pitch; $("volume").value = st.settings.volume; updateLabels();
        if ($("ua_mode")) $("ua_mode").value = st.settings.ua_mode || "desktop";
        if ($("reader_mode")) $("reader_mode").value = st.settings.reader_mode || "off";
      }
  } catch (e) {}
  isPolling = false;
}
window.onload = async () => { updateLabels(); await loadEngines(); await loadVoices(); setInterval(poll, 100); };
</script></body></html>"""

class ReaderHandler(BaseHTTPRequestHandler):
    manager = None
    
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionError):
            # Client disconnected prematurely, silently ignore
            pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        
        # Security Headers against XSS and Clickjacking
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-XSS-Protection", "1; mode=block")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        csp = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; media-src 'self'; connect-src 'self';"
        self.send_header("Content-Security-Policy", csp)
        
        self.end_headers()
        self.wfile.write(body)
    def _json(self, obj, code=200): self._send(code, "application/json", json.dumps(obj).encode("utf-8"))
    def _html(self, html): self._send(200, "text/html", html.encode("utf-8"))
    def _read_json(self):
        l = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(l).decode("utf-8") or "{}") if l else {}
    def do_GET(self):
        if self.path == "/": self._html(HTML_PAGE)
        elif self.path.startswith("/media/"):
            filename = urllib.parse.unquote(self.path[7:])
            filename = os.path.basename(filename)
            filepath = os.path.join(BASE_DIR, "uploads", filename)
            if os.path.isfile(filepath):
                mime, _ = mimetypes.guess_type(filepath)
                if not mime: mime = "application/octet-stream"
                
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'self'; media-src 'self';")
                self.end_headers()
                with open(filepath, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            else:
                self.send_error(404)
        elif self.path == "/api/status": self._json(type(self).manager.status())
        elif self.path == "/api/text": self._json(type(self).manager.get_text())
        elif self.path == "/api/voices":
            m = type(self).manager; eng = m.settings.get("engine", "espeak")
            if eng == "edge-tts": voices = get_edge_voices()
            elif eng == "piper": voices = get_piper_voices()
            else: voices = get_espeak_voices(m.espeak_bin)
            self._json({"voices": voices, "engine": eng})
        else: self._json({"error": "not found"}, 404)
    def do_POST(self):
        data = self._read_json()
        m = type(self).manager
        try:
            if self.path == "/api/speak/url": m.speak_url_async(data.get("url", ""))
            elif self.path == "/api/speak/text": 
                text = data.get("text", "")
                display_html, words = process_input(text, 'txt')
                m.speak_text(display_html, words, source="pasted text")
            elif self.path == "/api/settings": return self._json({"ok": True, "settings": m.update_settings(data)})
            elif self.path == "/api/pause": return self._json({"ok": m.pause()})
            elif self.path == "/api/resume": return self._json({"ok": m.resume()})
            elif self.path == "/api/stop": return self._json({"ok": m.stop()})
            elif self.path == "/api/start": return self._json({"ok": m.start()})
            elif self.path == "/api/reset": return self._json({"ok": m.reset_tool()})
            elif self.path == "/api/prev": return self._json({"ok": m.prev_word()})
            elif self.path == "/api/next_word": return self._json({"ok": m.next_word()})
            elif self.path == "/api/jump": return self._json({"ok": m.jump_to_word(data.get("index", 0))})
            elif self.path == "/api/upload":
                filename = data.get("filename", "file.txt")
                ext = os.path.splitext(filename)[1].lower()
                if ext not in ALLOWED_EXTENSIONS:
                    return self._json({"error": f"Unsupported file type: {ext}"}, 400)
                    
                file_data = base64.b64decode(data.get("data", ""))
                m.speak_file_async(filename, file_data, ext)
                return self._json({"ok": True})
            self._json({"ok": True})
        except Exception as exc: self._json({"error": str(exc)}, 500)
    def log_message(self, *args): pass

class ReaderServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-p", "--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--espeak", default=None)
    parser.add_argument("--chromium", default=None)
    parser.add_argument("--logging", action="store_true", help="Enable file logging to ~/.termux_web_reader/termux_read_aloud.log")
    args = parser.parse_args()
    
    if args.logging:
        setup_logging()
        log("File logging enabled. Saving to", LOG_FILE)
        
    run_auto_setup()
    
    manager = SpeechManager(espeak_override=args.espeak, chromium_override=args.chromium)
    ReaderHandler.manager = manager
    
    log(f"{APP_NAME} listening on http://{args.host}:{args.port}")
    log(f"Engines: Edge-TTS ({'Yes' if HAS_EDGE_TTS else 'No'}), espeak ({'Yes' if manager.espeak_bin else 'No'}), Piper ({'Yes' if manager.has_piper else 'No'})")
    log(f"Audio Player: {manager.player_bin or 'Not Found'}")
    
    url = f"http://{args.host}:{args.port}/"
    log(f"Opening browser at {url}...")
    open_browser(url)
    
    server = ReaderServer((args.host, args.port), ReaderHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("\n[read-aloud] Server stopped cleanly. Goodbye!")

if __name__ == "__main__":
    main()
