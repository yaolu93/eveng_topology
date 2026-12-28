#!/usr/bin/env python3
"""Restore EVE-NG .unl lab files from this Git repository back into /opt/unetlab/labs."""

from __future__ import annotations

import argparse
import grp
import os
import pwd
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

EVENG_LABS_DIR = Path("/opt/unetlab/labs")
REPO_DIR = Path(__file__).resolve().parent.parent
REPO_LABS_DIR = REPO_DIR / "labs"


def fix_ownership(path: Path) -> None:
    try:
        uid = pwd.getpwnam("www-data").pw_uid
        gid = grp.getgrnam("www-data").gr_gid
        os.chown(path, uid, gid)
    except Exception:
        pass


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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Restore EVE-NG lab (.unl) files from repo to /opt/unetlab/labs."
    )
    parser.add_argument(
        "lab",
        nargs="?",
        help="Lab name or relative path (e.g. ccna_01 or ccna_01.unl). Omit to list available labs.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Restore all .unl labs from the repository.",
    )
    parser.add_argument(
        "--enable-startup",
        action="store_true",
        help='Set config="1" on nodes that have exported configs so they boot from saved configs (wipe node in EVE-NG first if it has an existing disk).',
    )
    args = parser.parse_args()

    available = sorted(REPO_LABS_DIR.rglob("*.unl"))
    if not available:
        print("[info] No .unl files found in repository labs/ directory.")
        return 0

    if not args.all and not args.lab:
        print("Available labs in repository:")
        for p in available:
            print(f"  - {p.relative_to(REPO_LABS_DIR)}")
        print("\nUsage: eveng-restore <lab_name> [--enable-startup]  OR  eveng-restore --all")
        return 0

    targets: list[Path] = []
    if args.all:
        targets = available
    else:
        for p in available:
            rel = p.relative_to(REPO_LABS_DIR)
            if args.lab in (str(rel), p.stem, p.name):
                targets.append(p)

    if not targets:
        print(f"[error] Lab '{args.lab}' not found in {REPO_LABS_DIR}")
        return 1

    for src in targets:
        rel = src.relative_to(REPO_LABS_DIR)
        dst = EVENG_LABS_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        os.chmod(dst, 0o644)
        enabled = 0
        if args.enable_startup:
            enabled = enable_startup_configs(dst)
        fix_ownership(dst)
        extra = f" (enabled startup-config on {enabled} node(s))" if enabled else ""
        print(f"[restored] {rel} -> {dst}{extra}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
