#!/usr/bin/env python3
"""Build the Khmer TTS narration track inside an OpenFilm project (film.html).

Usage: build_openfilm_timeline.py <render_pack_dir> <openfilm_project_dir>

- Copies chunks/NN.mp3 and subtitles.srt into <project>/audio/.
- Creates a starter film.html if the project has none.
- Writes/replaces <section id="khmer-tts-narration"> with back-to-back <audio>
  clips (start/duration from cumulative integer ms of `file_duration_ms`, so no
  float drift), a placeholder shot per chunk and caption metadata.
- Step 4: re-reads film.html and checks every <audio> file exists, the clip count
  matches manifest.json, clips are contiguous, and total length = sum of
  `file_duration_ms` (±1 ms).

Exit codes: 0 ok, 1 verification failed, 2 bad input.
"""
import argparse
import html
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

TOLERANCE_MS = 1
SECTION_ID = "khmer-tts-narration"
SECTION_RE = re.compile(
    r'[ \t]*<section\b[^>]*\bid="%s"[^>]*>.*?</section>[ \t]*\n?' % SECTION_ID, re.DOTALL
)

SKELETON = """<!DOCTYPE html>
<html lang="km">
<head>
  <meta charset="utf-8">
  <title>Khmer Lesson</title>
</head>
<body>
  <main id="film">
  </main>
</body>
</html>
"""


class PackError(Exception):
    """Invalid or incomplete render-pack / project (exit 2)."""


class VerifyError(Exception):
    """Step 4 verification failed (exit 1)."""


