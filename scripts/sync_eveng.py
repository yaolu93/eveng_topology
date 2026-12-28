#!/usr/bin/env python3
"""Sync EVE-NG labs (.unl) and decoded device configs/topology summaries to GitHub."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import difflib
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

# Volatile Cisco IOS/IOS-XE comment lines that change without any real config edit.
VOLATILE_CFG_LINE_PATTERNS = (
    re.compile(r"^!\s*Last configuration change at\b.*$"),
    re.compile(r"^!\s*NVRAM config last updated at\b.*$"),
)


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
) -> list[str]:
    """Export live running-configs for running labs. Returns a list of error summaries."""
    errors: list[str] = []
    if not UNL_WRAPPER.exists():
        print(f"[warn] {UNL_WRAPPER} not found, skipping live config export.")
        return errors

    running_uuids = find_running_lab_uuids(tenant)
    if not running_uuids:
        print("[info] No running EVE-NG nodes detected; syncing saved .unl files as-is.")
        return errors

    for unl_path in unl_files:
        rel = unl_path.relative_to(EVENG_LABS_DIR)
        if lab_filter and lab_filter not in (
            rel.as_posix(),
            rel.with_suffix("").as_posix(),
            unl_path.stem,
            unl_path.name,
        ):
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
                msg = f"{rel}: exit {proc.returncode}: {combined}"
                errors.append(msg)
                print(f"[error] Export failed for {rel} (exit {proc.returncode}):\n{combined}")
            elif error_lines:
                msg = f"{rel}: " + " | ".join(error_lines)
                errors.append(msg)
                print(
                    f"[error] One or more nodes failed to export in {rel} "
                    "(e.g. non-default console/enable password, still booting, or at initial dialog):"
                )
                for ln in error_lines:
                    print(f"  {ln}")
            else:
                print(f"[export] Done exporting {rel}.")
        except subprocess.TimeoutExpired:
            fix_lab_ownership(unl_path)
            msg = f"{rel}: timed out after 120s"
            errors.append(msg)
            print(f"[error] Timed out exporting {rel}.")

    return errors


def normalize_config_text(text: str, strip_volatile: bool = True) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if strip_volatile:
        kept_lines = [
            ln
            for ln in text.split("\n")
            if not any(pat.match(ln) for pat in VOLATILE_CFG_LINE_PATTERNS)
        ]
        text = "\n".join(kept_lines)
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def decode_base64_config(raw_b64: str, strip_volatile: bool = True) -> str:
    data = base64.b64decode(raw_b64.strip())
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return normalize_config_text(text, strip_volatile=strip_volatile)


def unl_semantic_signature(unl_path: Path, strip_volatile: bool = True) -> str | None:
    """Return a canonical string representing the .unl excluding volatile config timestamps."""
    try:
        root = ET.parse(unl_path).getroot()
    except Exception:
        return None

    for cfg_el in root.findall("./objects/configs/config"):
        raw = (cfg_el.text or "").strip()
        if not raw:
            continue
        try:
            cfg_el.text = decode_base64_config(raw, strip_volatile=strip_volatile)
        except Exception:
            pass
    return ET.tostring(root, encoding="unicode")


def render_topology_markdown(root: ET.Element, rel_unl: Path) -> str:
    lab_name = root.attrib.get("name", rel_unl.stem)
    lab_id = root.attrib.get("id", "")
    author = root.attrib.get("author", "")
    version = root.attrib.get("version", "")

    nodes: list[dict[str, str]] = []
    net_endpoints: dict[str, list[tuple[int, int, str, str]]] = {}

    for node_el in root.findall("./topology/nodes/node"):
        nid = node_el.attrib.get("id", "")
        nname = node_el.attrib.get("name", f"Node{nid}")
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


def build_desired_configs(
    unl_files: list[Path], strip_volatile: bool = True
) -> dict[Path, str]:
    """Build mapping of desired repo-relative config paths -> UTF-8 text."""
    desired: dict[Path, str] = {}
    for src_unl in unl_files:
        rel_unl = src_unl.relative_to(EVENG_LABS_DIR)
        rel_cfg_dir = Path("configs") / rel_unl.with_suffix("")

        try:
            root = ET.parse(src_unl).getroot()
        except Exception as exc:
            print(f"[warn] Failed to parse XML for {rel_unl}: {exc}")
            continue

        desired[rel_cfg_dir / "TOPOLOGY.md"] = render_topology_markdown(root, rel_unl)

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
                decoded = decode_base64_config(raw, strip_volatile=strip_volatile)
            except Exception as exc:
                print(f"[warn] Failed to decode config id={cid} in {rel_unl}: {exc}")
                continue

            prefix = f"{int(cid):02d}" if cid.isdigit() else sanitize_name(cid)
            nname = sanitize_name(node_names.get(cid, f"node{cid}"))
            desired[rel_cfg_dir / f"{prefix}_{nname}.cfg"] = decoded

    return desired


def preview_dry_run(unl_files: list[Path], strip_volatile: bool = True) -> int:
    """Preview all topology and config diffs without touching repository files."""
    desired_cfgs = build_desired_configs(unl_files, strip_volatile=strip_volatile)
    existing_cfgs: dict[Path, str] = {}
    if REPO_CONFIGS_DIR.is_dir():
        for p in sorted(REPO_CONFIGS_DIR.rglob("*")):
            if p.is_file():
                existing_cfgs[p.relative_to(REPO_DIR)] = p.read_text(
                    encoding="utf-8", errors="replace"
                )

    expected_labs = {Path("labs") / p.relative_to(EVENG_LABS_DIR): p for p in unl_files}
    existing_labs = (
        {p.relative_to(REPO_DIR): p for p in sorted(REPO_LABS_DIR.rglob("*.unl"))}
        if REPO_LABS_DIR.is_dir()
        else {}
    )

    lab_changes: list[str] = []
    for rel_lab, src_unl in sorted(expected_labs.items()):
        if rel_lab not in existing_labs:
            lab_changes.append(f"  A  {rel_lab.as_posix()}")
        else:
            old_sig = unl_semantic_signature(existing_labs[rel_lab], strip_volatile)
            new_sig = unl_semantic_signature(src_unl, strip_volatile)
            if old_sig != new_sig:
                lab_changes.append(f"  M  {rel_lab.as_posix()}")
    for rel_lab in sorted(set(existing_labs.keys()) - set(expected_labs.keys())):
        lab_changes.append(f"  D  {rel_lab.as_posix()}")

    all_cfg_keys = sorted(set(existing_cfgs.keys()) | set(desired_cfgs.keys()))
    cfg_diffs: list[str] = []
    for key in all_cfg_keys:
        old_txt = existing_cfgs.get(key)
        new_txt = desired_cfgs.get(key)
        if old_txt == new_txt:
            continue
        diff_lines = list(
            difflib.unified_diff(
                (old_txt or "").splitlines(),
                (new_txt or "").splitlines(),
                fromfile=f"a/{key.as_posix()}" if old_txt is not None else "/dev/null",
                tofile=f"b/{key.as_posix()}" if new_txt is not None else "/dev/null",
                lineterm="",
                n=3,
            )
        )
        cfg_diffs.append("\n".join(diff_lines))

    if not lab_changes and not cfg_diffs:
        print("[dry-run] No substantive topology or config changes detected.")
        return 0

    print("[dry-run] Planned changes (repository files were NOT modified):")
    for line in lab_changes:
        print(line)
    if cfg_diffs:
        print("\n--- Config & Topology Diff ---")
        print("\n\n".join(cfg_diffs))
    return 0


def sync_labs_and_configs(unl_files: list[Path], strip_volatile: bool = True) -> None:
    REPO_LABS_DIR.mkdir(parents=True, exist_ok=True)
    REPO_CONFIGS_DIR.mkdir(parents=True, exist_ok=True)

    expected_lab_files: set[Path] = set()
    for src_unl in unl_files:
        rel_unl = src_unl.relative_to(EVENG_LABS_DIR)
        dst_unl = REPO_LABS_DIR / rel_unl
        dst_unl.parent.mkdir(parents=True, exist_ok=True)
        expected_lab_files.add(dst_unl.resolve())

        # Skip overwriting .unl if only volatile timestamp lines inside embedded configs changed.
        if dst_unl.exists():
            old_sig = unl_semantic_signature(dst_unl, strip_volatile=strip_volatile)
            new_sig = unl_semantic_signature(src_unl, strip_volatile=strip_volatile)
            if old_sig is not None and old_sig == new_sig:
                continue

        shutil.copy2(src_unl, dst_unl)

    desired_cfgs = build_desired_configs(unl_files, strip_volatile=strip_volatile)
    expected_cfg_files: set[Path] = set()
    for rel_path, content in desired_cfgs.items():
        dst_cfg = REPO_DIR / rel_path
        dst_cfg.parent.mkdir(parents=True, exist_ok=True)
        if not dst_cfg.exists() or dst_cfg.read_text(encoding="utf-8", errors="replace") != content:
            dst_cfg.write_text(content, encoding="utf-8")
        expected_cfg_files.add(dst_cfg.resolve())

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


def parse_porcelain_line(line: str) -> tuple[str, str, str | None]:
    """Return (status_code, path, old_path_if_renamed)."""
    code = line[:2].strip()
    rest = line[3:].strip()
    if " -> " in rest:
        old_p, new_p = rest.split(" -> ", 1)
        return code, new_p.strip('"'), old_p.strip('"')
    return code, rest.strip('"'), None


def build_commit_message(status_lines: list[str], custom_msg: str | None) -> str:
    if custom_msg:
        return custom_msg

    changed_labs: set[str] = set()
    changed_cfgs: list[str] = []
    renamed_labs: list[str] = []

    for line in status_lines:
        code, path_str, old_path_str = parse_porcelain_line(line)
        p = Path(path_str)
        is_pure_rename = code.startswith("R")

        if p.parts and p.parts[0] == "labs":
            lab_rel = p.relative_to("labs").with_suffix("").as_posix()
            changed_labs.add(lab_rel)
            if is_pure_rename and old_path_str:
                old_lab = Path(old_path_str).relative_to("labs").with_suffix("").as_posix()
                renamed_labs.append(f"{old_lab} -> {lab_rel}")
        elif p.parts and p.parts[0] == "configs":
            if len(p.parts) >= 3:
                lab_rel = p.parent.relative_to("configs").as_posix()
                changed_labs.add(lab_rel)
            if p.suffix == ".cfg" and not is_pure_rename:
                changed_cfgs.append(p.name)

    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    if renamed_labs and not changed_cfgs:
        ren_str = ", ".join(sorted(set(renamed_labs))[:3])
        return f"sync: rename {ren_str} [{ts}]"
    if changed_labs:
        labs_str = ", ".join(sorted(changed_labs))
        if changed_cfgs:
            cfgs_str = ", ".join(sorted(set(changed_cfgs))[:6])
            return f"sync({labs_str}): update {cfgs_str} [{ts}]"
        return f"sync({labs_str}): update topology [{ts}]"
    return f"sync: update EVE-NG repository [{ts}]"


def sync_with_remote(branch: str) -> int:
    """Fetch origin and rebase if remote branch has new commits, then push."""
    fetch = run_cmd(["git", "fetch", "origin", branch], cwd=REPO_DIR, timeout=60)
    if fetch.returncode == 0:
        ahead_check = run_cmd(
            ["git", "rev-list", "--count", f"HEAD..origin/{branch}"],
            cwd=REPO_DIR,
            check=False,
        )
        remote_ahead = (
            int(ahead_check.stdout.strip())
            if ahead_check.returncode == 0 and ahead_check.stdout.strip().isdigit()
            else 0
        )
        if remote_ahead > 0:
            print(
                f"[git] Remote origin/{branch} has {remote_ahead} newer commit(s); "
                "rebasing local changes on top ..."
            )
            rb = run_cmd(
                ["git", "pull", "--rebase", "origin", branch], cwd=REPO_DIR, timeout=60
            )
            if rb.returncode != 0:
                run_cmd(["git", "rebase", "--abort"], cwd=REPO_DIR, check=False)
                print(
                    "[error] Automatic rebase hit a conflict and was aborted cleanly.\n"
                    f"Run `cd {REPO_DIR} && git pull --rebase origin {branch}` to resolve manually.\n"
                    f"{rb.stderr or rb.stdout}"
                )
                return rb.returncode

    print(f"[git] Pushing branch '{branch}' to origin ...")
    p = run_cmd(["git", "push", "-u", "origin", branch], cwd=REPO_DIR, timeout=60)
    if p.returncode != 0:
        print(f"[error] git push failed:\n{p.stderr or p.stdout}")
        return p.returncode
    out = (p.stderr or p.stdout).strip()
    if out:
        print(out)
    print("[done] Synced to GitHub successfully.")
    return 0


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
        return sync_with_remote(branch)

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
        "--dry-run",
        action="store_true",
        help="Preview topology and config diffs without modifying the git repo or pushing.",
    )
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
        "--force",
        action="store_true",
        help="Continue committing/pushing even if one or more running nodes fail live config export.",
    )
    parser.add_argument(
        "--keep-timestamps",
        action="store_true",
        help="Keep volatile Cisco '! Last configuration change at ...' timestamp lines.",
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
        export_errors = export_running_configs(
            unl_files, tenant=args.tenant, lab_filter=args.lab
        )
        if export_errors and not args.force and not args.dry_run:
            print(
                "\n[abort] Sync aborted because live config export failed on one or more nodes.\n"
                "Options:\n"
                "  1. Fix the node state (or export via EVE-NG Web UI 'Export all CFGs') and retry;\n"
                "  2. Run `eveng-sync --no-export` if you already exported in Web UI;\n"
                "  3. Run `eveng-sync --force` to commit anyway with existing saved configs."
            )
            return 2

    strip_volatile = not args.keep_timestamps
    if args.dry_run:
        return preview_dry_run(unl_files, strip_volatile=strip_volatile)

    sync_labs_and_configs(unl_files, strip_volatile=strip_volatile)
    commit_msg = args.msg_opt or args.message
    return git_commit_and_push(commit_msg, push=not args.no_push)


if __name__ == "__main__":
    sys.exit(main())
