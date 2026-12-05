"""Project-specific static neighbors for VPCS's unicast NDP limitation.

Keep simulator MAC addresses out of the portable base configurations. Discover
them from the selected project's consoles and save an auditable IOS overlay.
"""
import json
import re

import build_tvi_ha as b


def bindings():
    specs, _ = b.topology("ios", False)
    rows = []
    for z in b.ZONES:
        primary = b.home(z)
        gateways = (primary,) if z.parent == b.LEAF else (primary, b.second(primary))
        for gateway in gateways:
            iface = b.cli_port(specs, gateway, z.uplink) if z.label == "DMZ" else f"Vlan{z.vlan}"
            rows.extend({"host": host, "gateway": gateway, "interface": iface,
                         "address": str(b.ipv6_zone_prefix(z).network_address + offset)}
                        for host, offset in z.hosts.items())
    rows.append({"host": b.EXT, "gateway": "ISP-A", "interface": b.cli_port(specs, "ISP-A", 3),
                 "address": "2001:db8:ffff:1::a"})
    return rows


def mac_from_output(output):
    match = re.search(r"(?im)^MAC\s*:\s*([0-9a-f]{2}(?::[0-9a-f]{2}){5})\s*$", output)
    if not match:
        raise ValueError("VPCS did not report a valid MAC address")
    compact = match[1].replace(":", "").lower()
    if int(compact[:2], 16) & 1 or int(compact, 16) == 0:
        raise ValueError("VPCS reported a non-unicast MAC address")
    return ".".join(compact[i:i + 4] for i in (0, 4, 8))


def overlay_commands(rows, macs):
    result = {}
    for row in rows:
        command = f"ipv6 neighbor {row['address']} {row['interface']} {macs[row['host']]}"
        result.setdefault(row["gateway"], []).append(command)
    return result


def discover_overlay(session, config_dir, gateways=None):
    rows = [row for row in bindings() if gateways is None or row["gateway"] in gateways]
    hosts = list(dict.fromkeys(row["host"] for row in rows))
    macs = {}
    # VPCS consume no QEMU memory; cap each discovery batch at ten nodes.
    for offset in range(0, len(hosts), 10):
        group = hosts[offset:offset + 10]
        session.select(group)
        remaining = set(group)
        for host in group:
            macs[host] = mac_from_output(session.command(host, "show ip"))
            print("NDP MAC", host, macs[host], flush=True)
            remaining.remove(host)
            session.power.stop_except(remaining)
    if len(set(macs.values())) != len(macs):
        raise ValueError("Duplicate VPCS MAC addresses in the selected project")
    commands = overlay_commands(rows, macs)
    folder = config_dir / "vpcs-neighbors"
    folder.mkdir(parents=True, exist_ok=True)
    for name, lines in commands.items():
        (folder / (name + ".cfg")).write_text(
            "! VPCS compatibility overlay for project " + session.args.project_id + "\n" +
            "\n".join(lines) + "\n")
    inventory = {"project_id": session.args.project_id,
                 "hosts": {host: {"node_id": session.nodes[host]["node_id"], "mac": mac}
                           for host, mac in macs.items()},
                 "bindings": rows, "commands": commands}
    (folder / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    session.evidence["vpcs_neighbor_overlay"] = inventory
    return commands


def apply_overlay(session, name, commands):
    if not commands:
        return
    session.configure(name, commands, save=True)
    startup = session.command(name, "show startup-config")
    missing = [command for command in commands if not b._startup_contains_command(startup, command)]
    if missing:
        raise RuntimeError(name + " did not persist its VPCS neighbors: " + "; ".join(missing))
    print("NDP SAVED", name, len(commands), flush=True)
