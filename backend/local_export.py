"""
Sync to Local Folder — សរសេរ render-pack/.zip ចូលថាសផ្ទាល់ (OpenShot / OpenFilm automation)។
អនុញ្ញាតតែពេល ADMIN_MODE=1 លើម៉ាស៊ីនផ្ទាល់ (is_local) ហើយថតត្រូវនៅក្នុង Home របស់អ្នកប្រើប៉ុណ្ណោះ។
"""
import io
import os
import re
import time
import zipfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Request

from api_keys import Identity
from rate_limit import is_local

DEFAULT_EXPORT_DIR = "~/Movies/KhmerTTS_Exports"
_MAX_EXTRACT_BYTES = 512 * 1024 * 1024


def local_export_available(identity: Identity, request: Request) -> bool:
    return os.getenv("ADMIN_MODE") == "1" and is_local(request) and identity.is_admin


def resolve_export_dir(raw: Optional[str]) -> Path:
    """ថតគោលដៅដែលបានផ្ទៀងផ្ទាត់ — ត្រូវនៅក្នុង Home (resolve តាម symlink ហើយ)"""
    home = Path.home().resolve()
    path = Path((raw or "").strip() or DEFAULT_EXPORT_DIR).expanduser()
    if not path.is_absolute():
        raise HTTPException(status_code=400, detail="ផ្លូវថតត្រូវជាផ្លូវពេញ (ឧ. ~/Movies/KhmerTTS_Exports)។")
    path = path.resolve()
    if path == home or home not in path.parents:
        raise HTTPException(status_code=400, detail="ថតត្រូវនៅក្នុង Home របស់អ្នក (មិនមែន Home ផ្ទាល់)។")
    return path


def save_pack_locally(pack: bytes, raw_dir: Optional[str], identity: Identity, request: Request, label: str = "pack") -> dict:
    """សរសេរ .zip + ថតបកចេញ (chunks/NN.mp3, manifest.json …) → {zip, folder}"""
    if not local_export_available(identity, request):
        raise HTTPException(status_code=403, detail="Sync to Local Folder ប្រើបានតែលើម៉ាស៊ីនផ្ទាល់ក្នុងមុខងារ ADMIN_MODE ប៉ុណ្ណោះ។")
    root = resolve_export_dir(raw_dir)
    safe = re.sub(r"[^A-Za-z0-9_-]", "", label)[:30] or "pack"
    stem = f"{safe}_{time.strftime('%Y%m%d_%H%M%S')}"
    try:
        root.mkdir(parents=True, exist_ok=True)
        folder = root / stem
        folder.mkdir(exist_ok=False)
        with zipfile.ZipFile(io.BytesIO(pack)) as z:
            if sum(i.file_size for i in z.infolist()) > _MAX_EXTRACT_BYTES:
                raise HTTPException(status_code=400, detail="កញ្ចប់ធំពេក។")
            for info in z.infolist():
                target = (folder / info.filename).resolve()
                if folder.resolve() not in target.parents:  # zip-slip
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(info))
        zip_path = root / f"{stem}.zip"
        zip_path.write_bytes(pack)
    except HTTPException:
        raise
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"សរសេរចូលថតមិនបាន៖ {e.strerror or e}")
    return {"zip": str(zip_path), "folder": str(folder)}
