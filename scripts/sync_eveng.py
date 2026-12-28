#!/usr/bin/env python3
"""Sync EVE-NG labs (.unl) and decoded device configs/topology summaries to GitHub."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

EVENG_LABS_DIR = Path("/opt/unetlab/labs")
EVENG_TMP_DIR = Path("/opt/unetlab/tmp")
UNL_WRAPPER = Path("/opt/unetlab/wrappers/unl_wrapper")
REPO_DIR = Path(__file__).resolve().parent.parent
REPO_LABS_DIR = REPO_DIR / "labs"
REPO_CONFIGS_DIR = REPO_DIR / "configs"


def run_cmd(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 120,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=check,
    )


def sanitize_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    return cleaned.strip("_") or "node"


def find_running_lab_uuids(tenant: int) -> set[str]:
    """Detect lab UUIDs that currently have at least one running node process."""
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


def get_lab_uuid(unl_path: Path) -> str | None:
    try:
        root = ET.parse(unl_path).getroot()
        return root.attrib.get("id")
    except Exception:
        return None


def fix_lab_ownership(unl_path: Path) -> None:
    """Keep .unl owned by www-data:www-data so EVE-NG Web UI can always write to it."""
    try:
        import grp
        import pwd

        uid = pwd.getpwnam("www-data").pw_uid
        gid = grp.getgrnam("www-data").gr_gid
        os.chown(unl_path, uid, gid)
    except Exception:
        pass


def export_running_configs(
    unl_files: list[Path], tenant: int, lab_filter: str | None = None
) -> None:
    if not UNL_WRAPPER.exists():
        print(f"[warn] {UNL_WRAPPER} not found, skipping live config export.")
        return

    running_uuids = find_running_lab_uuids(tenant)
    if not running_uuids:
        print("[info] No running EVE-NG nodes detected; syncing saved .unl files as-is.")
        return

    for unl_path in unl_files:
        rel = unl_path.relative_to(EVENG_LABS_DIR)
        if lab_filter and lab_filter not in (str(rel), unl_path.stem, unl_path.name):
            continue
        lab_uuid = get_lab_uuid(unl_path)
        if not lab_uuid or lab_uuid not in running_uuids:
            continue

        print(f"[export] Exporting running-configs for {rel} ...")
        try:
            proc = run_cmd(
                [str(UNL_WRAPPER), "-a", "export", "-T", str(tenant), "-F", str(unl_path)],
                timeout=120,
            )
            fix_lab_ownership(unl_path)
            combined = "\n".join(
                part.strip() for part in (proc.stdout, proc.stderr) if part and part.strip()
            )
            error_lines = [ln for ln in combined.splitlines() if "ERROR:" in ln]
            if proc.returncode != 0:
                print(f"[warn] Export exited with code {proc.returncode} for {rel}:\n{combined}")
            elif error_lines:
                print(
                    f"[warn] Export completed for {rel} with node warnings "
                    "(e.g. node still booting, at initial dialog, or non-default password):"
                )
                for ln in error_lines:
                    print(f"  {ln}")
            else:
                print(f"[export] Done exporting {rel}.")
        except subprocess.TimeoutExpired:
            fix_lab_ownership(unl_path)
            print(f"[warn] Timed out exporting {rel}; continuing with current .unl file.")


def decode_base64_config(raw_b64: str) -> str:
    data = base64.b64decode(raw_b64.strip())
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def render_topology_markdown(root: ET.Element, rel_unl: Path) -> str:
    lab_name = root.attrib.get("name", rel_unl.stem)
    lab_id = root.attrib.get("id", "")
    author = root.attrib.get("author", "")
    version = root.attrib.get("version", "")

    nodes: list[dict[str, str]] = []
    node_map: dict[str, str] = {}
    net_endpoints: dict[str, list[tuple[int, int, str, str]]] = {}

    for node_el in root.findall("./topology/nodes/node"):
        nid = node_el.attrib.get("id", "")
        nname = node_el.attrib.get("name", f"Node{nid}")
        node_map[nid] = nname
        nodes.append(
            {
                "id": nid,
                "name": nname,
                "type": node_el.attrib.get("type", ""),
                "template": node_el.attrib.get("template", ""),
                "image": node_el.attrib.get("image", ""),
                "cpu": node_el.attrib.get("cpu", ""),
                "ram": node_el.attrib.get("ram", ""),
                "ethernet": node_el.attrib.get("ethernet", ""),
                "config": "On" if node_el.attrib.get("config") == "1" else "Off",
            }
        )
        for iface in node_el.findall("./interface"):
            net_id = iface.attrib.get("network_id")
            if not net_id:
                continue
            int_id = int(iface.attrib.get("id", "0") or "0")
            int_name = iface.attrib.get("name", f"eth{int_id}")
            net_endpoints.setdefault(net_id, []).append(
                (int(nid or "0"), int_id, nname, int_name)
            )

    nodes.sort(key=lambda item: int(item["id"] or "0"))

    networks: dict[str, dict[str, str]] = {}
    for net_el in root.findall("./topology/networks/network"):
        net_id = net_el.attrib.get("id", "")
        networks[net_id] = {
            "id": net_id,
            "name": net_el.attrib.get("name", f"Net{net_id}"),
            "type": net_el.attrib.get("type", ""),
        }

    exported_ids = {
        cfg.attrib.get("id", "")
        for cfg in root.findall("./objects/configs/config")
        if (cfg.text or "").strip()
    }

    lines = [
        f"# Lab: {lab_name}",
        "",
        f"- **Source**: `labs/{rel_unl.as_posix()}`",
        f"- **Lab ID**: `{lab_id}`",
    ]
    if author:
        lines.append(f"- **Author**: `{author}`")
    if version:
        lines.append(f"- **Version**: `{version}`")

    lines.extend(
        [
            "",
            "## Nodes",
            "",
            "| ID | Name | Template | Image | CPU | RAM (MB) | Ethernets | Startup Config | Exported CFG |",
            "|---:|------|----------|-------|----:|---------:|----------:|:--------------:|:------------:|",
        ]
    )
    for n in nodes:
        has_cfg = "Yes" if n["id"] in exported_ids else "No"
        lines.append(
            f"| {n['id']} | {n['name']} | `{n['template']}` | `{n['image']}` | "
            f"{n['cpu']} | {n['ram']} | {n['ethernet']} | {n['config']} | {has_cfg} |"
        )

    lines.extend(["", "## Links & Networks", ""])
    all_net_ids = sorted(
        set(networks.keys()) | set(net_endpoints.keys()),
        key=lambda x: int(x or "0"),
    )
    if not all_net_ids:
        lines.append("_No links or networks defined._")
    else:
        lines.append("| Network ID | Type | Connection |")
        lines.append("|---:|------|------------|")
        for net_id in all_net_ids:
            net_info = networks.get(net_id, {"name": f"Net{net_id}", "type": "bridge"})
            net_type = net_info["type"] or "bridge"
            net_name = net_info["name"]
            eps = sorted(net_endpoints.get(net_id, []))
            if net_type == "bridge" and len(eps) == 2:
                a, b = eps
                conn = f"`{a[2]}` ({a[3]}) `<--->` `{b[2]}` ({b[3]})"
            elif eps:
                ep_str = ", ".join(f"`{e[2]}` ({e[3]})" for e in eps)
                conn = f"{ep_str} `--->` **{net_name}** (`{net_type}`)"
            else:
                conn = f"**{net_name}** (`{net_type}`, unconnected)"
            lines.append(f"| {net_id} | `{net_type}` | {conn} |")

    lines.append("")
    return "\n".join(lines)


def sync_labs_and_configs(unl_files: list[Path]) -> None:
    REPO_LABS_DIR.mkdir(parents=True, exist_ok=True)
    REPO_CONFIGS_DIR.mkdir(parents=True, exist_ok=True)

    expected_lab_files: set[Path] = set()
    expected_cfg_files: set[Path] = set()

    for src_unl in unl_files:
        rel_unl = src_unl.relative_to(EVENG_LABS_DIR)
        dst_unl = REPO_LABS_DIR / rel_unl
        dst_unl.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_unl, dst_unl)
        expected_lab_files.add(dst_unl.resolve())

        cfg_dir = REPO_CONFIGS_DIR / rel_unl.with_suffix("")
        cfg_dir.mkdir(parents=True, exist_ok=True)

        try:
            root = ET.parse(src_unl).getroot()
        except Exception as exc:
            print(f"[warn] Failed to parse XML for {rel_unl}: {exc}")
            continue

        topo_md = cfg_dir / "TOPOLOGY.md"
        topo_md.write_text(render_topology_markdown(root, rel_unl), encoding="utf-8")
        expected_cfg_files.add(topo_md.resolve())

        node_names: dict[str, str] = {}
        for node_el in root.findall("./topology/nodes/node"):
            nid = node_el.attrib.get("id", "")
            node_names[nid] = node_el.attrib.get("name", f"node{nid}")

        for cfg_el in root.findall("./objects/configs/config"):
            cid = cfg_el.attrib.get("id", "")
            raw = (cfg_el.text or "").strip()
            if not cid or not raw:
                continue
            try:
                decoded = decode_base64_config(raw)
            except Exception as exc:
                print(f"[warn] Failed to decode config id={cid} in {rel_unl}: {exc}")
                continue

            prefix = f"{int(cid):02d}" if cid.isdigit() else sanitize_name(cid)
            nname = sanitize_name(node_names.get(cid, f"node{cid}"))
            cfg_file = cfg_dir / f"{prefix}_{nname}.cfg"
            cfg_file.write_text(decoded, encoding="utf-8")
            expected_cfg_files.add(cfg_file.resolve())

    # Remove stale files in labs/ and configs/
    for base_dir, expected in (
        (REPO_LABS_DIR, expected_lab_files),
        (REPO_CONFIGS_DIR, expected_cfg_files),
    ):
        for path in sorted(base_dir.rglob("*"), reverse=True):
            if path.is_file() and path.resolve() not in expected:
                path.unlink()
            elif path.is_dir() and path != base_dir:
                try:
                    path.rmdir()
                except OSError:
                    pass


def build_commit_message(status_lines: list[str], custom_msg: str | None) -> str:
    if custom_msg:
        return custom_msg

    changed_labs: set[str] = set()
    changed_cfgs: list[str] = []
    for line in status_lines:
        path_part = line[3:].strip().strip('"')
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip('"')
        p = Path(path_part)
        if p.parts and p.parts[0] == "labs":
            changed_labs.add(p.stem)
        elif p.parts and p.parts[0] == "configs":
            if len(p.parts) >= 2:
                changed_labs.add(p.parts[1])
            if p.suffix == ".cfg":
                changed_cfgs.append(p.name)

    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    if changed_labs:
        labs_str = ", ".join(sorted(changed_labs))
        if changed_cfgs:
            cfgs_str = ", ".join(sorted(set(changed_cfgs))[:6])
            return f"sync({labs_str}): update {cfgs_str} [{ts}]"
        return f"sync({labs_str}): update topology [{ts}]"
    return f"sync: update EVE-NG repository [{ts}]"


def git_commit_and_push(custom_msg: str | None, push: bool) -> int:
    run_cmd(["git", "add", "-A"], cwd=REPO_DIR, check=True)
    status = run_cmd(["git", "status", "--porcelain"], cwd=REPO_DIR, check=True)
    status_lines = [ln for ln in status.stdout.splitlines() if ln.strip()]

    branch_proc = run_cmd(
        ["git", "symbolic-ref", "--short", "HEAD"], cwd=REPO_DIR, check=False
    )
    branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "main"
    branch = branch or "main"

    if status_lines:
        msg = build_commit_message(status_lines, custom_msg)
        print(f"[git] Committing changes:\n  {msg}")
        for ln in status_lines:
            print(f"  {ln}")
        commit = run_cmd(["git", "commit", "-m", msg], cwd=REPO_DIR)
        if commit.returncode != 0:
            print(f"[error] git commit failed:\n{commit.stderr or commit.stdout}")
            return commit.returncode
    else:
        print("[git] No local file changes to commit.")

    if push:
        print(f"[git] Pushing branch '{branch}' to origin ...")
        p = run_cmd(["git", "push", "-u", "origin", branch], cwd=REPO_DIR, timeout=60)
        if p.returncode != 0:
            print(f"[error] git push failed:\n{p.stderr or p.stdout}")
            return p.returncode
        out = (p.stderr or p.stdout).strip()
        if out:
            print(out)
        print("[done] Synced to GitHub successfully.")
    else:
        print("[done] Local sync complete (--no-push).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export EVE-NG running configs, extract readable configs, and sync to GitHub."
    )
    parser.add_argument(
        "message",
        nargs="?",
        default=None,
        help="Optional git commit message (shortcut for -m).",
    )
    parser.add_argument("-m", "--message", dest="msg_opt", help="Git commit message.")
    parser.add_argument(
        "--no-export",
        action="store_true",
        help="Skip exporting live running-configs from running nodes.",
    )
    parser.add_argument(
        "--no-push",
        action="store_true",
        help="Commit locally without pushing to GitHub.",
    )
    parser.add_argument(
        "--tenant",
        type=int,
        default=0,
        help="EVE-NG tenant ID (default: 0 for admin).",
    )
    parser.add_argument(
        "--lab",
        default=None,
        help="Only live-export a specific lab name (all .unl files are still synced).",
    )
    args = parser.parse_args()

    if not EVENG_LABS_DIR.is_dir():
        print(f"[error] EVE-NG labs directory not found: {EVENG_LABS_DIR}")
        return 1

    unl_files = sorted(EVENG_LABS_DIR.rglob("*.unl"))
    if not args.no_export:
        export_running_configs(unl_files, tenant=args.tenant, lab_filter=args.lab)

    sync_labs_and_configs(unl_files)
    commit_msg = args.msg_opt or args.message
    return git_commit_and_push(commit_msg, push=not args.no_push)


if __name__ == "__main__":
    sys.exit(main())
