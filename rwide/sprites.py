"""Procedural top-down unit art. Units face up; team colour areas are pure green."""
import random

from .pngio import Canvas

KINDS = ["tank", "hover", "mech", "ship", "aircraft", "building", "turret"]
STYLES = {
    "military": (104, 110, 90), "desert": (176, 148, 98), "arctic": (184, 196, 208),
    "stealth": (68, 72, 84), "steel": (128, 134, 142), "alien": (112, 80, 140),
}
DARK, METAL = (38, 40, 44, 255), (90, 94, 102, 255)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3]) + (255,)


def team(level):
    return (0, level, 0, 255)


def _hull(c, pts, base):
    """Mirrored polygon given as right-half points relative to centre, with a lit left side."""
    cx, cy = c.w / 2, c.h / 2
    right = [(cx + x * c.w, cy + y * c.h) for x, y in pts]
    left = [(cx - x * c.w, cy + y * c.h) for x, y in reversed(pts)]
    c.poly(right + left, shade(base, .85))
    c.poly([(cx, right[0][1])] + left + [(cx, left[0][1])], shade(base, 1.12))


def _details(c, rng, base, count, spread):
    cx, cy = c.w // 2, c.h // 2
    for _ in range(count):
        dx = rng.randint(2, max(2, int(c.w * spread)))
        dy = rng.randint(-int(c.h * spread), int(c.h * spread))
        w, h = rng.randint(1, max(1, c.w // 12)), rng.randint(1, max(1, c.h // 10))
        colour = rng.choice([shade(base, .6), shade(base, 1.3), METAL])
        for x in (cx + dx - w, cx - dx):
            if c.get(x, cy + dy)[3]:
                c.rect(x, cy + dy, x + w, cy + dy + h, colour)


def body(kind, size, base, seed, frame=0):
    rng = random.Random(seed)
    c = Canvas(size, size)
    cx, cy, s = size / 2, size / 2, size
    if kind == "tank":
        for side in (-1, 1):
            x0 = cx + side * s * .30 - s * .09
            c.rect(x0, s * .10, x0 + s * .18, s * .90, DARK)
            step = max(3, s // 10)
            for y in range(int(s * .10) + (frame * step // 3) % step, int(s * .90), step):
                c.rect(x0, y, x0 + s * .18, y + 1, METAL)
        _hull(c, [(.14, -.36), (.24, -.22), (.24, .30), (.17, .38)], base)
        c.rect(cx - s * .08, cy + s * .2, cx + s * .08, cy + s * .32, team(200))
    elif kind == "hover":
        c.ellipse(cx, cy, s * .36, s * .42, DARK)
        _hull(c, [(.12, -.40), (.28, -.14), (.28, .24), (.16, .38)], base)
        for side in (-1, 1):
            c.ellipse(cx + side * s * .2, cy + s * .24, s * .08, s * .08, METAL)
            c.ellipse(cx + side * s * .2, cy + s * .24, s * .04, s * .04, team(220))
    elif kind == "mech":
        swing = (0, s * .07, 0, -s * .07)[frame % 4]
        for side in (-1, 1):
            x = cx + side * s * .26
            c.rect(x - s * .08, cy - s * .22 + side * swing, x + s * .08, cy + s * .24 + side * swing, DARK)
        _hull(c, [(.10, -.24), (.22, -.10), (.20, .18), (.10, .24)], base)
        c.ellipse(cx, cy - s * .05, s * .09, s * .07, team(220))
    elif kind == "ship":
        _hull(c, [(.0, -.47), (.17, -.22), (.21, .10), (.18, .42), (.10, .46)], base)
        c.rect(cx - s * .09, cy, cx + s * .09, cy + s * .22, shade(base, 1.25))
        c.rect(cx - s * .09, cy + s * .26, cx + s * .09, cy + s * .34, team(200))
    elif kind == "aircraft":
        _hull(c, [(.05, -.44), (.09, -.10), (.46, .14), (.45, .24), (.10, .18), (.09, .34), (.20, .42), (.05, .42)], base)
        c.ellipse(cx, cy - s * .22, s * .045, s * .10, (120, 200, 235, 255))
        for side in (-1, 1):
            c.rect(cx + side * s * .34 - s * .04, cy + s * .10, cx + side * s * .34 + s * .04, cy + s * .18, team(210))
    elif kind == "building":
        c.rect(s * .08, s * .08, s * .92, s * .92, shade(base, .7))
        c.rect(s * .12, s * .12, s * .88, s * .88, shade(base, 1.0))
        c.rect(s * .24, s * .24, s * .76, s * .76, shade(base, 1.18))
        for x in (s * .14, s * .76):
            for y in (s * .14, s * .76):
                c.rect(x, y, x + s * .10, y + s * .10, team(200))
    else:  # turret base
        c.ellipse(cx, cy, s * .42, s * .42, shade(base, .7))
        c.ellipse(cx, cy, s * .34, s * .34, shade(base, 1.0))
        c.ellipse(cx, cy, s * .24, s * .24, team(150))
    _details(c, rng, base, 4 + s // 16, .22)
    c.outline()
    return c


def turret(size, base, seed, barrels=1):
    """Turret centred in the image so it rotates around its middle."""
    rng = random.Random(seed + 1)
    c = Canvas(size, size)
    cx, cy, s = size / 2, size / 2, size
    width = max(1.5, s * .07)
    for i in range(barrels):
        x = cx + (i - (barrels - 1) / 2) * width * 1.9
        c.rect(x - width / 2, s * .04, x + width / 2 + .5, cy, METAL)
        c.rect(x - width * .8, s * .04, x + width * .8, s * .11, DARK)
    r = s * rng.uniform(.19, .23)
    c.ellipse(cx, cy, r, r * 1.1, shade(base, 1.2))
    c.ellipse(cx, cy + r * .2, r * .5, r * .5, team(230))
    c.outline()
    return c


def wreck(sprite, seed):
    rng = random.Random(seed + 2)
    c = Canvas(sprite.w, sprite.h)
    for y in range(c.h):
        for x in range(c.w):
            r, g, b, a = sprite.get(x, y)
            if a:
                v = int((r + g + b) / 3 * .35) + rng.randint(-8, 8)
                c.put(x, y, (max(0, v), max(0, v - 2), max(0, v - 4), a))
    for _ in range(c.w // 4):
        x, y = rng.randrange(c.w), rng.randrange(c.h)
        if c.get(x, y)[3]:
            r = rng.randint(1, max(1, c.w // 14))
            c.ellipse(x, y, r, r, (14, 12, 10, 255))
    return c


def unit_set(kind="tank", size=40, style="military", seed=1, barrels=1, frames=None):
    """Return {suffix: Canvas} and the frame count. The body is a horizontal strip when animated."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    size, base = max(16, min(192, int(size))), STYLES.get(style, STYLES["military"])
    barrels = max(1, min(4, int(barrels)))
    frames = frames or {"tank": 3, "mech": 4}.get(kind, 1)
    sheet = Canvas(size * frames, size)
    for i in range(frames):
        sheet.paste(body(kind, size, base, seed, i), size * i, 0)
    out = {"": sheet, "_wreck": wreck(body(kind, size, base, seed), seed)}
    if kind != "aircraft":
        out["_turret"] = turret(size, base, seed, barrels)
    return out, frames


PROJECTILES = ["shell", "missile", "plasma", "laser", "flame", "bullet"]


def projectile(kind="shell", size=16, colour=(255, 190, 60)):
    size = max(8, min(96, int(size)))
    c = Canvas(size, size)
    cx, cy, s = size / 2, size / 2, size
    colour = tuple(colour[:3])
    if kind == "missile":
        c.rect(cx - s * .1, s * .2, cx + s * .1, s * .75, (190, 195, 205, 255))
        c.poly([(cx, s * .02), (cx + s * .1, s * .22), (cx - s * .1, s * .22)], colour + (255,))
        c.poly([(cx, s * .55), (cx + s * .25, s * .8), (cx - s * .25, s * .8)], METAL)
        c.ellipse(cx, s * .88, s * .08, s * .11, (255, 170, 40, 230))
        c.outline()
    elif kind in ("plasma", "flame"):
        for i in range(6, 0, -1):
            f = i / 6
            tint = tuple(int(v + (255 - v) * (1 - f) ** 1.5) for v in colour)
            c.ellipse(cx, cy, s * .45 * f, s * .45 * f, tint + (int(255 * (1 - f * .75)),))
    elif kind == "laser":
        for w, a in ((.28, 70), (.16, 160), (.06, 255)):
            tint = colour if a < 255 else (255, 255, 255)
            c.rect(cx - s * w, 0, cx + s * w, s, tint + (a,))
    elif kind == "bullet":
        c.ellipse(cx, cy, s * .08, s * .30, colour + (255,))
    else:
        c.ellipse(cx, cy, s * .18, s * .34, colour + (255,))
        c.ellipse(cx, cy - s * .08, s * .08, s * .14, (255, 250, 220, 255))
        c.outline()
    return c
