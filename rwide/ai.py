"""Local AI through Ollama: three RWIDE roles built on one small coding model."""
import json
import os
import urllib.error
import urllib.request

from . import units, validator

HOST = os.environ.get("RWIDE_OLLAMA", "http://127.0.0.1:11434")
BASE_MODELS = {"small": "qwen2.5-coder:1.5b", "medium": "qwen2.5-coder:3b", "large": "qwen2.5-coder:7b"}

EXAMPLE = units.build_ini(units.spec({"name": "example_tank", "archetype": "tank"}), 3)
RULES = f"""You work on Rusted Warfare mods. Units are .ini files with 'key: value' lines.
Sections: [core] [graphics] [attack] [turret_NAME] [projectile_NAME] [movement] [ai] [action_NAME] [effect_NAME].
Rules:
- Keys are case sensitive. Never invent a key. If unsure whether a key exists, say so.
- A turret's 'projectile: X' needs a matching [projectile_X] section.
- movementType is one of {', '.join(validator.MOVEMENT)}.
- Comments are whole lines starting with #. Never put a comment after a value.
- [graphics] image_wreak is spelled 'wreak'.

A working example unit:
{EXAMPLE}"""

ROLES = {
    "rwide-coder": "You write and explain mod code. Answer with short explanations and complete code blocks.",
    "rwide-doctor": "You fix broken unit files. Change only what is needed to fix the listed problems, "
                    "keep everything else, and answer with the whole corrected file in one code block.",
    "rwide-designer": "You design units: roles, stats, costs, counters and balance. Be concrete with numbers.",
}


def system_prompt(role):
    return ROLES[role] + "\n\n" + RULES


def modelfile(role, base):
    return (f'FROM {base}\nPARAMETER temperature 0.2\nPARAMETER num_ctx 4096\n'
            f'SYSTEM """{system_prompt(role)}"""\n')


def _request(path, payload=None, timeout=900):
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(HOST + path, data, {"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Ollama said: {error.read().decode(errors='replace')[:300]}") from None
    except (urllib.error.URLError, OSError):
        raise RuntimeError("Ollama is not running. Start the Ollama app, or run the RWIDE setup.") from None


def status():
    try:
        with _request("/api/tags", timeout=3) as response:
            names = [m["name"] for m in json.load(response).get("models", [])]
    except RuntimeError as error:
        return {"running": False, "models": [], "message": str(error)}
    return {"running": True, "models": names}


def pick_model(role):
    models = status()["models"]
    for candidate in (role, role + ":latest", *BASE_MODELS.values()):
        if candidate in models:
            return candidate
    raise RuntimeError("No model found. Run the RWIDE setup, or: ollama pull " + BASE_MODELS["medium"])


def chat(messages, role="rwide-coder", model=None, schema=None):
    """Return the assistant's reply as text."""
    role = role if role in ROLES else "rwide-coder"
    model = model or pick_model(role)
    if not model.startswith("rwide-"):  # plain base model: send the role ourselves
        messages = [{"role": "system", "content": system_prompt(role)}] + messages
    payload = {"model": model, "messages": messages, "stream": False,
               "options": {"temperature": 0.2, "num_ctx": 4096}}
    if schema:
        payload["format"] = schema
    with _request("/api/chat", payload) as response:
        return json.load(response)["message"]["content"]


def spec_schema():
    number = {"type": "number"}
    props = {"name": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"},
             "kind": {"enum": list(units.sprites.KINDS)}, "shot": {"enum": list(units.SHOTS)},
             "style": {"enum": list(units.sprites.STYLES)}, "hitsAir": {"type": "boolean"}}
    props.update({k: number for k in units.LIMITS})
    return {"type": "object", "properties": props,
            "required": ["name", "kind", "shot", "hp", "price", "damage", "delay", "range", "speed"]}


def design_unit(idea, model=None):
    """Ask the AI for stats only; RWIDE writes the files, so the result always loads."""
    guide = "; ".join(f"{n}: " + ", ".join(f"{k}={v}" for k, v in a.items()) for n, a in units.ARCHETYPES.items())
    reply = chat([{"role": "user", "content":
                   f"Design one unit for this idea: {idea}\nReference stats ({units.TICKS_PER_SECOND} delay "
                   f"ticks = 1 second): {guide}\nReply with JSON only."}],
                 "rwide-designer", model, spec_schema())
    try:
        data = json.loads(reply)
    except json.JSONDecodeError:
        raise RuntimeError("The model did not return a unit. Try again or use a bigger model.") from None
    if not isinstance(data, dict):
        raise RuntimeError("The model did not return a unit. Try again.")
    return units.spec(data)


def extract_code(reply):
    parts = reply.split("```")
    if len(parts) < 3:
        return reply.strip() + "\n"
    block = max(parts[1::2], key=len)
    first, _, rest = block.partition("\n")
    return (rest if first.strip().lower() in ("", "ini", "text", "conf") else block).strip() + "\n"


def fix(text, path=None, root=None, model=None):
    """Ask the doctor to repair a file; accept it only if the checker finds fewer problems."""
    before = validator.check_text(text, path, root)
    if not before:
        return {"text": text, "before": 0, "after": 0, "improved": False}
    listed = "\n".join(f"line {p['line']}: {p['message']}" for p in before[:25])
    fixed = extract_code(chat([{"role": "user", "content": f"Problems:\n{listed}\n\nFile:\n```ini\n{text}\n```"}],
                              "rwide-doctor", model))
    after = validator.check_text(fixed, path, root)
    weigh = lambda found: sum(10 if p["level"] == "error" else 1 for p in found)
    kept = len(fixed.splitlines()) >= len(text.splitlines()) * .7
    return {"text": fixed, "before": len(before), "after": len(after),
            "improved": kept and weigh(after) < weigh(before)}
