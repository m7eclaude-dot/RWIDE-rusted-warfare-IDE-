"""Build a fine-tuning dataset from RWIDE's generator and checker.

Every example is verified: "write a unit" answers have zero problems, and
"fix this" inputs have at least one problem that the answer removes.

usage: python training/make_dataset.py [--count 1500]
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rwide import ai, units, validator  # noqa: E402

THEMES = ["iron", "sand", "frost", "shadow", "storm", "viper", "titan", "ember", "nova", "rust"]
STYLE_WORDS = {"military": "army green", "desert": "desert", "arctic": "arctic", "stealth": "stealth",
               "steel": "steel", "alien": "alien"}


def random_unit(rng):
    archetype = rng.choice(list(units.ARCHETYPES))
    base = dict(units.ARCHETYPES[archetype])
    for key in ("hp", "price", "damage", "delay", "range"):
        base[key] = max(1, round(base[key] * rng.uniform(.6, 1.6) / 5) * 5)
    style = rng.choice(list(STYLE_WORDS))
    name = f"{rng.choice(THEMES)}_{archetype}_{rng.randint(1, 99)}"
    return archetype, units.spec({**base, "name": name, "style": style})


def request(rng, archetype, u):
    return rng.choice([
        f"Make a {STYLE_WORDS[u['style']]} {archetype} called {u['title']} with {u['hp']} HP, {u['damage']} damage, "
        f"cost {u['price']}, range {u['range']} and reload {u['delay']} ticks.",
        f"Write the ini for {u['name']}: a {archetype}, price {u['price']}, maxHp {u['hp']}, damage {u['damage']}, "
        f"shootDelay {u['delay']}, range {u['range']}.",
    ])


def break_ini(rng, text):
    lines = text.splitlines()
    keyed = [i for i, l in enumerate(lines) if ":" in l]
    how = rng.choice(["typo", "drop", "bool", "number", "projectile", "movement"])
    if how == "typo":
        i = rng.choice(keyed)
        key, rest = lines[i].split(":", 1)
        if len(key) > 3:
            j = rng.randrange(1, len(key) - 1)
            lines[i] = key[:j] + key[j + 1:] + ":" + rest
    elif how == "drop":
        must = [i for i in keyed if lines[i].split(":")[0] in ("maxHp", "price", "mass", "radius", "movementType")]
        del lines[rng.choice(must)]
    elif how in ("bool", "number", "movement", "projectile"):
        wanted = {"bool": ("canAttack", "canAttackLandUnits"), "number": ("maxHp", "price"),
                  "movement": ("movementType",), "projectile": ("projectile",)}[how]
        found = [i for i in keyed if lines[i].split(":")[0] in wanted]
        if found:
            i = rng.choice(found)
            bad = {"bool": "yes", "number": "lots", "movement": "FLY", "projectile": "missing_shot"}[how]
            lines[i] = lines[i].split(":")[0] + ": " + bad
    return "\n".join(lines) + "\n"


def examples(count, seed=7):
    rng = random.Random(seed)
    made = 0
    while made < count:
        archetype, u = random_unit(rng)
        good = units.build_ini(u, {"tank": 3, "mech": 4}.get(u["kind"], 1))
        if validator.check_text(good):
            raise SystemExit(f"Generator produced a bad unit: {validator.check_text(good)}")
        if rng.random() < .6:
            role, user, answer = "rwide-coder", request(rng, archetype, u), f"```ini\n{good}```"
        else:
            broken = break_ini(rng, good)
            found = validator.check_text(broken)
            if not found:
                continue
            listed = "\n".join(f"line {p['line']}: {p['message']}" for p in found)
            role, answer = "rwide-doctor", f"```ini\n{good}```"
            user = f"Problems:\n{listed}\n\nFile:\n```ini\n{broken}\n```"
        made += 1
        yield {"messages": [{"role": "system", "content": ai.system_prompt(role)},
                            {"role": "user", "content": user}, {"role": "assistant", "content": answer}]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1500)
    args = parser.parse_args()
    target = Path(__file__).parent / "rwide_dataset.jsonl"
    with open(target, "w", encoding="utf-8") as handle:
        for row in examples(args.count):
            handle.write(json.dumps(row) + "\n")
    print(f"Wrote {args.count} examples to {target}")
