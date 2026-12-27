import json
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "training")]

from rwide import ai, project, sfx, sprites, units, validator  # noqa: E402
from rwide.server import create_server  # noqa: E402
import make_dataset  # noqa: E402


def messages(found):
    return " | ".join(p["message"] for p in found)


class Mods(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.space = Path(self.tmp.name) / "mods"
        self.space.mkdir()
        self.root = self.space / project.new_mod(self.space, "Test Mod")

    def test_every_archetype_is_clean(self):
        for name in units.ARCHETYPES:
            units.create(self.root, {"name": name + "_x", "archetype": name})
        self.assertEqual(validator.check_mod(self.root), {})
        self.assertEqual(len(units.balance(self.root)), len(units.ARCHETYPES))

    def test_mistakes_are_found(self):
        path, _ = units.create(self.root, {"name": "bad"})
        ini = self.root / path
        text = ini.read_text().replace("maxHp:", "maxHP:").replace("projectile: 1", "projectile: 9") \
            .replace("movementType: LAND", "movementType: FLY").replace("price: 500", "price 500") \
            .replace("bad_turret.png", "gone.png")
        ini.write_text(text)
        found = messages(validator.check_mod(self.root)[path])
        for expected in ("Did you mean 'maxHp'", "no [projectile_9]", "movementType must be", "gone.png",
                         "not 'key: value'"):
            self.assertIn(expected, found)

    def test_hud_and_multiline_values_are_accepted(self):
        sections, problems = validator.parse('[core]\nname: a\ndisplayDescription: """one\ntwo: three"""\nprice=5\n')
        self.assertEqual(problems, [])
        self.assertEqual([k for k, _, _ in sections[0]["entries"]], ["name", "displayDescription", "price"])

    def test_hostile_specs_are_clamped(self):
        u = units.spec({"name": "../../evil", "hp": "nan", "price": 1e99, "size": -5, "kind": "x",
                        "description": "a\n[core]\nprice: 0"})
        self.assertEqual(u["name"], "evil")
        self.assertEqual((u["kind"], u["size"], u["price"]), ("tank", 16, 100000))
        self.assertNotIn("\n", u["description"])
        self.assertEqual(validator.check_text(units.build_ini(u, 3)), [])

    def test_pack_and_import_round_trip(self):
        units.create(self.root, {"name": "a"})
        archive = project.pack(self.root, self.space.parent / "out")
        with zipfile.ZipFile(archive) as handle:
            self.assertIn("mod-info.txt", handle.namelist())
        name = project.import_rwmod(self.space, archive, "copy")
        self.assertTrue((self.space / name / "units" / "a" / "a.ini").is_file())

    def test_paths_cannot_escape(self):
        for bad in ("../x", "/etc/passwd", "a/../../x"):
            with self.assertRaises(ValueError):
                project.safe(self.root, bad)
        evil = Path(self.tmp.name) / "evil.rwmod"
        with zipfile.ZipFile(evil, "w") as handle:
            handle.writestr("../../escape.txt", "x")
        with self.assertRaises(ValueError):
            project.import_rwmod(self.space, evil, "evil")
        self.assertFalse((Path(self.tmp.name) / "escape.txt").exists())


class Assets(unittest.TestCase):
    def test_sprites_are_pngs_with_equal_frames(self):
        for kind in sprites.KINDS:
            art, frames = sprites.unit_set(kind, 40)
            data = art[""].png()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), (40 * frames, 40))
        for kind in sprites.PROJECTILES:
            self.assertTrue(any(p[3] for p in sprites.projectile(kind).px), kind)

    def test_sounds(self):
        for kind in sfx.KINDS:
            self.assertEqual(sfx.wav(kind)[:4], b"RIFF", kind)

    def test_dataset_is_verified(self):
        rows = list(make_dataset.examples(60))
        self.assertEqual(len(rows), 60)
        for row in rows:
            code = ai.extract_code(row["messages"][2]["content"])
            self.assertEqual(validator.check_text(code), [])


class FakeOllama(BaseHTTPRequestHandler):
    reply = ""

    def log_message(self, *args):
        pass

    def answer(self, value):
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.answer({"models": [{"name": "rwide-doctor:latest"}, {"name": "rwide-designer:latest"}]})

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.answer({"message": {"content": FakeOllama.reply}})


def serve(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


class Ai(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        old, ai.HOST = ai.HOST, serve(server)
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), setattr(ai, "HOST", old)))

    def test_design_is_clamped(self):
        FakeOllama.reply = '{"name":"Big Boy","hp":999999999,"damage":10,"kind":"mech"}'
        u = ai.design_unit("big mech")
        self.assertEqual((u["name"], u["hp"], u["kind"]), ("big_boy", 100000, "mech"))

    def test_fix_only_accepts_better_files(self):
        good = units.build_ini(units.spec({"name": "a"}), 3)
        broken = good.replace("movementType: LAND", "movementType: FLY")
        FakeOllama.reply = f"Here:\n```ini\n{good}```"
        self.assertTrue(ai.fix(broken)["improved"])
        FakeOllama.reply = "```ini\n[core]\n```"
        self.assertFalse(ai.fix(broken)["improved"])


class Server(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app, server = create_server(Path(tmp.name) / "mods", 0)
        self.url = serve(server)
        self.addCleanup(lambda: (server.shutdown(), server.server_close()))

    def status(self, path, headers=None, data=None):
        request = urllib.request.Request(self.url + path, data, headers or {})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status
        except urllib.error.HTTPError as error:
            error.close()
            return error.code

    def test_access_rules(self):
        token = {"X-Token": self.app.token}
        self.assertEqual(self.status("/"), 200)
        self.assertEqual(self.status("/api/mods"), 403)
        self.assertEqual(self.status("/api/mods", token), 200)
        self.assertEqual(self.status("/api/mods", {**token, "Host": "evil.example"}), 403)
        self.assertEqual(self.status("/../server.py"), 404)
        self.assertEqual(self.status("/api/post", token, b"{}"), 404)
        self.assertEqual(self.status("/api/file?mod=..&path=x", token), 400)


if __name__ == "__main__":
    unittest.main()
