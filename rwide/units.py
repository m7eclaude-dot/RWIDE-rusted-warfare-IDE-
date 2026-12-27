"""Unit wizard, projectile generator and balance numbers."""
import re
from pathlib import Path

from . import sfx, sprites, validator

TICKS_PER_SECOND = 60
SHOTS = {
    "shell":   {"sound": "cannon", "lines": {"life": 60, "speed": 5, "drawSize": 1}},
    "bullet":  {"sound": "gun", "lines": {"life": 45, "speed": 9, "drawSize": 1}},
    "missile": {"sound": "missile", "lines": {"life": 140, "speed": 3.2, "drawSize": 1, "trailEffect": "true"}},
    "plasma":  {"sound": "plasma", "lines": {"life": 80, "speed": 4, "drawSize": 1, "lightColor": "#66CCFF", "lightSize": 1}},
    "laser":   {"sound": "laser", "lines": {"life": 8, "instant": "true", "laserEffect": "true", "lightColor": "#FF4444"}},
    "flame":   {"sound": "plasma", "lines": {"life": 30, "speed": 3, "drawSize": 1, "flameWeapon": "true"}},
}
MOVE = {"tank": "LAND", "hover": "HOVER", "mech": "LAND", "ship": "WATER", "aircraft": "AIR",
        "building": "NONE", "turret": "NONE"}
ARCHETYPES = {
    "scout":     dict(kind="hover", hp=120, price=250, damage=12, delay=30, range=110, speed=2.0, shot="bullet", size=32),
    "tank":      dict(kind="tank", hp=320, price=500, damage=40, delay=75, range=140, speed=1.0, shot="shell", size=40),
    "artillery": dict(kind="tank", hp=180, price=1200, damage=90, delay=200, range=320, speed=.6, shot="missile", size=44, area=45),
    "mech":      dict(kind="mech", hp=600, price=1100, damage=55, delay=60, range=160, speed=.8, shot="plasma", size=48),
    "fighter":   dict(kind="aircraft", hp=150, price=700, damage=25, delay=40, range=150, speed=2.6, shot="missile", size=40),
    "destroyer": dict(kind="ship", hp=900, price=1800, damage=80, delay=90, range=230, speed=.9, shot="shell", size=64),
    "turret":    dict(kind="turret", hp=700, price=600, damage=35, delay=45, range=220, speed=0, shot="laser", size=40),
}
LIMITS = dict(hp=(1, 100000), price=(0, 100000), damage=(0, 20000), delay=(1, 3600),
              range=(30, 1500), speed=(0, 6), size=(16, 192), area=(0, 300), barrels=(1, 4), techLevel=(1, 3))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:40] or "unit"


def spec(data):
    """Clamp any (possibly AI-made) dict into a safe unit specification."""
    base = dict(ARCHETYPES.get(data.get("archetype"), ARCHETYPES["tank"]))
    base.update({k: v for k, v in data.items() if v not in (None, "")})
    out = {"name": slug(base.get("name", "my_unit"))}
    out["title"] = " ".join(str(base.get("title") or out["name"].replace("_", " ").title()).split())[:60]
    out["description"] = " ".join(str(base.get("description", "")).split())[:200]
    out["kind"] = base["kind"] if base["kind"] in sprites.KINDS else "tank"
    out["shot"] = base["shot"] if base["shot"] in SHOTS else "shell"
    out["style"] = base.get("style") if base.get("style") in sprites.STYLES else "military"
    for key, (low, high) in LIMITS.items():
        try:
            value = float(base.get(key, {"area": 0, "barrels": 1, "techLevel": 1}.get(key, low)))
        except (TypeError, ValueError):
            value = float(ARCHETYPES["tank"].get(key, low))
        if value != value:  # NaN
            value = low
        value = max(low, min(high, value))
        out[key] = round(value, 2) if key == "speed" else int(value)
    out["hitsAir"] = str(base.get("hitsAir", out["shot"] in ("missile", "laser"))).lower() == "true"
    out["seed"] = int(base.get("seed", sum(map(ord, out["name"]))) or 1)
    return out


def projectile_section(shot, damage, area=0, name="1", image=None):
    """Projectile generator: an INI block for one [projectile_x] section."""
    shot = shot if shot in SHOTS else "shell"
    lines = [f"[projectile_{name}]"]
    if area:
        lines += [f"areaDamage: {damage}", f"areaRadius: {area}"]
    else:
        lines += [f"directDamage: {damage}"]
    lines += [f"{k}: {v}" for k, v in SHOTS[shot]["lines"].items()]
    if image:
        lines.append(f"image: {image}")
    return "\n".join(lines) + "\n"


