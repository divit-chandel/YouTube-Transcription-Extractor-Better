import os
import re
import subprocess
import tempfile
from urllib.parse import urlparse, parse_qs


def extract_video_id(url: str) -> str:
    u = urlparse(url)

    # youtu.be/<id>
    if u.netloc in {"youtu.be"}:
        vid = u.path.strip("/").split("/")[0]
        if vid:
            return vid

    # youtube.com/watch?v=<id>
    if "youtube.com" in u.netloc:
        qs = parse_qs(u.query)
        if "v" in qs and qs["v"]:
            return qs["v"][0]

        # youtube.com/shorts/<id>
        parts = [p for p in u.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"shorts", "live", "embed"}:
            return parts[1]

    raise ValueError("Could not extract video id from URL")


def vtt_to_text(vtt: str) -> str:
    lines = []
    for raw in vtt.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == "WEBVTT":
            continue
        if re.match(r"^\d{2}:\d{2}:\d{2}\.\d{3}\s-->\s\d{2}:\d{2}:\d{2}\.\d{3}", line):
            continue
        if line.isdigit():
            continue
        if line.startswith(("NOTE", "STYLE", "REGION")):
            continue

        # Remove simple HTML-ish tags yt captions may contain
        line = re.sub(r"<[^>]+>", "", line).strip()
        if line:
            lines.append(line)

    # Collapse duplicates that often occur in auto-captions
    out = []
    prev = None
    for line in lines:
        if line != prev:
            out.append(line)
        prev = line

    return " ".join(out)


def fetch_transcript_with_ytdlp(url: str, lang: str = "en") -> str:
    with tempfile.TemporaryDirectory() as td:
        outtmpl = os.path.join(td, "%(id)s.%(ext)s")

        # Writes subtitles if available; falls back to auto-subs if needed
        cmd = [
            "yt-dlp",
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs",
            lang,
            "--sub-format",
            "vtt",
            "-o",
            outtmpl,
            url,
        ]

        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "yt-dlp failed")

        vid = extract_video_id(url)

        # Prefer manual subs, else auto subs (yt-dlp naming varies by source)
        candidates = [
            os.path.join(td, f"{vid}.{lang}.vtt"),
            os.path.join(td, f"{vid}.{lang}.orig.vtt"),
            os.path.join(td, f"{vid}.{lang}-orig.vtt"),
            os.path.join(td, f"{vid}.{lang}.vtt"),  # repeated intentionally: some sites normalize
        ]

        vtt_path = next((p for p in candidates if os.path.exists(p)), None)
        if not vtt_path:
            # As a fallback, pick any .vtt produced for this id
            produced = [fn for fn in os.listdir(td) if fn.startswith(vid) and fn.endswith(".vtt")]
            if not produced:
                raise RuntimeError("No VTT subtitles found (no captions available in requested language?)")
            vtt_path = os.path.join(td, produced[0])

        with open(vtt_path, "r", encoding="utf-8", errors="replace") as f:
            return vtt_to_text(f.read())


def main(url: str) -> str:
    try:
        return fetch_transcript_with_ytdlp(url, lang="en")
    except Exception as err:
        print(f"Error: {err}")
        return ""


if __name__ == "__main__":
    while True:
        video_url = input("Enter a YouTube video link: ").strip()
        print("\nHere's the transcript:\n")
        print(main(video_url))