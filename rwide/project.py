"""Mod folders: safe paths, creation, .rwmod packing and import."""
import shutil
import zipfile
from pathlib import Path

from . import sprites, units

MAX_IMPORT = 512 * 1024 * 1024


def safe(root, relative):
    """Join a user-supplied path to root, refusing anything that escapes it."""
    root = Path(root).resolve()
    path = (root / str(relative)).resolve()
    if path != root and root not in path.parents:
        raise ValueError("Path is outside the mod folder.")
    return path


def new_mod(workspace, title):
    title = " ".join(str(title).split())[:60] or "My Mod"
    root = safe(workspace, units.slug(title))
    if root.exists():
        raise FileExistsError("A mod with that name already exists.")
    root.mkdir(parents=True)
    (root / "mod-info.txt").write_text(
        f"[mod]\ntitle: {title}\ndescription: Made with RWIDE\nminVersion: 1.15\nthumbnail: thumbnail.png\n",
        encoding="utf-8")
    art, _ = sprites.unit_set("tank", 96, "steel", sum(map(ord, title)), 2, 1)
    thumb = sprites.Canvas(128, 112)
    thumb.rect(0, 0, 128, 112, (30, 36, 46, 255))
    thumb.paste(art[""], 16, 8)
    thumb.paste(art["_turret"], 16, 8)
    (root / "thumbnail.png").write_bytes(thumb.png())
    return root.name


def pack(root, out_dir):
    """Zip the mod's contents into <name>.rwmod with mod-info.txt at the top level."""
    root, out_dir = Path(root), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{root.name}.rwmod"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file() and not path.is_symlink() and not any(p.startswith(".") for p in path.relative_to(root).parts):
                archive.write(path, path.relative_to(root).as_posix())
    return target


def import_rwmod(workspace, archive_path, name):
    target = safe(workspace, units.slug(name))
    if target.exists():
        raise FileExistsError("A mod with that name already exists.")
    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        if sum(i.file_size for i in infos) > MAX_IMPORT:
            raise ValueError("That mod is too large to import.")
        for info in infos:
            safe(target, info.filename.replace("\\", "/"))
        target.mkdir(parents=True)
        for info in infos:
            path = safe(target, info.filename.replace("\\", "/"))
            if info.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(path, "wb") as out:
                shutil.copyfileobj(source, out)
    return target.name
