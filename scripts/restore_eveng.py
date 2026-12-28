#!/usr/bin/env python3
"""Restore EVE-NG .unl lab files from this Git repository (current or historical commit) into /opt/unetlab/labs."""

from __future__ import annotations

import argparse
import grp
import os
import pwd
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

EVENG_LABS_DIR = Path("/opt/unetlab/labs")
EVENG_TMP_DIR = Path("/opt/unetlab/tmp")
REPO_DIR = Path(__file__).resolve().parent.parent
REPO_LABS_DIR = REPO_DIR / "labs"


def get_www_data_ids() -> tuple[int, int] | None:
    try:
        uid = pwd.getpwnam("www-data").pw_uid
        gid = grp.getgrnam("www-data").gr_gid
        return uid, gid
    except Exception:
        return None


def ensure_parent_dirs(dst: Path) -> None:
    """Create parent subdirectories under /opt/unetlab/labs and fix www-data ownership recursively."""
    ids = get_www_data_ids()
    rel_parts = dst.parent.relative_to(EVENG_LABS_DIR).parts
    cur = EVENG_LABS_DIR
    for part in rel_parts:
        cur = cur / part
        created = not cur.exists()
        cur.mkdir(exist_ok=True)
        if created:
            os.chmod(cur, 0o2755)
        if ids:
            try:
                os.chown(cur, ids[0], ids[1])
            except OSError:
                pass


def fix_ownership(path: Path) -> None:
    ids = get_www_data_ids()
    if not ids:
        return
    try:
        os.chown(path, ids[0], ids[1])
    except OSError:
        pass


def find_running_lab_uuids(tenant: int) -> set[str]:
    prefix = f"{EVENG_TMP_DIR}/{tenant}/"
    running: set[str] = set()
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return running

    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cwd = os.readlink(entry / "cwd")
        except OSError:
            continue
        if cwd.startswith(prefix):
            rest = cwd[len(prefix) :].split("/", 1)[0]
            if rest:
                running.add(rest)
    return running


def get_lab_uuid_from_bytes(data: bytes) -> str | None:
    try:
        root = ET.fromstring(data)
        return root.attrib.get("id")
    except Exception:
        return None


def enable_startup_configs(unl_path: Path) -> int:
    tree = ET.parse(unl_path)
    root = tree.getroot()
    exported_ids = {
        cfg.attrib.get("id", "")
        for cfg in root.findall("./objects/configs/config")
        if (cfg.text or "").strip()
    }
    changed = 0
    for node_el in root.findall("./topology/nodes/node"):
        if node_el.attrib.get("id", "") in exported_ids and node_el.attrib.get("config") != "1":
            node_el.set("config", "1")
            changed += 1
    if changed:
        tree.write(unl_path, encoding="UTF-8", xml_declaration=True)
    return changed


def list_labs_in_commit(commit_ref: str) -> list[Path]:
    proc = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", commit_ref, "labs"],
        cwd=str(REPO_DIR),
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        print(f"[error] Invalid git commit/ref '{commit_ref}':\n{proc.stderr.strip()}")
        sys.exit(1)

    results: list[Path] = []
    for line in proc.stdout.splitlines():
        p = Path(line.strip())
        if p.suffix == ".unl" and p.parts and p.parts[0] == "labs":
            results.append(p.relative_to("labs"))
    return sorted(results)


def read_lab_bytes_from_commit(commit_ref: str, rel_path: Path) -> bytes:
    proc = subprocess.run(
        ["git", "show", f"{commit_ref}:labs/{rel_path.as_posix()}"],
        cwd=str(REPO_DIR),
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", errors="replace").strip())
    return proc.stdout


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Restore EVE-NG lab (.unl) files from repo (or any historical git commit) to /opt/unetlab/labs."
    )
    parser.add_argument(
        "lab",
        nargs="?",
        help="Lab name or relative path (e.g. ccna_test_01 or ccna_test_01.unl). Omit to list available labs.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Restore all .unl labs from the repository (or specified --commit).",
    )
    parser.add_argument(
        "--commit",
        default=None,
        help="Restore from a specific historical git commit/tag/branch without touching your current branch.",
    )
    parser.add_argument(
        "--enable-startup",
        action="store_true",
        help='Set config="1" on nodes that have exported configs so they boot from saved configs.',
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite even if the lab currently has running nodes.",
    )
    parser.add_argument(
        "--tenant",
        type=int,
        default=0,
        help="EVE-NG tenant ID (default: 0 for admin).",
    )
    args = parser.parse_args()

    if args.commit:
        available_rel = list_labs_in_commit(args.commit)
    else:
        available_rel = (
            sorted(p.relative_to(REPO_LABS_DIR) for p in REPO_LABS_DIR.rglob("*.unl"))
            if REPO_LABS_DIR.is_dir()
            else []
        )

    if not available_rel:
        src_desc = f"commit {args.commit}" if args.commit else "repository labs/ directory"
        print(f"[info] No .unl files found in {src_desc}.")
        return 0

    if not args.all and not args.lab:
        hdr = f"Available labs in commit '{args.commit}':" if args.commit else "Available labs in repository:"
        print(hdr)
        for rel in available_rel:
            print(f"  - {rel.as_posix()}")
        print(
            "\nUsage: eveng-restore <lab_name> [--commit <ref>] [--enable-startup]  OR  eveng-restore --all"
        )
        return 0

    targets: list[Path] = []
    if args.all:
        targets = available_rel
    else:
        for rel in available_rel:
            if args.lab in (rel.as_posix(), rel.with_suffix("").as_posix(), rel.stem, rel.name):
                targets.append(rel)

    if not targets:
        print(f"[error] Lab '{args.lab}' not found.")
        return 1

    running_uuids = find_running_lab_uuids(args.tenant)

    for rel in targets:
        dst = EVENG_LABS_DIR / rel
        if args.commit:
            data = read_lab_bytes_from_commit(args.commit, rel)
        else:
            data = (REPO_LABS_DIR / rel).read_bytes()

        incoming_uuid = get_lab_uuid_from_bytes(data)
        existing_uuid = get_lab_uuid_from_bytes(dst.read_bytes()) if dst.exists() else None
        active_uuids = {u for u in (incoming_uuid, existing_uuid) if u and u in running_uuids}
        if active_uuids and not args.force:
            print(
                f"[abort] Refusing to overwrite '{rel.as_posix()}' because it currently has running nodes.\n"
                "Stop all nodes in this lab in EVE-NG first (or re-run with --force)."
            )
            return 2

        ensure_parent_dirs(dst)
        if args.commit:
            dst.write_bytes(data)
        else:
            shutil.copy2(REPO_LABS_DIR / rel, dst)
        os.chmod(dst, 0o644)

        enabled = 0
        if args.enable_startup:
            enabled = enable_startup_configs(dst)
        fix_ownership(dst)

        src_tag = f" (from {args.commit})" if args.commit else ""
        extra = f" (enabled startup-config on {enabled} node(s))" if enabled else ""
        print(f"[restored] {rel.as_posix()}{src_tag} -> {dst}{extra}")

        if args.enable_startup and incoming_uuid:
            tmp_lab_dir = EVENG_TMP_DIR / str(args.tenant) / incoming_uuid
            if tmp_lab_dir.is_dir() and any(tmp_lab_dir.iterdir()):
                print(
                    f"  [note] Existing node runtime disks detected in {tmp_lab_dir}.\n"
                    "         In EVE-NG Web UI, right-click the node -> 'Wipe' before starting "
                    "so it boots from the restored startup-config."
                )

    return 0


if __name__ == "__main__":
    sys.exit(main())
