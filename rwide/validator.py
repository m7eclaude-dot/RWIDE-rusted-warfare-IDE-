"""Find mistakes in a Rusted Warfare mod before the game does."""
import difflib
import json
import re
import struct
from pathlib import Path

SCHEMA = json.loads((Path(__file__).parent / "data" / "schema.json").read_text(encoding="utf-8"))
TEXT_SUFFIXES = (".ini", ".template")
REQUIRED = {
    "core": ["name", "maxHp", "price", "mass", "radius"],
    "graphics": ["image"],
    "movement": ["movementType"],
    "attack": ["canAttack", "canAttackFlyingUnits", "canAttackLandUnits", "canAttackUnderwaterUnits"],
}
MOVEMENT = ["NONE", "LAND", "AIR", "WATER", "HOVER", "BUILDING", "OVER_CLIFF", "OVER_CLIFF_WATER"]
BOOL_KEYS = {"canAttack", "canAttackFlyingUnits", "canAttackLandUnits", "canAttackUnderwaterUnits", "canShoot",
             "isBuilding", "isBio"}
NUMBER_KEYS = {"price", "maxHp", "mass", "radius", "techLevel", "maxAttackRange", "shootDelay", "directDamage",
               "areaDamage", "areaRadius", "life", "speed", "moveSpeed", "maxShield", "total_frames"}
# keys the catalogs miss but published mods use
EXTRA_KEYS = {"turret": {"canAttack"}, "attachment": {"canAttack"}, "decal": {"alwayStartDirAtZero"},
              "resource": {"displayColor", "priority"}, "ai": {"useAsAttacker"}, "graphics": {"imageSmoothing"}}


def family(section):
    if section.startswith("global_resource"):
        return "global_resource"
    return section.split("_")[0]


def _pattern(key):
    key = re.escape(key.replace("_TYPE_", "_{TYPE}_"))
    for token, rx in ((r"\{NUM\}", r"\d+"), (r"\{LANG\}", r"[A-Za-z-]+"), (r"\{TYPE\}", r"[A-Za-z]+")):
        key = key.replace(token, rx)
    return re.sub(r"^mutatorX_", r"mutator\\d+_", key)


_ALLOWED = {}


def allowed_keys(fam):
    """(literal keys, compiled placeholder patterns) for a section family."""
    if fam not in _ALLOWED:
        names = set(SCHEMA["sections"].get(fam, [])) | set(SCHEMA["universal"]) | EXTRA_KEYS.get(fam, set())
        if fam == "hiddenAction":
            names |= set(SCHEMA["sections"]["action"])
        rx = [re.compile(_pattern(n) + r"\Z") for n in names if "{" in n or "_TYPE_" in n or n.startswith("mutatorX_")]
        if fam == "animation":  # keyframes such as arm1_0.4s or leg2_1s
            rx.append(re.compile(r"[A-Za-z]+\w*_\d+(\.\d+)?s?\Z"))
        if fam == "core":  # canBuild links can be written inline as canBuild_1_name etc.
            rx += [re.compile(r"canBuild_\d+_" + _pattern(n) + r"\Z") for n in SCHEMA["sections"]["canBuild"]]
        if fam == "projectile":
            rx.append(re.compile(r"mutator.+_(ifUnitWithTags|ifUnitWithoutTags|directDamageMultiplier|"
                                 r"areaDamageMultiplier|changedExplodeEffect|addResourcesDirectHit|addResourcesAreaHit)\Z"))
        _ALLOWED[fam] = (names, rx)
    return _ALLOWED[fam]


def is_known(fam, key):
    literal, patterns = allowed_keys(fam)
    for name in (key, re.sub(r"_[a-z]{2}\Z", "", key)):  # any text key can carry a language suffix
        if name in literal or any(p.match(name) for p in patterns):
            return True
    return False


def parse(text):
    """Yield sections as dicts: name, line, entries[(key, value, line)]. Also returns syntax problems."""
    sections, problems, current, block = [], [], None, None
    for number, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        line = raw.strip()
        if block is not None:  # inside a """ multi-line value
            block[1].append(raw)
            if '"""' in line:
                current["entries"].append((block[0], "\n".join(block[1]), block[2]))
                block = None
            continue
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            match = re.match(r"\[([^\]]+)\]\s*\Z", line)
            if not match:
                problems.append((number, "error", "Section header must look like [name] with nothing after it."))
                continue
            current = {"name": match.group(1).strip(), "line": number, "entries": []}
            sections.append(current)
            continue
        match = re.match(r"([^:=]+?)\s*[:=](.*)\Z", line)
        if not match:
            problems.append((number, "error", "Line is not 'key: value', a [section] or a # comment."))
            continue
        if current is None:
            problems.append((number, "error", "Key appears before any [section]."))
            continue
        key, value = match.group(1), match.group(2).strip()
        if value.count('"""') == 1:
            block = [key, [value], number]
            continue
        current["entries"].append((key, value, number))
    if block is not None:
        problems.append((block[2], "error", 'Multi-line value is missing its closing """.'))
    return sections, problems


