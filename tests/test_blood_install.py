"""Opt-in Blood Hermes plugin install, backup, upgrade and rollback."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401  (loads the package as ``cortex``)

from cortex.store import CortexStore

INSTALLER = ROOT / "scripts" / "install.sh"
BLOOD_INSTALLER = ROOT / "scripts" / "install_blood_hermes.sh"
PLUGIN_FILES = {"__init__.py", "plugin.yaml", "hermes_bridge.py", "blood.json"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _make_v34(path: Path, *memories: str) -> Path:
    store = CortexStore(str(path))
    try:
        for content in memories:
            store.add_memory(
                content,
                source_type="benchmark",
                source_category="TOOL_VERIFIED",
                approval_state="operator_approved",
                storage_policy="explicit",
            )
    finally:
        store.close()
    path.chmod(0o600)
    return path


def _memory_contents(path: Path) -> list[str]:
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return [row[0] for row in con.execute("SELECT content FROM memories ORDER BY content")]
    finally:
        con.close()


def _tree_state(root: Path) -> dict[str, tuple[int, bytes | None]]:
    state: dict[str, tuple[int, bytes | None]] = {}
    for path in sorted(root.rglob("*")):
        rel = str(path.relative_to(root))
        mode = path.stat().st_mode & 0o777
        state[rel] = (mode, path.read_bytes() if path.is_file() else None)
    return state


class BloodInstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name).resolve()
        self.root.chmod(0o700)
        self.profile = self.root / "profile"
        self.profile.mkdir(mode=0o700)
        self.config = self.profile / "config.yaml"
        self.config.write_text(
            "# operator comment\nmemory:\n  provider: builtin\nplugins:\n  cortex:\n    enabled: false\n",
            encoding="utf-8",
        )
        self.config.chmod(0o600)
        self.db = _make_v34(self.root / "stay.db")
        self.binary = self.root / "cortex-bin"
        self.binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.binary.chmod(0o755)
        self.env = {
            **os.environ,
            "HOME": str(self.root / "isolated-home"),
            "HERMES_HOME": "",
            "CLAUDECODE": "1",
        }

    def test_semantic_requires_both_paths(self):
        for name in ("tokenizer.json", "model_optimized.onnx", "libort.so"):
            (self.root / name).touch()
        args = self.install_args("--model-dir", str(self.root))
        self.assertNotEqual(self.run_dispatched(*args).returncode, 0)
        result = self.run_dispatched(*args, "--ort-lib", str(self.root / "libort.so"))
        self.assertEqual(result.returncode, 0, result.stderr)
        config = json.loads((self.profile / "plugins/cortex/blood.json").read_text())
        self.assertEqual(config["model_dir"], str(self.root))
        self.assertEqual(config["ort_lib"], str(self.root / "libort.so"))

    def tearDown(self) -> None:
        self._temp.cleanup()

    def run_blood(
        self,
        *args: str,
        script: Path = BLOOD_INSTALLER,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(script), *map(str, args)],
            env=env or self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def run_dispatched(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(INSTALLER), "--blood", *map(str, args)],
            env=self.env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def install_args(self, *extra: str, profile: Path | None = None,
                     binary: Path | None = None, db: Path | None = None) -> list[str]:
        return [
            "install",
            "--home", str(profile or self.profile),
            "--binary", str(binary or self.binary),
            "--db", str(db or self.db),
            *extra,
        ]

    def copied_repo(self) -> Path:
        repo = self.root / "fixture-repo"
        (repo / "scripts").mkdir(parents=True, mode=0o700)
        shutil.copy2(BLOOD_INSTALLER, repo / "scripts" / "install_blood_hermes.sh")
        shutil.copytree(ROOT / "blood" / "hermes_plugin", repo / "blood" / "hermes_plugin")
        shutil.copy2(ROOT / "blood" / "hermes_bridge.py", repo / "blood" / "hermes_bridge.py")
        return repo

    def assert_failed_without_changes(self, result: subprocess.CompletedProcess[str],
                                      text: str, profile: Path | None = None,
                                      config_before: bytes | None = None) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(text.lower(), (result.stdout + result.stderr).lower())
        profile = profile or self.profile
        if config_before is not None:
            self.assertEqual((profile / "config.yaml").read_bytes(), config_before)
        self.assertFalse((profile / "blood").exists())

    def test_dispatch_installs_privately_without_activation_and_is_idempotent(self) -> None:
        before_config = self.config.read_bytes()
        before_db = _sha(self.db)

        result = self.run_dispatched(*self.install_args())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS install blood plugin", result.stdout)
        self.assertIn("activated=false", result.stdout)
        self.assertNotIn("Agent:", result.stdout + result.stderr)

        target = self.profile / "plugins" / "cortex"
        self.assertEqual({p.name for p in target.iterdir()}, PLUGIN_FILES)
        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        for name in PLUGIN_FILES:
            self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.profile / "plugins").stat().st_mode & 0o777, 0o700)
        config = json.loads((target / "blood.json").read_text(encoding="utf-8"))
        self.assertEqual(config, {
            "binary": str(self.binary),
            "db": str(self.db),
            "auto_capture": False,
        })
        self.assertEqual((target / "__init__.py").read_bytes(),
                         (ROOT / "blood" / "hermes_plugin" / "__init__.py").read_bytes())
        self.assertEqual((target / "plugin.yaml").read_bytes(),
                         (ROOT / "blood" / "hermes_plugin" / "plugin.yaml").read_bytes())
        self.assertEqual((target / "hermes_bridge.py").read_bytes(),
                         (ROOT / "blood" / "hermes_bridge.py").read_bytes())
        self.assertEqual(self.config.read_bytes(), before_config)
        self.assertEqual(_sha(self.db), before_db)
        self.assertFalse((self.profile / "cortex").exists())

        state_before = {
            str(p.relative_to(self.profile)): p.read_bytes()
            for p in self.profile.rglob("*") if p.is_file()
        }
        repeat = self.run_dispatched(*self.install_args())
        self.assertEqual(repeat.returncode, 0, repeat.stdout + repeat.stderr)
        self.assertIn("already current", repeat.stdout)
        after = {
            str(p.relative_to(self.profile)): p.read_bytes()
            for p in self.profile.rglob("*") if p.is_file()
        }
        self.assertEqual(after, state_before)
        self.assertFalse((self.profile / "blood" / "backups").exists())

        changed = self.run_dispatched(*self.install_args("--auto-capture"))
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn("use upgrade", changed.stderr)
        self.assertEqual((target / "blood.json").read_text(encoding="utf-8"),
                         '{"binary":"%s","db":"%s","auto_capture":false}\n'
                         % (self.binary, self.db))
        self.assertEqual(self.config.read_bytes(), before_config)

    def test_install_validates_explicit_paths_private_v34_and_legacy_target(self) -> None:
        before_config = self.config.read_bytes()

        relative = self.run_blood(*self.install_args(binary=Path("relative-bin")))
        self.assert_failed_without_changes(relative, "absolute")
        relative_db = self.run_blood(*self.install_args(db=Path("relative.db")))
        self.assert_failed_without_changes(relative_db, "absolute")

        non_exec = self.root / "not-exec"
        non_exec.write_text("plain\n", encoding="utf-8")
        non_exec.chmod(0o600)
        result = self.run_blood(*self.install_args(binary=non_exec))
        self.assert_failed_without_changes(result, "executable")

        bad_mode_db = _make_v34(self.root / "wide.db")
        bad_mode_db.chmod(0o644)
        result = self.run_blood(*self.install_args(db=bad_mode_db))
        self.assert_failed_without_changes(result, "mode 0600")

        symlink_db = self.root / "link.db"
        symlink_db.symlink_to(self.db)
        result = self.run_blood(*self.install_args(db=symlink_db))
        self.assert_failed_without_changes(result, "non-symlink")

        wrong_db = self.root / "v33.db"
        con = sqlite3.connect(wrong_db)
        try:
            con.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            con.execute("INSERT INTO meta VALUES('schema_version', '33')")
            con.commit()
        finally:
            con.close()
        wrong_db.chmod(0o600)
        result = self.run_blood(*self.install_args(db=wrong_db))
        self.assert_failed_without_changes(result, "v34")

        mode_profile = self.root / "wide-profile"
        mode_profile.mkdir()
        mode_profile.chmod(0o755)  # Preserve the negative fixture under umask 077.
        result = self.run_blood(*self.install_args(profile=mode_profile))
        self.assert_failed_without_changes(result, "0700", profile=mode_profile)

        legacy_profile = self.root / "legacy-profile"
        legacy_profile.mkdir(mode=0o700)
        legacy = legacy_profile / "plugins" / "cortex"
        legacy.mkdir(parents=True, mode=0o700)
        legacy_init = legacy / "__init__.py"
        legacy_init.write_text("LEGACY = True\n", encoding="utf-8")
        (legacy / "plugin.yaml").write_text("name: cortex\n", encoding="utf-8")
        legacy_config = legacy_profile / "config.yaml"
        legacy_config.write_text("memory:\n  provider: cortex\n", encoding="utf-8")
        legacy_config.chmod(0o600)
        legacy_before = legacy_init.read_bytes()
        config_before = legacy_config.read_bytes()

        for action, extra in (
            ("install", ("--binary", str(self.binary), "--db", str(self.db))),
            ("upgrade", ("--binary", str(self.binary), "--db", str(self.db))),
            ("backup", ()),
            ("rollback", ()),
        ):
            result = self.run_blood(action, "--home", str(legacy_profile), *extra)
            self.assert_failed_without_changes(
                result, "legacy", profile=legacy_profile, config_before=config_before
            )
            self.assertEqual(legacy_init.read_bytes(), legacy_before)
            self.assertEqual(legacy_config.read_bytes(), config_before)
            self.assertEqual({p.name for p in legacy.iterdir()}, {"__init__.py", "plugin.yaml"})

        self.assertEqual(self.config.read_bytes(), before_config)

    def test_backup_upgrade_and_rollback_restore_source_and_config_without_touching_db(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        binary2 = self.root / "cortex-bin-2"
        binary2.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        binary2.chmod(0o755)
        db2 = _make_v34(self.root / "second.db")
        db_hashes = {"one": _sha(self.db), "two": _sha(db2)}
        before_config = self.config.read_bytes()

        first = self.run_blood(*self.install_args(), script=script)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        target = self.profile / "plugins" / "cortex"
        v1_bridge = (target / "hermes_bridge.py").read_bytes()
        v1_config = (target / "blood.json").read_bytes()

        backed = self.run_blood("backup", "--home", str(self.profile), script=script)
        self.assertEqual(backed.returncode, 0, backed.stdout + backed.stderr)
        self.assertIn("backup_id=000001", backed.stdout)
        backup1 = self.profile / "blood" / "backups" / "000001"
        self.assertTrue((backup1 / "MANIFEST.sha256").is_file())
        self.assertEqual((backup1 / "blood.json").read_bytes(), v1_config)
        self.assertEqual((backup1 / "hermes_bridge.py").read_bytes(), v1_bridge)

        # Upgrade source, executable, database and explicit auto-capture.
        (repo / "blood" / "hermes_bridge.py").write_bytes(v1_bridge + b"\n# v2\n")
        (repo / "blood" / "hermes_plugin" / "plugin.yaml").write_text(
            "name: cortex\nversion: 0.2.0\n", encoding="utf-8"
        )
        v2_bridge = (repo / "blood" / "hermes_bridge.py").read_bytes()
        upgraded = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(db2), "--auto-capture",
            script=script,
        )
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        self.assertIn("backup_id=000002", upgraded.stdout)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v2_bridge)
        self.assertEqual((target / "blood.json").read_text(encoding="utf-8"),
                         f'{{"binary":"{binary2}","db":"{db2}","auto_capture":true}}\n')
        self.assertEqual((self.profile / "blood" / "backups" / "000002" / "blood.json").read_bytes(),
                         v1_config)
        self.assertEqual(_sha(self.db), db_hashes["one"])
        self.assertEqual(_sha(db2), db_hashes["two"])
        self.assertEqual(self.config.read_bytes(), before_config)

        # Upgrade to a third revision; two rollbacks step back through history.
        (repo / "blood" / "hermes_bridge.py").write_bytes(v2_bridge + b"\n# v3\n")
        v3_bridge = (repo / "blood" / "hermes_bridge.py").read_bytes()
        third = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(db2), "--auto-capture",
            script=script,
        )
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v3_bridge)

        rollback = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000003", rollback.stdout)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v2_bridge)
        self.assertFalse((self.profile / "blood" / "backups" / "000003").exists())

        rollback = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000002", rollback.stdout)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        self.assertEqual((target / "plugin.yaml").read_bytes(),
                         (ROOT / "blood" / "hermes_plugin" / "plugin.yaml").read_bytes())

        # The explicit backup is still available, then rollback refuses when empty.
        rollback = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000001", rollback.stdout)
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        empty = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(empty.returncode, 0)
        self.assertIn("no blood plugin backup", empty.stderr.lower())
        self.assertEqual(_sha(self.db), db_hashes["one"])
        self.assertEqual(_sha(db2), db_hashes["two"])
        self.assertEqual(self.config.read_bytes(), before_config)

    def test_upgrade_and_rollback_restore_semantic_config_and_preserve_memory_data(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        binary2 = self.root / "cortex-bin-memory-2"
        binary2.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        binary2.chmod(0o755)
        memory_one = "Synthetic preference: amber lanterns belong to the private workshop."
        memory_two = "Synthetic fact: cobalt shingles cover the cedar shed."
        db1 = _make_v34(self.root / "memory-one.db", memory_one)
        db2 = _make_v34(self.root / "memory-two.db", memory_two)
        db_hashes = {"one": _sha(db1), "two": _sha(db2)}
        model1 = self.root / "model-one"
        model2 = self.root / "model-two"
        for model in (model1, model2):
            model.mkdir(mode=0o700)
            (model / "tokenizer.json").write_text("{}\n", encoding="utf-8")
            (model / "model_optimized.onnx").write_bytes(b"onnx\n")
        ort1 = self.root / "libort-one.so"
        ort2 = self.root / "libort-two.so"
        ort1.write_bytes(b"ort-one\n")
        ort2.write_bytes(b"ort-two\n")
        plugins = self.profile / "plugins"
        plugins.mkdir(mode=0o700)
        sibling = plugins / "unrelated-plugin"
        sibling.mkdir(mode=0o700)
        sibling_file = sibling / "keep.txt"
        sibling_file.write_text("another plugin\n", encoding="utf-8")
        before_config = self.config.read_bytes()
        v1_init = (ROOT / "blood" / "hermes_plugin" / "__init__.py").read_bytes()
        v1_yaml = (ROOT / "blood" / "hermes_plugin" / "plugin.yaml").read_bytes()
        v1_bridge = (ROOT / "blood" / "hermes_bridge.py").read_bytes()

        first = self.run_blood(
            "install", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(db1), "--auto-capture",
            "--model-dir", str(model1), "--ort-lib", str(ort1),
            script=script,
        )
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        target = self.profile / "plugins" / "cortex"
        v1_config = (target / "blood.json").read_bytes()
        self.assertEqual(json.loads(v1_config), {
            "binary": str(self.binary),
            "db": str(db1),
            "auto_capture": True,
            "model_dir": str(model1),
            "ort_lib": str(ort1),
        })
        self.assertEqual(_sha(db1), db_hashes["one"])
        self.assertEqual(_memory_contents(db1), [memory_one])
        self.assertEqual(self.config.read_bytes(), before_config)
        self.assertEqual(sibling_file.read_text(encoding="utf-8"), "another plugin\n")

        (repo / "blood" / "hermes_bridge.py").write_bytes(v1_bridge + b"\n# v2\n")
        (repo / "blood" / "hermes_plugin" / "plugin.yaml").write_text(
            "name: cortex\nversion: 0.2.0\n", encoding="utf-8"
        )
        v2_bridge = (repo / "blood" / "hermes_bridge.py").read_bytes()
        upgraded = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(db2),
            "--model-dir", str(model2), "--ort-lib", str(ort2),
            script=script,
        )
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        self.assertIn("backup_id=000001", upgraded.stdout)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v2_bridge)
        self.assertEqual(json.loads((target / "blood.json").read_text(encoding="utf-8")), {
            "binary": str(binary2),
            "db": str(db2),
            "auto_capture": False,
            "model_dir": str(model2),
            "ort_lib": str(ort2),
        })
        backup1 = self.profile / "blood" / "backups" / "000001"
        self.assertEqual((backup1 / "blood.json").read_bytes(), v1_config)
        self.assertEqual((backup1 / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertEqual((backup1 / "__init__.py").read_bytes(), v1_init)
        self.assertEqual((backup1 / "plugin.yaml").read_bytes(), v1_yaml)
        self.assertEqual(_sha(db1), db_hashes["one"])
        self.assertEqual(_sha(db2), db_hashes["two"])
        self.assertEqual(_memory_contents(db1), [memory_one])
        self.assertEqual(_memory_contents(db2), [memory_two])
        self.assertEqual(self.config.read_bytes(), before_config)
        self.assertEqual(sibling_file.read_text(encoding="utf-8"), "another plugin\n")
        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        for name in PLUGIN_FILES:
            self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)

        rollback = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000001", rollback.stdout)
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        self.assertEqual((target / "__init__.py").read_bytes(), v1_init)
        self.assertEqual((target / "plugin.yaml").read_bytes(), v1_yaml)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertFalse(backup1.exists())
        self.assertEqual(_sha(db1), db_hashes["one"])
        self.assertEqual(_sha(db2), db_hashes["two"])
        self.assertEqual(_memory_contents(db1), [memory_one])
        self.assertEqual(_memory_contents(db2), [memory_two])
        self.assertEqual(self.config.read_bytes(), before_config)
        self.assertEqual(sibling_file.read_text(encoding="utf-8"), "another plugin\n")
        self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        for name in PLUGIN_FILES:
            self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)

        empty = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(empty.returncode, 0)
        self.assertIn("no blood plugin backup", empty.stderr.lower())
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        self.assertEqual(_memory_contents(db1), [memory_one])
        self.assertEqual(self.config.read_bytes(), before_config)

    def test_upgrade_failures_and_noop_leave_existing_install_untouched(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        memory = "Synthetic memory: the private profile keeps its existing record."
        db = _make_v34(self.root / "stable.db", memory)
        db2 = _make_v34(self.root / "next.db", "Synthetic memory: unreferenced until upgrade.")
        db_hash = _sha(db)
        binary2 = self.root / "cortex-bin-next"
        binary2.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        binary2.chmod(0o755)
        before_config = self.config.read_bytes()

        first = self.run_blood(
            "install", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(db),
            script=script,
        )
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        target = self.profile / "plugins" / "cortex"
        v1_config = (target / "blood.json").read_bytes()
        v1_bridge = (target / "hermes_bridge.py").read_bytes()
        (repo / "blood" / "hermes_bridge.py").write_bytes(v1_bridge + b"\n# pending\n")

        not_exec = self.root / "not-executable"
        not_exec.write_text("plain\n", encoding="utf-8")
        not_exec.chmod(0o600)
        wrong_db = self.root / "wrong-schema.db"
        con = sqlite3.connect(wrong_db)
        try:
            con.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
            con.execute("INSERT INTO meta VALUES('schema_version', '33')")
            con.commit()
        finally:
            con.close()
        wrong_db.chmod(0o600)
        invalid_upgrades = (
            ("--binary", "relative-bin", "--db", str(db2)),
            ("--binary", str(not_exec), "--db", str(db2)),
            ("--binary", str(binary2), "--db", str(wrong_db)),
            ("--binary", str(binary2), "--db", str(db2), "--model-dir", str(self.root)),
        )
        for extra in invalid_upgrades:
            before = _tree_state(self.profile)
            result = self.run_blood(
                "upgrade", "--home", str(self.profile), *extra, script=script
            )
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(_tree_state(self.profile), before)
            self.assertEqual(_sha(db), db_hash)
            self.assertEqual(_memory_contents(db), [memory])
            self.assertEqual(self.config.read_bytes(), before_config)
            self.assertFalse((self.profile / "blood" / "backups").exists())

        backed = self.run_blood("backup", "--home", str(self.profile), script=script)
        self.assertEqual(backed.returncode, 0, backed.stdout + backed.stderr)
        before = _tree_state(self.profile)
        rejected = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(wrong_db),
            script=script,
        )
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(_tree_state(self.profile), before)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)

        # Restoring the installed source makes a same-config upgrade a true no-op.
        (repo / "blood" / "hermes_bridge.py").write_bytes(v1_bridge)
        noop = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(db),
            script=script,
        )
        self.assertEqual(noop.returncode, 0, noop.stdout + noop.stderr)
        self.assertIn("already current", noop.stdout)
        self.assertEqual(_tree_state(self.profile), before)

        # A settings-only change still creates a backup and can be rolled back.
        changed = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(db), "--auto-capture",
            script=script,
        )
        self.assertEqual(changed.returncode, 0, changed.stdout + changed.stderr)
        self.assertIn("backup_id=000002", changed.stdout)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertEqual(json.loads((target / "blood.json").read_text(encoding="utf-8"))["auto_capture"], True)
        self.assertEqual(
            (self.profile / "blood" / "backups" / "000002" / "blood.json").read_bytes(),
            v1_config,
        )
        rollback = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000002", rollback.stdout)
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertTrue((self.profile / "blood" / "backups" / "000001").exists())
        self.assertEqual(_sha(db), db_hash)
        self.assertEqual(_memory_contents(db), [memory])
        self.assertEqual(self.config.read_bytes(), before_config)

    def test_rollback_explicit_backup_id_restores_selected_revision(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        binary2 = self.root / "cortex-bin-history-2"
        binary2.write_text("#!/bin/sh\nexit 2\n", encoding="utf-8")
        binary2.chmod(0o755)
        memory = "Synthetic history memory: preserved across explicit rollback."
        db = _make_v34(self.root / "history.db", memory)
        db_hash = _sha(db)
        before_config = self.config.read_bytes()

        first = self.run_blood(
            "install", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(db),
            script=script,
        )
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        target = self.profile / "plugins" / "cortex"
        v1_config = (target / "blood.json").read_bytes()
        v1_bridge = (target / "hermes_bridge.py").read_bytes()

        (repo / "blood" / "hermes_bridge.py").write_bytes(v1_bridge + b"\n# v2\n")
        second = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(db), "--auto-capture",
            script=script,
        )
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        v2_config = (target / "blood.json").read_bytes()
        v2_bridge = (target / "hermes_bridge.py").read_bytes()
        (repo / "blood" / "hermes_bridge.py").write_bytes(v2_bridge + b"\n# v3\n")
        third = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(binary2), "--db", str(db), "--auto-capture",
            script=script,
        )
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        backups = self.profile / "blood" / "backups"

        rollback = self.run_blood(
            "rollback", "--home", str(self.profile), "--backup-id", "1", script=script
        )
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000001", rollback.stdout)
        self.assertEqual((target / "blood.json").read_bytes(), v1_config)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v1_bridge)
        self.assertFalse((backups / "000001").exists())
        self.assertTrue((backups / "000002").exists())
        self.assertEqual(_sha(db), db_hash)
        self.assertEqual(_memory_contents(db), [memory])
        self.assertEqual(self.config.read_bytes(), before_config)

        rollback = self.run_blood(
            "rollback", "--home", str(self.profile), "--backup-id", "000002", script=script
        )
        self.assertEqual(rollback.returncode, 0, rollback.stdout + rollback.stderr)
        self.assertIn("restored_from=000002", rollback.stdout)
        self.assertEqual((target / "blood.json").read_bytes(), v2_config)
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v2_bridge)
        self.assertFalse((backups / "000002").exists())
        empty = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(empty.returncode, 0)
        self.assertIn("no blood plugin backup", empty.stderr.lower())
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), v2_bridge)
        self.assertEqual(_sha(db), db_hash)
        self.assertEqual(_memory_contents(db), [memory])
        self.assertEqual(self.config.read_bytes(), before_config)

    def test_rollback_rejects_manifest_with_duplicate_or_missing_entry(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        first = self.run_blood(*self.install_args(), script=script)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        (repo / "blood" / "hermes_bridge.py").write_text("# changed\n", encoding="utf-8")
        upgraded = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(self.db), "--auto-capture",
            script=script,
        )
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        target = self.profile / "plugins" / "cortex"
        current_bridge = (target / "hermes_bridge.py").read_bytes()
        backup = self.profile / "blood" / "backups" / "000001"
        manifest = backup / "MANIFEST.sha256"
        lines = manifest.read_text(encoding="utf-8").splitlines()
        manifest.write_text("\n".join(lines) + "\n" + lines[0], encoding="utf-8")
        trailing = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(trailing.returncode, 0)
        self.assertIn("integrity", trailing.stderr.lower())
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), current_bridge)
        blood_line = next(line for line in lines if line.endswith("  blood.json"))
        rewritten = [
            blood_line if line.endswith("  hermes_bridge.py") else line for line in lines
        ]
        self.assertEqual(len(rewritten), 4)
        self.assertNotEqual(rewritten, lines)
        manifest.write_text("\n".join(rewritten) + "\n", encoding="utf-8")
        (backup / "hermes_bridge.py").write_bytes(b"tampered through manifest omission\n")
        result = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("integrity", result.stderr.lower())
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), current_bridge)
        self.assertTrue(backup.exists())

    def test_rollback_rejects_tampered_backup_and_leaves_current_install(self) -> None:
        repo = self.copied_repo()
        script = repo / "scripts" / "install_blood_hermes.sh"
        first = self.run_blood(*self.install_args(), script=script)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        (repo / "blood" / "hermes_bridge.py").write_text("# changed\n", encoding="utf-8")
        upgraded = self.run_blood(
            "upgrade", "--home", str(self.profile),
            "--binary", str(self.binary), "--db", str(self.db), "--auto-capture",
            script=script,
        )
        self.assertEqual(upgraded.returncode, 0, upgraded.stdout + upgraded.stderr)
        target = self.profile / "plugins" / "cortex"
        current_bridge = (target / "hermes_bridge.py").read_bytes()
        backup = self.profile / "blood" / "backups" / "000001"
        (backup / "hermes_bridge.py").write_text("tampered\n", encoding="utf-8")
        result = self.run_blood("rollback", "--home", str(self.profile), script=script)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("integrity", result.stderr.lower())
        self.assertEqual((target / "hermes_bridge.py").read_bytes(), current_bridge)
        self.assertTrue(backup.exists())

        unknown = self.run_blood(
            "rollback", "--home", str(self.profile), "--backup-id", "nope", script=script
        )
        self.assertNotEqual(unknown.returncode, 0)
        self.assertIn("numeric", unknown.stderr.lower())

    def test_help_and_bad_arguments(self) -> None:
        help_result = self.run_dispatched("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("install", help_result.stdout)
        self.assertIn("rollback", help_result.stdout)
        missing = self.run_blood("install", "--binary", str(self.binary), "--db", str(self.db))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("--home is required", missing.stderr)
        extra = self.run_blood("backup", "--home", str(self.profile), "extra")
        self.assertNotEqual(extra.returncode, 0)
        self.assertIn("unexpected extra argument", extra.stderr)
        bad = self.run_dispatched("frobnicate")
        self.assertNotEqual(bad.returncode, 0)


if __name__ == "__main__":
    unittest.main()
