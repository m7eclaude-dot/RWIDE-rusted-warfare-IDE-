"""Local web server for the RWIDE interface. Listens on 127.0.0.1 only."""
import base64
import json
import secrets
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__, ai, project, sfx, sprites, units, validator

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
MAX_BODY = 200 * 1024 * 1024


def b64(data):
    return base64.b64encode(data).decode()


class App:
    def __init__(self, workspace):
        self.workspace = Path(workspace).expanduser().resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(24)

    def mod(self, name):
        root = project.safe(self.workspace, name)
        if root == self.workspace or not root.is_dir():
            raise ValueError("Pick or create a mod first.")
        return root

    # Each handler takes (query, body) and returns a JSON-able object.
    def get_mods(self, q, body):
        mods = sorted(p.name for p in self.workspace.iterdir() if p.is_dir() and not p.name.startswith("."))
        return {"mods": mods, "workspace": str(self.workspace), "version": __version__}

    def post_mods(self, q, body):
        return {"mod": project.new_mod(self.workspace, body.get("title", ""))}

    def get_tree(self, q, body):
        root = self.mod(q["mod"])
        return {"files": sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())}

    def get_file(self, q, body):
        return {"data": b64(project.safe(self.mod(q["mod"]), q["path"]).read_bytes())}

    def post_file(self, q, body):
        path = project.safe(self.mod(body["mod"]), body["path"])
        if body.get("new") and path.exists():
            raise FileExistsError("That file already exists.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(body["data"]))
        return {"ok": True}

    def post_delete(self, q, body):
        root = self.mod(body["mod"])
        path = project.safe(root, body["path"])
        if not path.is_file():
            raise ValueError("Only single files can be deleted here.")
        path.unlink()
        return {"ok": True}

    def post_check(self, q, body):
        root = self.mod(body["mod"])
        report = validator.check_mod(root)
        if body.get("path") and body.get("text") is not None:
            path = project.safe(root, body["path"])
            if path.suffix in validator.TEXT_SUFFIXES:
                names = [validator.unit_name(p.read_text(encoding="utf-8", errors="replace")) for p in root.rglob("*.ini")]
                texts = {p: p.read_text(encoding="utf-8", errors="replace") for p in root.rglob("*")
                         if p.is_file() and p.suffix in validator.TEXT_SUFFIXES}
                partial = path.resolve() in validator.copy_targets(root, texts)
                report[body["path"]] = validator.check_text(body["text"], path, root, names, partial)
        return {"report": report}

    def get_schema(self, q, body):
        return validator.SCHEMA

    def get_options(self, q, body):
        return {"kinds": sprites.KINDS, "styles": list(sprites.STYLES), "shots": list(units.SHOTS),
                "projectiles": sprites.PROJECTILES, "sounds": sfx.KINDS, "archetypes": units.ARCHETYPES}

    def post_sprite(self, q, body):
        art, frames = sprites.unit_set(body.get("kind", "tank"), body.get("size", 40), body.get("style"),
                                       int(body.get("seed", 1)), body.get("barrels", 1))
        return {"frames": frames, "images": {k: b64(c.png()) for k, c in art.items()}}

    def post_projectile(self, q, body):
        colour = bytes.fromhex(str(body.get("colour", "#ffbe3c")).lstrip("#"))
        image = sprites.projectile(body.get("kind", "shell"), body.get("size", 16), tuple(colour))
        shot = body.get("shot", "shell")
        name = units.slug(body.get("name", "custom"))
        return {"image": b64(image.png()), "name": name, "ini": units.projectile_section(
            shot, int(body.get("damage", 30)), int(body.get("area", 0)), name, f"{name}.png")}

    def post_sfx(self, q, body):
        return {"data": b64(sfx.wav(body.get("kind", "cannon"), int(body.get("seed", 1)),
                                    body.get("pitch", 1), body.get("length", 1)))}

    def post_unit(self, q, body):
        path, unit = units.create(self.mod(body["mod"]), body["spec"])
        return {"path": path, "spec": unit}

    def get_balance(self, q, body):
        return {"units": units.balance(self.mod(q["mod"]))}

    def post_pack(self, q, body):
        root = self.mod(body["mod"])
        errors = sum(p["level"] == "error" for found in validator.check_mod(root).values() for p in found)
        target = project.pack(root, self.workspace.parent / "exports")
        return {"path": str(target), "errors": errors}

    def post_import(self, q, body):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "mod.rwmod"
            archive.write_bytes(base64.b64decode(body["data"]))
            return {"mod": project.import_rwmod(self.workspace, archive, body.get("name", "imported"))}

    def get_ai(self, q, body):
        return {**ai.status(), "base": ai.BASE_MODELS, "roles": list(ai.ROLES)}

    def post_chat(self, q, body):
        messages = [{"role": m["role"], "content": str(m["content"])} for m in body["messages"][-12:]
                    if m.get("role") in ("user", "assistant")]
        return {"reply": ai.chat(messages, body.get("role"), body.get("model") or None)}

    def post_design(self, q, body):
        return {"spec": ai.design_unit(str(body["idea"]), body.get("model") or None)}

    def post_fix(self, q, body):
        root = self.mod(body["mod"])
        return ai.fix(body["text"], project.safe(root, body["path"]), root, body.get("model") or None)

    def post_vscode_connect(self, q, body):
        ws = body.get("workspace", "")
        # Simple validation - just acknowledge the connection request
        return {"ok": True, "addr": f"127.0.0.1:8765?token={self.app.token}"}


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, content, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' data:; media-src data:; style-src 'self' 'unsafe-inline'")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def reply(self, status, value):
            self.send(status, json.dumps(value).encode(), "application/json")

        def handle_request(self, method):
            # Host check stops DNS rebinding; the token stops other websites from calling the API.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host not in ("127.0.0.1", "localhost"):
                return self.reply(403, {"error": "Forbidden"})
            url = urlsplit(self.path)
            if not url.path.startswith("/api/"):
                name = "index.html" if url.path == "/" else url.path.lstrip("/")
                path = STATIC / name
                if method != "get" or path.parent != STATIC or not path.is_file():
                    return self.reply(404, {"error": "Not found"})
                return self.send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"))
            if not secrets.compare_digest(self.headers.get("X-Token", ""), app.token):
                return self.reply(403, {"error": "Open RWIDE using the link it printed."})
            handler = getattr(app, f"{method}_{url.path[5:]}", None)
            if handler is None:
                return self.reply(404, {"error": "Not found"})
            try:
                body = {}
                if method == "post":
                    length = int(self.headers.get("Content-Length", 0))
                    if not 0 <= length <= MAX_BODY:
                        raise ValueError("Request too large.")
                    body = json.loads(self.rfile.read(length) or b"{}")
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                self.reply(200, handler(query, body))
            except Exception as error:  # report every failure to the UI
                message = f"Missing field {error}" if isinstance(error, KeyError) else str(error)
                self.reply(400, {"error": message})

        def do_GET(self):
            self.handle_request("get")

        def do_POST(self):
            self.handle_request("post")

    return Handler


def create_server(workspace, port=8765):
    app = App(workspace)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    return app, server