def build_ini(u, frames):
    move = MOVE[u["kind"]]
    armed = u["damage"] > 0
    flies = u["kind"] == "aircraft"
    radius = max(8, u["size"] // 3)
    text = [
        "[core]", f"name: {u['name']}", f"displayText: {u['title']}"]
    if u["description"]:
        text.append(f"displayDescription: {u['description']}")
    text += [
        "class: CustomUnitMetadata", f"price: {u['price']}", f"maxHp: {u['hp']}",
        f"mass: {max(100, u['hp'] * 8)}", f"radius: {radius}", f"techLevel: {u['techLevel']}",
        "buildSpeed: 8s"]
    if move == "NONE":
        text += ["isBuilding: true", "footprint: 0,0,0,0", "constructionFootprint: 0,0,0,0"]
    else:
        factory = {"AIR": "airFactory", "WATER": "seaFactory"}.get(move, "landFactory")
        text += [f"builtFrom_1_name: {factory}", "builtFrom_1_pos: 20"]
    text += ["", "[graphics]", f"total_frames: {frames}", f"image: {u['name']}.png",
             f"image_wreak: {u['name']}_wreck.png", "image_shadow: AUTO", "shadowOffsetX: 2", "shadowOffsetY: 2",
             "teamColoringMode: pureGreen"]
    if not flies:
        text.append(f"image_turret: {u['name']}_turret.png")
    if frames > 1:
        text += ["animation_moving_start: 0", f"animation_moving_end: {frames - 1}", "animation_moving_speed: 4"]
    text += ["", "[attack]", f"canAttack: {str(armed).lower()}",
             f"canAttackFlyingUnits: {str(u['hitsAir']).lower()}",
             "canAttackLandUnits: true", "canAttackUnderwaterUnits: false"]
    if armed:
        text += [f"maxAttackRange: {u['range']}", f"shootDelay: {u['delay']}", "turretSize: 14", "turretTurnSpeed: 4"]
        if flies:
            text.append("isFixedFiring: true")
        text += ["", "[turret_1]", "x: 0", "y: 0", "projectile: 1",
                 f"shoot_sound: {u['name']}_shoot.wav", "shoot_sound_vol: 0.4", ""]
        text.append(projectile_section(u["shot"], u["damage"], u["area"]).rstrip())
    text += ["", "[movement]", f"movementType: {move}"]
    if move != "NONE":
        text += [f"moveSpeed: {u['speed']}", "moveAccelerationSpeed: 0.07", "moveDecelerationSpeed: 0.17",
                 "maxTurnSpeed: 4", "turnAcceleration: 0.3"]
        if flies:
            text += ["targetHeight: 20"]
    return "\n".join(text) + "\n"


def create(root, data):
    """Write a complete, ready-to-play unit into <root>/units/<name>/."""
    u = spec(data)
    folder = Path(root) / "units" / u["name"]
    if (folder / f"{u['name']}.ini").exists() and not data.get("overwrite"):
        raise FileExistsError(f"A unit called {u['name']} already exists.")
    folder.mkdir(parents=True, exist_ok=True)
    art, frames = sprites.unit_set(u["kind"], u["size"], u["style"], u["seed"], u["barrels"])
    for suffix, canvas in art.items():
        (folder / f"{u['name']}{suffix}.png").write_bytes(canvas.png())
    if u["damage"] > 0:
        (folder / f"{u['name']}_shoot.wav").write_bytes(sfx.wav(SHOTS[u["shot"]]["sound"], u["seed"]))
    ini = folder / f"{u['name']}.ini"
    ini.write_text(build_ini(u, frames), encoding="utf-8")
    return ini.relative_to(root).as_posix(), u


def balance(root):
    """DPS and cost efficiency per unit, so overpowered units stand out."""
    rows = []
    for path in sorted(Path(root).rglob("*.ini")):
        sections = {s["name"]: dict((k, v) for k, v, _ in s["entries"])
                    for s in validator.parse(path.read_text(encoding="utf-8", errors="replace"))[0]}
        core = sections.get("core")
        if not core or "name" not in core:
            continue
        number = lambda source, key: float(m.group()) if (m := re.match(r"-?\d+(\.\d+)?", source.get(key, ""))) else 0.0

        def ticks(source, key):
            value = number(source, key)
            return value * TICKS_PER_SECOND if source.get(key, "").endswith("s") else value

        attack, dps = sections.get("attack", {}), 0.0
        for name, turret in sections.items():
            if not name.startswith("turret_") or turret.get("canShoot", "").lower() == "false":
                continue
            shot = sections.get("projectile_" + turret.get("projectile", ""), {})
            delay = ticks(turret, "delay") or ticks(attack, "shootDelay")
            if delay:
                dps += (number(shot, "directDamage") + number(shot, "areaDamage")) * TICKS_PER_SECOND / delay
        price, hp = number(core, "price"), number(core, "maxHp")
        rows.append({"name": core["name"], "file": path.relative_to(root).as_posix(), "price": price, "hp": hp,
                     "dps": round(dps, 1), "range": number(attack, "maxAttackRange"),
                     "value": round((hp * dps) ** .5 / price * 100, 1) if price else 0})
    typical = sorted(r["value"] for r in rows if r["value"])
    median = typical[len(typical) // 2] if typical else 0
    for row in rows:
        row["verdict"] = ("overpowered?" if len(typical) > 2 and row["value"] > median * 1.8 else
                          "weak?" if len(typical) > 2 and row["value"] and row["value"] < median * .55 else "")
    return rows