def load_manifest(pack_dir: Path) -> list:
    path = pack_dir / "manifest.json"
    if not path.is_file():
        raise PackError(f"manifest.json not found in {pack_dir}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PackError(f"manifest.json is not valid JSON: {e}")
    chunks = manifest.get("chunks") if isinstance(manifest, dict) else None
    if not isinstance(chunks, list) or not chunks:
        raise PackError("manifest.json has no chunks")
    for c in chunks:
        if not isinstance(c, dict):
            raise PackError("manifest.json chunk is not an object")
        d = c.get("file_duration_ms")
        if not isinstance(c.get("file"), str) or isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
            raise PackError(f"chunk {c.get('index', '?')}: needs 'file' and positive 'file_duration_ms'")
    return chunks


def _sec(ms: int) -> str:
    return f"{ms // 1000}.{ms % 1000:03d}"


def build_section(chunks: list, has_srt: bool) -> str:
    """The narration <section>. Positions come from cumulative integer ms."""
    audio, shots = [], []
    cursor = 0
    for i, c in enumerate(chunks, 1):
        dur = int(round(c["file_duration_ms"]))
        name = Path(c["file"]).name
        audio.append(
            f'    <audio src="audio/{html.escape(name, quote=True)}" data-chunk="{i}" '
            f'data-start="{_sec(cursor)}" data-duration="{_sec(dur)}" '
            f'data-start-ms="{cursor}" data-duration-ms="{dur}"></audio>'
        )
        text = html.escape(str(c.get("text", "")), quote=True)
        shots.append(
            f'    <div class="shot" data-chunk="{i}" data-status="placeholder" '
            f'data-start="{_sec(cursor)}" data-duration="{_sec(dur)}" data-caption="{text}"></div>'
        )
        cursor += dur
    srt = '\n    <track kind="captions" srclang="km" src="audio/subtitles.srt">' if has_srt else ""
    return (
        f'  <section id="{SECTION_ID}" data-clip-count="{len(chunks)}" data-total-ms="{cursor}" '
        f'data-total-duration="{_sec(cursor)}">\n'
        + "\n".join(audio) + "\n" + "\n".join(shots) + srt + "\n  </section>\n"
    )


def write_film(project_dir: Path, section: str) -> Path:
    film = project_dir / "film.html"
    doc = film.read_text(encoding="utf-8") if film.is_file() else SKELETON
    if SECTION_RE.search(doc):
        doc = SECTION_RE.sub(lambda _m: section, doc, count=1)
    elif "</main>" in doc:
        doc = doc.replace("</main>", section + "  </main>", 1)
    elif "</body>" in doc:
        doc = doc.replace("</body>", section + "</body>", 1)
    else:
        doc += "\n" + section
    film.write_text(doc, encoding="utf-8")
    return film


def copy_assets(pack_dir: Path, project_dir: Path, chunks: list) -> bool:
    """Copy chunk MP3s + subtitles into <project>/audio/. Missing files are left for Step 4 to report."""
    audio = project_dir / "audio"
    audio.mkdir(parents=True, exist_ok=True)
    for c in chunks:
        src = pack_dir / c["file"]
        if src.is_file():
            shutil.copyfile(src, audio / Path(c["file"]).name)
    srt = pack_dir / "subtitles.srt"
    if srt.is_file():
        shutil.copyfile(srt, audio / "subtitles.srt")
        return True
    return False


class _NarrationParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_section = False
        self.found = False
        self.clips = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and a.get("id") == SECTION_ID:
            self.in_section = self.found = True
        elif tag == "audio" and self.in_section:
            self.clips.append(a)

    def handle_endtag(self, tag):
        if tag == "section":
            self.in_section = False


def verify_film(project_dir: Path, chunks: list) -> int:
    """Step 4: re-read film.html; check files, count, contiguity and total length. Returns total ms."""
    film = project_dir / "film.html"
    if not film.is_file():
        raise VerifyError(f"film.html not found in {project_dir}")
    p = _NarrationParser()
    p.feed(film.read_text(encoding="utf-8"))
    if not p.found:
        raise VerifyError(f'<section id="{SECTION_ID}"> not found in film.html')
    if len(p.clips) != len(chunks):
        raise VerifyError(f"clip count {len(p.clips)} != manifest chunk count {len(chunks)}")
    try:
        parsed = [(float(a["data-start"]) * 1000, float(a["data-duration"]) * 1000, a.get("src", "")) for a in p.clips]
    except (KeyError, ValueError):
        raise VerifyError("audio clip with missing/invalid data-start or data-duration")
    parsed.sort(key=lambda t: t[0])
    expected_ms = sum(int(round(c["file_duration_ms"])) for c in chunks)
    cursor = 0.0
    for start, dur, src in parsed:
        if not src or not (project_dir / src).is_file():
            raise VerifyError(f"audio file missing: {src or '(no src)'}")
        if abs(start - cursor) > TOLERANCE_MS:
            kind = "gap" if start > cursor else "overlap"
            raise VerifyError(f"{kind} before {src}: at {start:.1f} ms, expected {cursor:.1f} ms")
        cursor = start + dur
    if abs(cursor - expected_ms) > TOLERANCE_MS:
        raise VerifyError(f"timeline is {cursor:.1f} ms but manifest sums to {expected_ms} ms")
    return round(cursor)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the Khmer TTS narration track in an OpenFilm film.html.")
    ap.add_argument("pack_dir", type=Path, help="extracted render-pack (manifest.json, chunks/, subtitles.srt)")
    ap.add_argument("project_dir", type=Path, help="OpenFilm project directory (film.html is created if missing)")
    args = ap.parse_args(argv)
    try:
        if not args.pack_dir.is_dir():
            raise PackError(f"not a directory: {args.pack_dir}")
        chunks = load_manifest(args.pack_dir)
        if args.project_dir.exists() and not args.project_dir.is_dir():
            raise PackError(f"not a directory: {args.project_dir}")
        args.project_dir.mkdir(parents=True, exist_ok=True)
        has_srt = copy_assets(args.pack_dir, args.project_dir, chunks)
        write_film(args.project_dir, build_section(chunks, has_srt))
        total = verify_film(args.project_dir, chunks)
    except PackError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except VerifyError as e:
        print(f"VERIFY FAILED: {e}", file=sys.stderr)
        return 1
    print(f"OK: {len(chunks)} clips, {total} ms -> {args.project_dir / 'film.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
