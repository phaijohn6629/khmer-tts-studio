#!/usr/bin/env python3
"""Build an OpenShot (.osp) project from an extracted Khmer TTS render-pack.

Usage: build_openshot_timeline.py <render_pack_dir> <output.osp>

Places chunks/NN.mp3 back-to-back on one narration layer using the exact
`file_duration_ms` from manifest.json, then verifies (Step 4) that the written
timeline is gap-free and its length equals the sum of `file_duration_ms` (±1 ms).

Exit codes: 0 ok, 1 verification failed, 2 bad input.
"""
import argparse
import json
import sys
import uuid
from pathlib import Path

TOLERANCE_MS = 1


class PackError(Exception):
    """Invalid or incomplete render-pack (exit 2)."""


class VerifyError(Exception):
    """Step 4 verification failed (exit 1)."""


def _uid() -> str:
    return uuid.uuid4().hex[:10].upper()


def load_manifest(pack_dir: Path) -> list:
    path = pack_dir / "manifest.json"
    if not path.is_file():
        raise PackError(f"manifest.json not found in {pack_dir}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PackError(f"manifest.json is not valid JSON: {e}")
    chunks = manifest.get("chunks")
    if not isinstance(chunks, list) or not chunks:
        raise PackError("manifest.json has no chunks")
    for c in chunks:
        d = c.get("file_duration_ms") if isinstance(c, dict) else None
        if not isinstance(c.get("file"), str) or isinstance(d, bool) or not isinstance(d, (int, float)) or d <= 0:
            raise PackError(f"chunk {c.get('index', '?')}: needs 'file' and positive 'file_duration_ms'")
    return chunks


def build_project(pack_dir: Path, chunks: list, fps: int = 30) -> dict:
    """OpenShot project dict. Positions come from cumulative integer ms (no float drift)."""
    layer_id = _uid()
    files, clips = [], []
    cursor_ms = 0
    for c in chunks:
        dur_ms = int(round(c["file_duration_ms"]))
        path = str((pack_dir / c["file"]).resolve())
        dur_s = dur_ms / 1000
        file_id = _uid()
        reader = {
            "path": path, "type": "FFmpegReader", "has_audio": True, "has_video": False,
            "duration": dur_s, "channels": 1, "sample_rate": 24000,
        }
        files.append({"id": file_id, "path": path, "media_type": "audio", "duration": dur_s, **{k: reader[k] for k in ("has_audio", "has_video", "channels", "sample_rate")}})
        clips.append({
            "id": _uid(), "file_id": file_id, "layer": 1, "title": Path(c["file"]).name,
            "position": cursor_ms / 1000, "start": 0.0, "end": dur_s,
            "volume": {"Points": [{"co": {"X": 1.0, "Y": 1.0}, "interpolation": 2}]},
            "reader": reader,
        })
        cursor_ms += dur_ms
    srt = pack_dir / "subtitles.srt"
    return {
        "id": _uid(), "version": {"openshot-qt": "3.0.0", "libopenshot": "0.3.0"},
        "fps": {"num": fps, "den": 1}, "width": 1920, "height": 1080,
        "sample_rate": 44100, "channels": 2, "channel_layout": 3,
        "duration": cursor_ms / 1000, "scale": 15, "tick_pixels": 100, "playhead_position": 0,
        "files": files, "clips": clips, "effects": [], "export_settings": {},
        "layers": [{"id": layer_id, "label": "Narration", "number": 1, "y": 0, "lock": False}],
        "khmer_tts": {"subtitles": str(srt.resolve()) if srt.is_file() else None, "chunk_count": len(chunks)},
    }


def verify_project(osp_path: Path, chunks: list) -> int:
    """Step 4: re-read the .osp, check files exist, contiguity, and total length. Returns total ms."""
    project = json.loads(Path(osp_path).read_text(encoding="utf-8"))
    clips = sorted(project.get("clips", []), key=lambda c: c["position"])
    if len(clips) != len(chunks):
        raise VerifyError(f"clip count {len(clips)} != manifest chunk count {len(chunks)}")
    expected_ms = sum(c["file_duration_ms"] for c in chunks)
    cursor = 0.0
    for clip in clips:
        path = clip["reader"]["path"]
        if not Path(path).is_file():
            raise VerifyError(f"audio file missing: {path}")
        pos_ms = clip["position"] * 1000
        if abs(pos_ms - cursor) > TOLERANCE_MS:
            kind = "gap" if pos_ms > cursor else "overlap"
            raise VerifyError(f"{kind} before {clip.get('title')}: at {pos_ms:.1f} ms, expected {cursor:.1f} ms")
        cursor = pos_ms + (clip["end"] - clip["start"]) * 1000
    total_ms = round(cursor)
    if abs(cursor - expected_ms) > TOLERANCE_MS:
        raise VerifyError(f"timeline is {cursor:.1f} ms but manifest sums to {expected_ms} ms")
    return total_ms


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build an OpenShot .osp from a Khmer TTS render-pack directory.")
    ap.add_argument("pack_dir", type=Path, help="extracted render-pack (manifest.json, chunks/, subtitles.srt)")
    ap.add_argument("output", type=Path, help="output .osp path")
    args = ap.parse_args(argv)
    try:
        if not args.pack_dir.is_dir():
            raise PackError(f"not a directory: {args.pack_dir}")
        chunks = load_manifest(args.pack_dir)
        project = build_project(args.pack_dir, chunks)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
        total = verify_project(args.output, chunks)
    except PackError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except VerifyError as e:
        print(f"VERIFY FAILED: {e}", file=sys.stderr)
        return 1
    print(f"OK: {len(chunks)} clips, {total} ms -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
