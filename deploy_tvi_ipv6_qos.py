#!/usr/bin/env python3
"""Back up and apply the reviewed dual-stack configs to an explicit GNS3 project."""
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import re
import sys
import time

sys.dont_write_bytecode = True
import build_tvi_ha as b
from tvi_live_session import LiveSession, arguments
from tvi_vpcs_neighbors import apply_overlay, discover_overlay


def batches(names, nodes, budget, max_nodes=10):
    batch, ram = [], 0
    for name in names:
        required = nodes[name].get("properties", {}).get("ram", 0) or 0
        if budget and required > budget:
            raise ValueError(name + " alone exceeds the memory budget")
        if batch and (len(batch) >= max_nodes or (budget and ram + required > budget)):
            yield batch
            batch, ram = [], 0
        batch.append(name)
        ram += required
    if batch:
        yield batch


def deploy_node(session, args, name, loopbacks):
    node = session.nodes[name]
    if node["node_type"] == "qemu":
        for attempt in range(1, args.attempts + 1):
            try:
                print("WAIT", name, flush=True)
                b.wait_ios_console(session.host, node["console"], timeout=args.boot_wait)
                break
            except (OSError, RuntimeError):
                if attempt == args.attempts:
                    raise
                print("BOOT RETRY", name, attempt, flush=True)
        before = session.backup(name)
        if name == b.CORE and not args.neighbors_only:
            # Remove obsolete marking from the old, disconnected SVI.
            obsolete = [("interface Vlan48", "no interface Vlan48"),
                        ("policy-map TVI-LAN-MARK6", "no policy-map TVI-LAN-MARK6"),
                        ("class-map match-all TVI-VOICE6-SRC", "no class-map TVI-VOICE6-SRC"),
                        ("ipv6 access-list TVI-VOICE6-SRC", "no ipv6 access-list TVI-VOICE6-SRC")]
            cleanup = [command for declaration, command in obsolete if declaration in before]
            if cleanup:
                session.configure(name, cleanup)
        for attempt in range(1, args.attempts + 1):
            try:
                if not args.neighbors_only:
                    b.apply_ios_file(node, session.host, args.config_dir / (name + ".cfg"),
                                     boot_timeout=args.boot_wait)
                apply_overlay(session, name, session.neighbor_overlay.get(name, []))
                break
            except (OSError, RuntimeError) as exc:
                if attempt == args.attempts or str(exc).startswith("IOS từ chối"):
                    raise
                print("RETRY", name, attempt, str(exc), flush=True)
                time.sleep(2)
        output = session.command(name, "show ipv6 interface brief")
        if name in loopbacks and not re.search(r"(?i)2001:db8:", output):
            raise RuntimeError(name + " has no live IPv6 addresses after configuration")
    else:
        before = session.command(name, "show ip")
        (session.out / (name + "-before.txt")).write_text(before)
        for attempt in range(1, args.attempts + 1):
            try:
                b.apply_vpcs_file(node, session.host, args.config_dir / "vpcs" / (name + ".txt"))
                break
            except (OSError, RuntimeError) as exc:
                if attempt == args.attempts or str(exc).startswith("VPCS từ chối"):
                    raise
                print("RETRY", name, attempt, str(exc), flush=True)
                time.sleep(2)
        output = session.command(name, "show ipv6")
        if not re.search(r"(?i)2001:db8:", output):
            raise RuntimeError(name + " has no live IPv6 address after configuration")


def main():
    p = arguments(__doc__)
    p.add_argument("--nodes", nargs="*")
    p.add_argument("--skip", action="append", default=[])
    p.add_argument("--config-dir", type=Path, default=Path("configs"))
    p.add_argument("--attempts", type=int, default=3)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--neighbors-only", action="store_true", help="Refresh/save only the VPCS static-neighbor overlays")
    p.set_defaults(budget_mib=10240)
    args = p.parse_args()
    if not 1 <= args.attempts <= 3:
        p.error("--attempts must be between 1 and 3")
    session = LiveSession(args)
    session.validate_topology()
    _, _, loopbacks = b.configurations(rubric=True, ipv6=True)
    defaults = [*b.AS_ISP, *loopbacks,
                *(name for name, node in session.nodes.items() if node["node_type"] == "vpcs")]
    names = [name for name in (args.nodes if args.nodes is not None else defaults) if name not in args.skip]
    if not names:
        raise ValueError("No deployment targets selected")
    if set(names) - session.nodes.keys():
        raise ValueError("Unknown nodes: " + ", ".join(set(names) - session.nodes.keys()))
    # Refuse to stop any pre-existing running nodes just to make room.
    foreign = [n for n, node in session.nodes.items() if n in names and node.get("status") != "stopped"]
    if foreign:
        raise RuntimeError("Deployment targets must be stopped; already active: " + ", ".join(foreign))
    results = []
    try:
        targets = set(names) if args.nodes is not None or args.skip else None
        session.neighbor_overlay = discover_overlay(session, args.config_dir, targets)
        if args.neighbors_only:
            names = [name for name in names if name in session.neighbor_overlay]
        for group in batches(names, session.nodes, args.budget_mib):
            print("BATCH", ", ".join(group), flush=True)
            session.select(group, wait=False)
            remaining = set(group)
            errors = []
            with ThreadPoolExecutor(max_workers=max(1, min(args.workers, 5))) as pool:
                futures = {pool.submit(deploy_node, session, args, name, loopbacks): name for name in group}
                for future in as_completed(futures):
                    name = futures[future]
                    try:
                        future.result()
                        results.append({"node": name, "result": "PASS"})
                        print("DEPLOY PASS", name, flush=True)
                    except Exception as exc:
                        results.append({"node": name, "result": "FAIL", "error": str(exc)})
                        errors.append((name, exc))
                        print("DEPLOY FAIL", name, type(exc).__name__, flush=True)
                    remaining.remove(name)
                    (session.out / "deployment-progress.json").write_text(json.dumps(results, indent=2))
                    session.power.stop_except(remaining)
            if errors:
                raise RuntimeError("; ".join(name + ": " + str(exc) for name, exc in errors))
            session.power.stop_except(())
        session.save_evidence("deployment", result="PASS", nodes=results)
    except Exception as exc:
        session.save_evidence("deployment", result="FAIL", nodes=results, error=str(exc))
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
