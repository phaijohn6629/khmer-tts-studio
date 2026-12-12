"""Build the Khmer TTS narration track inside an OpenFilm project (film.html).

Usage: build_openfilm_timeline.py <render_pack_dir> <openfilm_project_dir>

Follows OpenFilm's film.html schema (skill `openfilm/film`): each <section> is a
track of non-overlapping clips; an <audio> clip is `src="file#t=in,out"` placed
at `at` seconds; media lives in assets/; a sound's words are a .vtt beside it.

- Copies chunks/NN.mp3 to <project>/assets/khmer-tts/NN.mp3 and writes a
  NN.vtt beside each (one cue with the chunk text; Studio builds the caption
  track from it).
- Creates a starter film.html if missing. Writes/replaces ONE track (<section>)
  whose clips have ids `khmer-tts-NN`; every other track is left untouched.
- Clips are back-to-back: `at` and `#t=0,dur` come from cumulative integer ms of
  `file_duration_ms` (no float drift).
- Step 4: re-reads film.html and checks every <audio> file exists, clip count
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
ID_PREFIX = "khmer-tts-"
ASSET_DIR = "assets/khmer-tts"
SECTION_RE = re.compile(r"[ \t]*<section\b[^>]*>.*?</section>[ \t]*\n?", re.DOTALL)

SKELETON = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=1920, height=1080">
</head>
<body>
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


def _vtt_time(ms: int) -> str:
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def _clip_id(i: int) -> str:
    return f"{ID_PREFIX}{i:02d}"


def _stem(c: dict) -> str:
    return Path(c["file"]).stem


def build_section(chunks: list) -> str:
    """The narration track. Positions come from cumulative integer ms."""
    clips = []
    cursor = 0
    for i, c in enumerate(chunks, 1):
        dur = int(round(c["file_duration_ms"]))
        src = html.escape(f"{ASSET_DIR}/{Path(c['file']).name}#t=0,{_sec(dur)}", quote=True)
        clips.append(f'  <audio id="{_clip_id(i)}" src="{src}" at="{_sec(cursor)}"></audio>')
        cursor += dur
    return "<section>\n" + "\n".join(clips) + "\n</section>\n"


def _is_ours(section_html: str) -> bool:
    return re.search(r'<audio\b[^>]*\bid="%s' % ID_PREFIX, section_html) is not None


def write_film(project_dir: Path, section: str) -> Path:
    """Replace our track (found by its clip ids) or append it as the last track."""
    film = project_dir / "film.html"
    doc = film.read_text(encoding="utf-8") if film.is_file() else SKELETON
    ours = [m for m in SECTION_RE.finditer(doc) if _is_ours(m.group(0))]
    if ours:
        first = ours[0]
        # drop any extra copies, then swap the first one
        for m in reversed(ours[1:]):
            doc = doc[: m.start()] + doc[m.end():]
        doc = doc[: first.start()] + section + doc[first.end():]
    elif "</body>" in doc:
        doc = doc.replace("</body>", section + "</body>", 1)
    else:
        doc += "\n" + section
    film.write_text(doc, encoding="utf-8")
    return film


def copy_assets(pack_dir: Path, project_dir: Path, chunks: list) -> None:
    """Copy chunk MP3s and write a .vtt beside each. Missing MP3s are left for Step 4 to report."""
    out = project_dir / ASSET_DIR
    out.mkdir(parents=True, exist_ok=True)
    for c in chunks:
        src = pack_dir / c["file"]
        if src.is_file():
            shutil.copyfile(src, out / Path(c["file"]).name)
        text = str(c.get("text", "")).strip()
        if text:
            dur = int(round(c["file_duration_ms"]))
            text = html.escape(text, quote=False).replace("-->", "--&gt;")
            cue = f"WEBVTT\n\n00:00:00.000 --> {_vtt_time(dur)}\n{text}\n"
            (out / f"{_stem(c)}.vtt").write_text(cue, encoding="utf-8")


class _NarrationParser(HTMLParser):
    """Collects <audio> clips whose id starts with khmer-tts- (our track)."""

    def __init__(self):
        super().__init__()
        self.clips = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "audio" and (a.get("id") or "").startswith(ID_PREFIX):
            self.clips.append(a)


def _clip_times(a: dict):
    """(start_ms, length_ms, file) from `at`, `src#t=in,out` and `speed`."""
    src = a.get("src") or ""
    path, _, frag = src.partition("#")
    m = re.search(r"(?:^|&)t=([\d.]+)(?:,([\d.]+))?", frag)
    if not path or not m or m.group(2) is None:
        raise VerifyError(f"{a.get('id')}: src needs #t=in,out")
    speed = float(a.get("speed") or 1)
    length = (float(m.group(2)) - float(m.group(1))) * 1000 / speed
    return float(a.get("at") or 0) * 1000, length, path


def verify_film(project_dir: Path, chunks: list) -> int:
    """Step 4: re-read film.html; check files, count, contiguity and total length. Returns total ms."""
    film = project_dir / "film.html"
    if not film.is_file():
        raise VerifyError(f"film.html not found in {project_dir}")
    p = _NarrationParser()
    p.feed(film.read_text(encoding="utf-8"))
    if not p.clips:
        raise VerifyError(f"no <audio id=\"{ID_PREFIX}NN\"> clips found in film.html")
    if len(p.clips) != len(chunks):
        raise VerifyError(f"clip count {len(p.clips)} != manifest chunk count {len(chunks)}")
    try:
        parsed = [_clip_times(a) for a in p.clips]
    except ValueError:
        raise VerifyError("audio clip with invalid at / #t= / speed")
    parsed.sort(key=lambda t: t[0])
    expected_ms = sum(int(round(c["file_duration_ms"])) for c in chunks)
    cursor = 0.0
    for start, length, path in parsed:
        if not (project_dir / path).is_file():
            raise VerifyError(f"audio file missing: {path}")
        if abs(start - cursor) > TOLERANCE_MS:
            kind = "gap" if start > cursor else "overlap"
            raise VerifyError(f"{kind} before {path}: at {start:.1f} ms, expected {cursor:.1f} ms")
        cursor = start + length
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
        copy_assets(args.pack_dir, args.project_dir, chunks)
        write_film(args.project_dir, build_section(chunks))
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