def png_size(path):
    try:
        with open(path, "rb") as handle:
            head = handle.read(24)
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def resolve(root, ini_dir, value):
    """Resolve a file reference the way mods write them: relative, ROOT: or leading slash, either slash."""
    value = value.replace("\\", "/")
    if value.upper().startswith("ROOT:"):
        base, value = root, value[5:]
    elif value.startswith("/"):
        base = root
    else:
        base = ini_dir
    path = base / value.lstrip("/")
    if path.exists():
        return path
    for part in value.strip("/").split("/"):  # mods made on Windows often differ only in letter case
        if part == "..":
            base = base.parent
            continue
        try:
            base = next(p for p in base.iterdir() if p.name.lower() == part.lower())
        except (OSError, StopIteration):
            return path
    return base


def _check_type(key, value):
    """Only judge keys whose type is certain; the reference's type column is too loose for the rest."""
    lowered = value.lower()
    if not value or lowered.startswith("if ") or any(t in value for t in ("${", "self.", "memory.", "%{")):
        return None
    if key == "movementType":
        return None if value.upper() in MOVEMENT else "movementType must be one of " + ", ".join(MOVEMENT) + "."
    if key in BOOL_KEYS and re.match(r"[A-Za-z]+\Z", value) and lowered not in ("true", "false"):
        return f"{key} needs true or false."
    if key in NUMBER_KEYS and re.match(r"[A-Za-z]+\Z", value) and lowered != "infinity":
        return f"{key} needs a number."
    return None


def check_text(text, path=None, root=None, mod_units=(), partial=False):
    """Validate one unit file. Returns problems as dicts with line, level, message."""
    sections, raw = parse(text)
    problems = list(raw)
    add = lambda line, level, message: problems.append((line, level, message))
    ini_dir = Path(path).parent if path else None
    root = Path(root) if root else ini_dir
    names = {s["name"] for s in sections}
    inherits_file = any(k in ("copyFrom", "@copyFromSection") for s in sections for k, _, _ in s["entries"]
                        if s["name"] == "core")
    is_template = partial or bool(path and str(path).endswith(".template")) or any(
        k == "dont_load" and v.lower() == "true" for s in sections for k, v, _ in s["entries"])
    known_units = set(SCHEMA["units"]) | set(mod_units) | {"NULL"}
    seen_sections = {}
    if ini_dir:  # an all-units.template in this folder or above fills in missing keys for every unit
        for folder in (ini_dir, *ini_dir.parents):
            if (folder / "all-units.template").is_file():
                inherits_file = True
            if folder == root:
                break

    for section in sections:
        name, fam = section["name"], family(section["name"])
        if fam == "comment" or name.startswith("-"):
            continue
        if name in seen_sections:
            add(section["line"], "warning", f"[{name}] is defined twice (first on line {seen_sections[name]}).")
        seen_sections.setdefault(name, section["line"])
        if fam not in SCHEMA["sections"]:
            hint = difflib.get_close_matches(fam, SCHEMA["sections"], 1)
            add(section["line"], "warning", f"Unknown section [{name}]." + (f" Did you mean {hint[0]}?" if hint else ""))
            continue
        literal = allowed_keys(fam)[0]
        values = {}
        for key, value, line in section["entries"]:
            if key.startswith("@"):
                continue
            if key in values:
                add(line, "warning", f"{key} is set twice in [{name}]; only one value is used.")
            values[key] = value
            if fam != "template" and not is_known(fam, key):
                hint = difflib.get_close_matches(key, literal, 1, 0.7)
                add(line, "warning", f"'{key}' is not a known key in [{name}]."
                    + (f" Did you mean '{hint[0]}'?" if hint else ""))
                continue
            message = _check_type(key, value)
            if message:
                add(line, "error", message)
            _check_references(add, line, fam, name, key, value, names, None if is_template else ini_dir, root, known_units,
                              any(k in ("copyFrom", "@copyFromSection") for k, _, _ in section["entries"]) or inherits_file)

        copied = "@copyFromSection" in [k for k, _, _ in section["entries"]]
        if not (inherits_file or is_template or copied):
            needed = REQUIRED.get(name, [])
            if name == "attack" and values.get("canAttack", "").lower() == "false":
                needed = []
            for key in needed:
                if key not in values:
                    add(section["line"], "error" if name in ("core", "movement") else "warning",
                        f"[{name}] is missing '{key}'.")
            if fam == "turret" and values.get("canShoot", "").lower() != "false" and "projectile" not in values \
                    and "copyFrom" not in values:
                add(section["line"], "warning", f"[{name}] can shoot but has no 'projectile'.")
            if fam == "projectile" and "life" not in values:
                add(section["line"], "warning", f"[{name}] has no 'life'; set how long the shot exists.")

        if name == "graphics" and ini_dir and values.get("total_frames", "").isdigit():
            frames = int(values["total_frames"])
            size = png_size(resolve(root, ini_dir, values.get("image", ""))) if values.get("image") else None
            if frames > 1 and size and size[0] % frames:
                add(section["line"], "error", f"Image is {size[0]}px wide, which does not split into {frames} equal frames.")

    if not is_template and not inherits_file and str(path or "x.ini").endswith(".ini"):
        for required in ("core", "graphics", "movement"):
            if required not in names:
                add(1, "error", f"Missing the [{required}] section.")
    return [{"line": l, "level": lv, "message": m} for l, lv, m in sorted(problems, key=lambda p: p[0])]


