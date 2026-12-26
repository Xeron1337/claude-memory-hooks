"""Tests for the two command-line tools and the installer. Invented data, temporary folders."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Base(unittest.TestCase):
    """A temporary folder that is also HOME."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = os.path.realpath(t.name)

    def write(self, name, text):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_py(self, script, *args):
        p = subprocess.run([sys.executable, os.path.join(ROOT, script)] + list(args), cwd=self.dir,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           env=dict(os.environ, HOME=self.dir, USERPROFILE=self.dir, PYTHONIOENCODING="utf-8"))
        return p.returncode, p.stdout.decode("utf-8")


class PriorArt(Base):
    """"Nothing" is only said about places that were read."""

    def test_build(self):
        self.write("kit/voice_router.py", '"""Send voice notes to the right folder."""\n')
        self.write("kit/skills/photo-sorter/SKILL.md", "Sort pictures by trip.\n")
        kit = os.path.join(self.dir, "kit")
        code, out = self.run_py("tools/prior_art.py", "build", "--in", kit, "voice", "router")
        self.assertEqual(code, 3)
        self.assertIn("voice_router.py", out)
        self.assertEqual(self.run_py("tools/prior_art.py", "build", "--in", kit, "photo", "sorter")[0], 3)
        self.assertEqual(self.run_py("tools/prior_art.py", "build", "--in", kit, "invoice", "printer")[0], 0)

    def test_missing_place_is_not_a_clean_answer(self):
        code, out = self.run_py("tools/prior_art.py", "build", "--in", os.path.join(self.dir, "nope"), "voice", "router")
        self.assertEqual(code, 2)
        self.assertIn("NOT PROVEN", out)

    def test_class(self):
        rows = ["- 2024-01-%02d status open, item %d" % (i, i) for i in range(1, 25)]
        j = self.write("journal.md", "\n".join(rows + ["- 2024-02-01 status open, exit code zero but mail not delivered"]))
        code, out = self.run_py("tools/prior_art.py", "class", "--journal", j, "job exit zero, nothing delivered")
        self.assertEqual(code, 3)
        self.assertIn("line 25", out)
        # "status open" stands in every row: the template of the journal is not a match
        self.assertEqual(self.run_py("tools/prior_art.py", "class", "--journal", j, "status open purple giraffe")[0], 0)


class SurfaceSweep(Base):
    """"Absent" needs every place."""

    def sweep(self, *args, **cfg):
        c = self.write("cfg.json", json.dumps({"notes": cfg}))
        return self.run_py("tools/surface_sweep.py", "--config", c, *args)

    def test_found_absent_unproven(self):
        self.write("a/index.md", "nothing here")
        self.write("b/old.md", "the Lisbon Recipe is here")
        places = [["index", os.path.join(self.dir, "a", "index.md")], ["archive", os.path.join(self.dir, "b")]]
        self.assertEqual(self.sweep("notes", "lisbon recipe", places=places)[0], 0)
        self.assertEqual(self.sweep("notes", "zebra", places=places)[0], 1)
        self.assertEqual(self.sweep("notes", "zebra", places=places + [["gone", os.path.join(self.dir, "x")]])[0], 2)

    def test_live_source_must_be_asked(self):
        self.write("a/index.md", "x")
        cfg = dict(places=[["index", os.path.join(self.dir, "a")]], live=[["cloud", "search there"]])
        self.assertEqual(self.sweep("notes", "zebra", **cfg)[0], 2)
        self.assertEqual(self.sweep("--asked", "cloud=", "notes", "zebra", **cfg)[0], 2)
        self.assertEqual(self.sweep("--asked", "cloud=0 hits", "notes", "zebra", **cfg)[0], 1)

    def test_backup_copy_is_not_a_find(self):
        self.write("a/index.md.bak", "zebra")
        self.assertEqual(self.sweep("notes", "zebra", places=[["index", os.path.join(self.dir, "a")]])[0], 1)

    def test_bad_config(self):
        self.assertEqual(self.sweep("notes", "zebra", place=[])[0], 2)


class Install(Base):
    """Each hook goes in and out alone; other people's hooks stay."""

    def setUp(self):
        super().setUp()
        self.original = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine.sh"}]}]}}
        self.path = self.write("settings.json", json.dumps(self.original))

    def go(self, *args):
        return self.run_py("install.py", *(args + ("--settings", self.path)))

    def load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_dry_run_writes_nothing(self):
        self.assertEqual(self.go("add", "memory_recall")[0], 0)
        self.assertEqual(self.load(), self.original)

    def test_every_hook_round_trip(self):
        names = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "hooks")) if f.endswith(".py"))
        self.assertEqual(self.go("add", "--apply", *names)[0], 0)
        self.assertEqual(self.go("list")[1].count("installed"), len(names))
        for n in names:
            self.assertIn("%s.py" % n, json.dumps(self.load()))
            self.go("remove", "--apply", n)
        self.assertEqual(self.load(), self.original)

    def test_adding_twice_runs_once(self):
        self.go("add", "--apply", "ask_recall_gate")
        once = self.load()
        self.go("add", "--apply", "ask_recall_gate")
        self.assertEqual(self.load(), once)

    def test_backup_and_broken_file(self):
        self.go("add", "--apply", "memory_recall")
        backups = [f for f in os.listdir(self.dir) if ".bak-" in f]
        self.assertEqual(len(backups), 1)
        self.write("settings.json", "{broken")
        self.assertEqual(self.go("add", "--apply", "memory_recall")[0], 2)

    def test_no_settings_yet(self):
        os.remove(self.path)
        self.assertEqual(self.go("add", "--apply", "session_resume")[0], 0)
        self.go("remove", "--apply", "session_resume")
        self.assertEqual(self.load(), {})

    def test_installed_command_really_runs(self):
        self.go("add", "--apply", "memory_index_check")
        cmd = self.load()["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        self.assertEqual(subprocess.run(cmd, shell=True, input=b"{}", cwd=self.dir).returncode, 0)


if __name__ == "__main__":
    unittest.main()
