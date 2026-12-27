# RWIDE: Rusted Warfare IDE

Make `.rwmod` mods on your own computer: editor, mistake checker, generators and local AI helpers.
Unofficial fan tool. Needs no internet after setup, and no Python packages.

## Get it

**Windows, no Python:** download `RWIDE-Setup.exe` from the newest run in the **Actions** tab
(artifact `RWIDE-windows`) or from **Releases**, then run it. Windows may warn about an unsigned
program.

**From source** (Python 3.9+): download the code, then
`Setup.bat` / `python setup/setup_app.py` to install, or `RWIDE.bat` / `./rwide.sh` to just run it.

## What's inside

| Part | What it does |
| --- | --- |
| Editor | Highlighting, key autocomplete per section, key help, live problems list |
| Mistake checker | Misspelled keys, bad values, missing sections, images, sounds and projectiles |
| Unit wizard | One click: `.ini`, body, turret, wreck and firing sound |
| Sprite generator | Tank, hover, mech, ship, aircraft, building, turret; team-colour areas |
| Pixel editor | Pencil, fill, picker, mirror, undo |
| Projectile generator | Shot image plus its `[projectile_…]` code |
| SFX generator | Cannon, gun, laser, plasma, missile, explosion, UI sounds and more (`.wav`) |
| Balance table | Damage per second and value per credit, with outliers flagged |
| Import / export | Open and build `.rwmod` files |
| AI helpers | `rwide-coder`, `rwide-doctor` (fixes files), `rwide-designer` (designs units) |

Mods live in `~/RWIDE/mods`. To work straight in another folder:
`python -m rwide --workspace "path/to/your/mods"`. Check a mod from the terminal with
`python -m rwide --check path/to/mod`.

## The AI

The helpers run through [Ollama](https://ollama.com) on `qwen2.5-coder`. On an 8 GB laptop without a
GPU choose the **small** model (1.5B); expect replies to take from seconds to a few minutes.

Out of the box they are **not trained**: they are the base model given Rusted Warfare instructions and
an example. To keep files valid anyway, "Design with AI" only chooses the stats and RWIDE writes the
code, and "Fix with AI" is applied only if the checker finds fewer problems afterwards.

### Real training (optional)

Fine-tuning needs an NVIDIA GPU; a free Google Colab T4 is one way.

```
pip install unsloth
python training/make_dataset.py        # 1500 examples, each verified by the checker
python training/train_lora.py
ollama create rwide-coder -f training/out/Modelfile
```

The dataset only covers the unit types RWIDE generates, so it teaches clean basics and common fixes,
not every advanced feature.

## Limits

- The checker was compared against several published mods to remove false alarms, but it is not the
  game. Treat warnings as hints and always test in Rusted Warfare.
- Generated sprites and sounds are simple starting points.

## Development

`python -m unittest discover -s tests`
