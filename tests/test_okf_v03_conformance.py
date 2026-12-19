#!/usr/bin/env python3
"""
Role: OKF v0.3 Conformance & Installer Mirror-Parity Test Suite (`tests/test_okf_v03_conformance.py`).
Purpose: Verifies Issue #9 OKF v0.3 conformance across `okf_knowledge_compiler.py`, `validate_okf.py`,
  `kg_pre_invocation_hook.py`, `kb/index.md`, `kb/log.md`, and `scripts/install.sh` legacy overlay &
  `utils` copy SHA-256 parity.
How It Is Used: Executed automatically via `python3 -B -m unittest discover -s tests -p "test_*.py"`.
"""
import datetime
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC_DIR = str(REPO_ROOT / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from hooks.kg_pre_invocation_hook import _okf_trust_summary
from knowledge_graph.okf_knowledge_compiler import (
    OKFFrontmatterError,
    coerce_list,
    compute_freshness,
    compute_trust_tier,
    locate_attested_computation,
    parse_frontmatter,
    parse_rfc3339,
    resolve_bundle_path,
    sync_kb_to_graph,
)
from knowledge_graph.validate_okf import validate_kb_bundle


def _write(path: pathlib.Path, content: str) -> pathlib.Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestOKFv03ConformanceAndInstallParity(unittest.TestCase):
    """Covers OKF v0.3 conformance (§3-§13) and scripts/install.sh mirror parity."""

    def test_01_repo_kb_skeleton_strict_v03_cli_and_api(self):
        """1. Repo kb/ skeleton passes validate_okf.py --kb-root kb --strict-v03 cleanly."""
        res = subprocess.run(
            [
                sys.executable,
                "-B",
                str(REPO_ROOT / "src" / "knowledge_graph" / "validate_okf.py"),
                "--kb-root",
                str(REPO_ROOT / "kb"),
                "--strict-v03",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        payload = json.loads(res.stdout)
        self.assertTrue(payload["valid"], payload)
        self.assertEqual(payload["okf_version"], "0.3")
        self.assertEqual(payload["files_checked"], 2)
        self.assertEqual(payload["concepts_checked"], 0)
        self.assertEqual(payload["errors"], [])

    def test_02_trust_tiers_post_review_downgrade_and_actor_schemes(self):
        """2. Post-review edit drops human-reviewed -> unverified (§5.3) and team: -> machine-confirmed (§7)."""
        # Human review AFTER generation => human-reviewed
        fresh_human = {
            "generated": {"by": "agent/v1", "at": "2026-06-20T10:00:00Z"},
            "verified": {"by": "human:alice", "at": "2026-06-21T09:00:00Z"},
        }
        t_ok = compute_trust_tier(fresh_human)
        self.assertEqual(t_ok["trust_tier"], "human-reviewed")
        h_ok = _okf_trust_summary(fresh_human)
        self.assertEqual(h_ok["trust_tier"], "human-reviewed")
        self.assertIn("human:alice", h_ok["verified_by"])

        # Edit AFTER human review => drops to unverified even if stale stored trust_tier says human-reviewed
        post_edit = {
            "trust_tier": "human-reviewed",
            "generated": {"by": "agent/v2", "at": "2026-06-22T12:00:00Z"},
            "verified": [{"by": "human:alice", "at": "2026-06-21T09:00:00Z"}],
        }
        t_drop = compute_trust_tier(post_edit)
        self.assertEqual(t_drop["trust_tier"], "unverified")
        self.assertEqual(len(t_drop["historical_verifiers"]), 1)
        h_drop = _okf_trust_summary(post_edit)
        self.assertEqual(h_drop["trust_tier"], "unverified")
        self.assertNotIn("verified_by", h_drop)
        self.assertIn("human:alice", h_drop["verified_before_last_change"])

        # team: and process: actors grant machine-confirmed, NEVER human-reviewed (§7)
        team_ver = {
            "generated": {"by": "agent/v2", "at": "2026-06-20T10:00:00Z"},
            "verified": [{"by": "team:finance-fpa", "at": "2026-06-21T09:00:00Z"}],
        }
        self.assertEqual(compute_trust_tier(team_ver)["trust_tier"], "machine-confirmed")
        self.assertEqual(_okf_trust_summary(team_ver)["trust_tier"], "machine-confirmed")

    def test_03_freshness_fail_closed_and_rfc3339_offset_rules(self):
        """3. Rejects offset-less date-time (§5/§13.2), accepts full-date as 00:00:00Z, fails closed on bad stale_after (§5.5)."""
        # Valid date-only (string + YAML-native datetime.date)
        d_str = parse_rfc3339("2026-06-30")
        d_native = parse_rfc3339(datetime.date(2026, 6, 30))
        self.assertEqual(d_str, datetime.datetime(2026, 6, 30, 0, 0, tzinfo=datetime.timezone.utc))
        self.assertEqual(d_native, d_str)

        # Valid date-time with explicit offset
        dt_off = parse_rfc3339("2026-06-30T14:00:00+02:00")
        self.assertEqual(dt_off, datetime.datetime(2026, 6, 30, 12, 0, tzinfo=datetime.timezone.utc))

        # Offset-less date-time MUST be rejected (string and naive datetime)
        with self.assertRaises(ValueError):
            parse_rfc3339("2026-06-30T14:00:00")
        with self.assertRaises(ValueError):
            parse_rfc3339(datetime.datetime(2026, 6, 30, 14, 0, 0))
        with self.assertRaises(ValueError):
            parse_rfc3339(True)

        # Fail-closed freshness for malformed or offset-less stale_after
        bad_fresh = compute_freshness("not-a-date")
        self.assertTrue(bad_fresh["stale"])
        self.assertTrue(bad_fresh["malformed"])
        naive_fresh = compute_freshness("2099-01-01T00:00:00")
        self.assertTrue(naive_fresh["stale"])
        self.assertTrue(naive_fresh["malformed"])

        # Hook summary must NOT return raw fallback string as fresh
        h_bad = _okf_trust_summary({"stale_after": "2099-01-01T00:00:00"})
        self.assertTrue(h_bad["freshness"].startswith("MALFORMED"))

        # Empty / null stale_after equals absent (§5.5)
        self.assertFalse(compute_freshness(None)["has_stale_after"])
        self.assertFalse(compute_freshness("")["has_stale_after"])

    def test_04_status_vocabulary_and_strict_v03_rejection_of_verified(self):
        """4. Strict v0.3 rejects legacy status: verified (§5.4); compat mode warns and accepts."""
        with tempfile.TemporaryDirectory() as tmp:
            kb = pathlib.Path(tmp) / "kb"
            _write(kb / "index.md", '---\nokf_version: "0.3"\ntitle: T\n---\n# Index\n')
            _write(kb / "log.md", "# Log\n\n## 2026-12-19\n* Init\n")
            _write(
                kb / "legacy.md",
                "---\ntype: Guide\nstatus: verified\ntitle: Legacy Doc\n---\nBody.\n",
            )
            compat = validate_kb_bundle(str(kb), strict_v03=False)
            self.assertTrue(compat["valid"], compat)
            self.assertTrue(any("Non-v0.3 status 'verified'" in w for w in compat["warnings"]))

            strict = validate_kb_bundle(str(kb), strict_v03=True)
            self.assertFalse(strict["valid"])
            self.assertTrue(any("Non-v0.3 status 'verified'" in e for e in strict["errors"]))

    def test_05_non_concept_md_skip_and_unknown_type_and_x_extensions(self):
        """5. Non-concept .md (README.md, SKILL.md) skipped; unknown type & x-* keys accepted (§3.2/§4.1/§11.2)."""
        with tempfile.TemporaryDirectory() as tmp:
            kb = pathlib.Path(tmp) / "kb"
            _write(kb / "index.md", '---\nokf_version: "0.3"\ntitle: T\n---\n# Index\n')
            _write(kb / "log.md", "# Log\n\n## 2026-12-19\n* Init\n")
            _write(kb / "README.md", "# Readme without frontmatter\n")
            _write(kb / "SKILL.md", "---\nname: helper-skill\ndescription: Not a concept\n---\n# Skill\n")
            _write(kb / "backups" / "ignored.md", "---\n: broken yaml\n---\n")
            _write(
                kb / "metrics" / "custom.md",
                "---\ntype: CustomWidgetMetric\ntitle: Widget Velocity\nx-acme-owner: team-growth\nstatus: stable\n---\nBody.\n",
            )
            res = validate_kb_bundle(str(kb), strict_v03=True)
            self.assertTrue(res["valid"], res)
            self.assertEqual(res["concepts_checked"], 1)
            self.assertEqual(sorted(res["non_concept_files"]), ["README.md", "SKILL.md"])

            # Verify id-less v0.3 concept with unquoted YAML-native timestamps syncs cleanly to JSON
            _write(
                kb / "metrics" / "native-dates.md",
                "---\ntype: Metric\ntitle: Native Timestamps\ngenerated: { by: agent/v1, at: 2026-06-20T10:00:00Z }\n"
                "verified: { by: human:alice, at: 2026-06-21 }\n"
                "sources:\n  - resource: https://example.com/spec\n    last_modified: 2026-05-30\n---\nBody.\n",
            )
            kg_out = pathlib.Path(tmp) / "kg.json"
            cache_out = pathlib.Path(tmp) / "cache.json"
            sync_res = sync_kb_to_graph(kb_root=str(kb), graph_path=str(kg_out), cache_path=str(cache_out))
            self.assertEqual(sync_res["synced_dossiers"], 2)
            gdata = json.loads(kg_out.read_text(encoding="utf-8"))
            by_id = {n["id"]: n for n in gdata["nodes"]}
            self.assertIn("okf:metrics-custom", by_id)
            self.assertIn("okf:metrics-native-dates", by_id)
            self.assertEqual(by_id["okf:metrics-native-dates"]["properties"]["trust_tier"], "human-reviewed")

    def test_06_duplicate_yaml_key_rejection_and_scalar_list_coercion(self):
        """6. Duplicate YAML keys rejected (§4); scalar tags coerced to 1-item list without comma-splitting (§11.2)."""
        dup_md = "---\ntype: Metric\ntitle: First\ntitle: Second\n---\nBody.\n"
        with self.assertRaises(OKFFrontmatterError):
            parse_frontmatter(dup_md, strict=True)

        # Scalar string with comma MUST remain 1 single tag, NOT split on comma
        self.assertEqual(coerce_list("sales, revenue"), ["sales, revenue"])
        self.assertEqual(coerce_list({"by": "human:bob", "at": "2026-06-01"}), [{"by": "human:bob", "at": "2026-06-01"}])
        self.assertEqual(coerce_list(""), [])
        self.assertEqual(coerce_list(None), [])

        with tempfile.TemporaryDirectory() as tmp:
            kb = pathlib.Path(tmp) / "kb"
            _write(kb / "index.md", '---\nokf_version: "0.3"\n---\n# Index\n')
            _write(kb / "log.md", "# Log\n\n## 2026-12-19\n* Init\n")
            _write(kb / "dup.md", dup_md)
            res = validate_kb_bundle(str(kb), strict_v03=False)
            self.assertFalse(res["valid"])
            self.assertTrue(any("Duplicate YAML" in e for e in res["errors"]))

    def test_07_path_resolution_containment_and_v02_fallback(self):
        """7. File-relative & /-root paths, ../ escape rejection (§6), and §12.1 v0.2 bundle-root fallback."""
        with tempfile.TemporaryDirectory() as tmp:
            kb = pathlib.Path(tmp) / "kb"
            doc = _write(kb / "metrics" / "rev.md", "---\ntype: Metric\n---\n")
            _write(kb / "tables" / "orders.md", "---\ntype: BigQuery Table\n---\n")
            _write(kb / "metrics" / "sibling.md", "---\ntype: Metric\n---\n")

            # File-relative and /-root both resolve cleanly
            r_rel = resolve_bundle_path("sibling.md", file_path=doc, bundle_root=kb, declared_version="0.3")
            self.assertTrue(r_rel["valid"] and r_rel["exists"] and not r_rel["used_v02_fallback"])
            r_root = resolve_bundle_path("/tables/orders.md", file_path=doc, bundle_root=kb, declared_version="0.3")
            self.assertTrue(r_root["valid"] and r_root["exists"])

            # Escape outside bundle root rejected
            r_esc = resolve_bundle_path("../../etc/passwd", file_path=doc, bundle_root=kb, declared_version="0.3")
            self.assertFalse(r_esc["valid"])
            self.assertTrue(r_esc["escaped"])

            # §12.1 v0.2 fallback: bare bundle-root path resolves ONLY for <=0.2, NOT for 0.3
            r_v03 = resolve_bundle_path("tables/orders.md", file_path=doc, bundle_root=kb, declared_version="0.3")
            self.assertFalse(r_v03["exists"])
            r_v02 = resolve_bundle_path("tables/orders.md", file_path=doc, bundle_root=kb, declared_version="0.2")
            self.assertTrue(r_v02["exists"] and r_v02["used_v02_fallback"])

            # Symlink pointing outside bundle root MUST be blocked as escape
            outside = _write(pathlib.Path(tmp) / "secret.txt", "outside")
            sym = kb / "tables" / "leak.txt"
            os.symlink(str(outside), str(sym))
            r_sym = resolve_bundle_path("/tables/leak.txt", file_path=doc, bundle_root=kb, declared_version="0.3")
            self.assertFalse(r_sym["valid"])
            self.assertTrue(r_sym["escaped"])

            # Symlinked .md file escaping bundle root MUST be rejected without reading (§3.2 rule 5)
            outside_md = _write(pathlib.Path(tmp) / "outside.md", "---\ntype: Metric\n---\nSecret\n")
            os.symlink(str(outside_md), str(kb / "tables" / "escape_link.md"))
            _write(kb / "index.md", '---\nokf_version: "0.3"\n---\n# Index\n')
            _write(kb / "log.md", "# Log\n\n## 2026-12-19\n* Init\n")
            v_sym = validate_kb_bundle(str(kb), strict_v03=True)
            self.assertFalse(v_sym["valid"])
            self.assertTrue(any("Symlink file escapes bundle root" in e for e in v_sym["errors"]))

    def test_08_attested_computation_gate_and_superseded_by_edges(self):
        """8. Attested Computation requires runtime + attester + code (§10/§11.2); deprecated superseded_by emits edge (§5.4)."""
        with tempfile.TemporaryDirectory() as tmp:
            kb = pathlib.Path(tmp) / "kb"
            _write(kb / "index.md", '---\nokf_version: "0.3"\ntitle: Finance\nlicense: Apache-2.0\n---\n# Index\n')
            _write(kb / "log.md", "# Log\n\n## 2026-12-19\n* Added computations\n")
            _write(kb / "references" / "attesters" / "sql.py", "def check(r): return {'ok': True}\n")

            good_comp = _write(
                kb / "computations" / "rev.md",
                "---\n"
                "type: Attested Computation\n"
                "title: Recognized Revenue\n"
                "status: stable\n"
                "runtime: bigquery\n"
                "parameters:\n"
                "  - { name: year, type: integer, required: true }\n"
                "attester:\n"
                "  resource: /references/attesters/sql.py\n"
                "---\n\n"
                "# Computation\n\n"
                "```sql\nSELECT SUM(amount) FROM finance.rev WHERE yr = @year\n```\n",
            )
            c_meta = parse_frontmatter(good_comp.read_text(encoding="utf-8"), strict=True)
            c_body = good_comp.read_text(encoding="utf-8").split("\n---\n", 1)[1]
            loc_ok = locate_attested_computation(c_meta, c_body, file_path=good_comp, bundle_root=kb, declared_version="0.3")
            self.assertTrue(loc_ok["attestable"])
            self.assertEqual(loc_ok["computation_source"], "inline")

            # Missing attester => MUST NOT be attestable (§10.2/§11.2)
            no_att_meta = dict(c_meta)
            no_att_meta.pop("attester")
            loc_no_att = locate_attested_computation(no_att_meta, c_body, file_path=good_comp, bundle_root=kb, declared_version="0.3")
            self.assertFalse(loc_no_att["attestable"])

            # Deprecated concept with superseded_by => emits SUPERSEDED_BY edge
            _write(kb / "metrics" / "new-margin.md", "---\ntype: Metric\ntitle: Gross Margin\nstatus: stable\n---\nNew.\n")
            _write(
                kb / "metrics" / "old-margin.md",
                "---\ntype: Metric\ntitle: Old Margin\nstatus: deprecated\nsuperseded_by: /metrics/new-margin.md\n---\nOld.\n",
            )
            val = validate_kb_bundle(str(kb), strict_v03=True)
            self.assertTrue(val["valid"], val)

            kg_out = pathlib.Path(tmp) / "kg.json"
            cache_out = pathlib.Path(tmp) / "cache.json"
            sync_res = sync_kb_to_graph(kb_root=str(kb), graph_path=str(kg_out), cache_path=str(cache_out))
            self.assertEqual(sync_res["synced_dossiers"], 3)
            gdata = json.loads(kg_out.read_text(encoding="utf-8"))
            sup_edges = [e for e in gdata["edges"] if e.get("relation") == "SUPERSEDED_BY"]
            self.assertEqual(len(sup_edges), 1)
            self.assertEqual(sup_edges[0]["source"], "okf:metrics-old-margin")
            self.assertEqual(sup_edges[0]["target"], "okf:metrics-new-margin")

    def test_09_install_sh_utils_copy_and_legacy_mirror_sha256_parity(self):
        """9. scripts/install.sh copies utils into bin/, refreshes legacy mirrors non-destructively, and achieves 0 SHA-256 drift."""
        with tempfile.TemporaryDirectory() as tmp_home:
            home = pathlib.Path(tmp_home)
            # Simulate an upgraded host with stale legacy files + a user-added script
            stale_compiler = home / ".gemini" / "antigravity" / "knowledge_graph" / "okf_knowledge_compiler.py"
            _write(stale_compiler, "# stale v1.4 copy\n")
            user_custom = home / ".gemini" / "antigravity" / "hooks" / "my_custom_user_hook.py"
            _write(user_custom, "# user custom script must survive overlay\n")
            stale_cfg_src = home / ".gemini" / "config" / "src" / "autonomy_engine" / "mcp_autonomy_hub.py"
            _write(stale_cfg_src, "# stale config src copy\n")

            subprocess.run(
                ["bash", str(REPO_ROOT / "scripts" / "install.sh"), "--target", "agy", "--home", tmp_home],
                capture_output=True,
                text=True,
                check=True,
            )

            # 1. User-added script preserved
            self.assertTrue(user_custom.is_file())
            self.assertIn("user custom script", user_custom.read_text(encoding="utf-8"))

            # 2. `utils` exists in bin/, legacy antigravity/, legacy config/src/, and plugins
            canonical_rt = REPO_ROOT / "src" / "utils" / "runtime_paths.py"
            expected_rt_sha = _sha256(canonical_rt)
            for dest in (
                home / ".gemini" / "antigravity" / "bin" / "utils" / "runtime_paths.py",
                home / ".gemini" / "antigravity" / "utils" / "runtime_paths.py",
                home / ".gemini" / "config" / "src" / "utils" / "runtime_paths.py",
                home / ".gemini" / "config" / "plugins" / "antigravity-customizations" / "src" / "utils" / "runtime_paths.py",
            ):
                self.assertTrue(dest.is_file(), f"Missing {dest}")
                self.assertEqual(_sha256(dest), expected_rt_sha, f"Drift at {dest}")

            # 3. Legacy mcp_servers sibling exists so mcp_autonomy_hub imports cleanly outside bin/
            self.assertTrue(
                (home / ".gemini" / "antigravity" / "mcp_servers" / "stdio_fastmcp_compat.py").is_file()
            )

            # 4. 0 SHA-256 drift across all 5 core src modules in bin/, legacy dirs, and all repo-managed plugins
            plugin_names = [
                "antigravity-customizations",
                "agy-core-governance",
                "agy-knowledge-graph",
                "agy-cloud-architect",
                "agy-workspace-automation",
                "agy-proactive",
            ]
            drifts = []
            for mod in ("knowledge_graph", "hooks", "autonomy_engine", "mcp_servers", "utils"):
                src_mod = REPO_ROOT / "src" / mod
                for fpath in sorted(src_mod.rglob("*")):
                    if not fpath.is_file() or "__pycache__" in fpath.parts:
                        continue
                    rel = fpath.relative_to(src_mod)
                    want = _sha256(fpath)
                    targets = [
                        home / ".gemini" / "antigravity" / "bin" / mod / rel,
                        home / ".gemini" / "antigravity" / mod / rel,
                        home / ".gemini" / "config" / "src" / mod / rel,
                    ] + [
                        home / ".gemini" / "config" / "plugins" / pname / "src" / mod / rel
                        for pname in plugin_names
                    ]
                    for t in targets:
                        if not t.is_file() or _sha256(t) != want:
                            drifts.append(str(t))
            self.assertEqual(drifts, [], f"SHA-256 drift detected: {drifts[:10]}")


if __name__ == "__main__":
    unittest.main()