def _check_references(add, line, fam, section, key, value, names, ini_dir, root, known_units, inherited):
    if not value or "${" in value or value.lower().startswith("if ") or value.upper() in ("IGNORE", "NONE"):
        return
    upper = value.upper()
    if key == "projectile" and fam in ("turret", "attachment"):
        target = re.split(r"[,*(\s]", value)[0]
        if target != "NONE" and f"projectile_{target}" not in names and not inherited:
            add(line, "error", f"[{section}] fires '{target}' but there is no [projectile_{target}].")
    if key == "attachedTo" and f"turret_{value}" not in names and not inherited:
        add(line, "error", f"attachedTo points to missing [turret_{value}].")
    for custom in re.findall(r"CUSTOM:([A-Za-z0-9_]+)", value):
        if f"effect_{custom}" not in names and not inherited:
            add(line, "warning", f"Effect CUSTOM:{custom} has no [effect_{custom}] in this file.")
    if re.match(r"(canBuild_.*_name|builtFrom_\d+_name)\Z", key if fam != "canBuild" else f"canBuild_x_{key}"):
        for unit in (u.strip().split("*")[0] for u in value.split(",")):
            if unit and unit not in known_units:
                add(line, "warning", f"'{unit}' is not a built-in unit or a unit in this mod.")
    if ini_dir is None:
        return
    if re.match(r"(image($|_wreak|_turret|_back|_shield|_shadow|_leg|_foot|_middle|_end)|beamImage|icon_build|icon_zoomed_out|thumbnail)", key) \
            and not re.match(r"image_(offset|draw|apply|floating)", key) and not key.endswith(("_frames", "Rate")):
        if upper in ("NONE", "AUTO", "AUTO_ANIMATED") or upper in BOOL_UPPER:
            return
        ref = value[7:] if upper.startswith("SHADOW:") else value
        if ref.upper().startswith("SHARED:"):
            if ref[7:] not in SCHEMA["sharedImages"]:
                add(line, "warning", f"'{ref[7:]}' is not a known shared game image.")
        elif not resolve(root, ini_dir, ref).is_file():
            add(line, "error", f"Image file not found: {ref}")
    if re.match(r"(shoot_sound$|soundOn|playSound|alsoPlaySound)", key):
        for item in value.split(","):
            item = item.strip().split(":")[0] if not item.strip().upper().startswith("ROOT:") else item.strip()
            if not item or item.upper() == "NONE":
                continue
            if item.lower().endswith((".wav", ".ogg")):
                if not resolve(root, ini_dir, item).is_file():
                    add(line, "error", f"Sound file not found: {item}")
            elif item not in SCHEMA["sounds"]:
                add(line, "warning", f"'{item}' is not a built-in sound. Use a .wav/.ogg file or a built-in name.")
    if key == "copyFrom" and fam == "core":
        for item in value.split(","):
            item = item.strip()
            if item and item.upper() != "IGNORE" and not item.upper().startswith("CORE:") and not resolve(root, ini_dir, item).is_file():
                add(line, "error", f"copyFrom file not found: {item}")


BOOL_UPPER = ("TRUE", "FALSE")


def unit_name(text):
    for section in parse(text)[0]:
        if section["name"] == "core":
            for key, value, _ in section["entries"]:
                if key == "name":
                    return value
    return None


def copy_targets(root, texts):
    """Files that other files copy from."""
    targets = set()
    for path, text in texts.items():
        for value in re.findall(r"^\s*@?copyFrom\w*\s*[:=](.+)$", text, re.M):
            for item in value.split(","):
                if item.strip():
                    targets.add(resolve(root, path.parent, item.strip()).resolve())
    return targets


def check_mod(root):
    """Validate a whole mod folder. Returns {relative path: [problems]}."""
    root = Path(root)
    report, owners, texts = {}, {}, {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            texts[path] = path.read_text(encoding="utf-8", errors="replace")
            name = unit_name(texts[path])
            if name and path.suffix.lower() == ".ini":
                owners.setdefault(name, []).append(path)
    partial = copy_targets(root, texts)
    info = root / "mod-info.txt"
    if not info.is_file():
        report["mod-info.txt"] = [{"line": 1, "level": "error", "message": "The mod needs a mod-info.txt in its top folder."}]
    elif not any(k == "title" for s in parse(info.read_text(encoding="utf-8", errors="replace"))[0]
                 for k, _, _ in s["entries"]):
        report["mod-info.txt"] = [{"line": 1, "level": "error", "message": "mod-info.txt needs a [mod] section with a title."}]
    for path, text in texts.items():
        found = check_text(text, path, root, owners, path.resolve() in partial)
        name = unit_name(text)
        if len(owners.get(name, [])) > 1:
            found.insert(0, {"line": 1, "level": "error", "message": f"Unit name '{name}' is used by more than one file."})
        if found:
            report[path.relative_to(root).as_posix()] = found
    return report
