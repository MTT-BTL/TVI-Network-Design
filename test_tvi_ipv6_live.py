#!/usr/bin/env python3
"""Small, reversible IPv6 checks against an already configured dev-ipv6 lab."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
from datetime import datetime, timezone

import build_tvi_ha as b

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="backslashreplace")

PROJECT_ID = "e280e0e3-086a-4e41-9128-cfab1c1af2ea"
PROJECT_NAME = "dev-ipv6"
CASES = {
    "gateway": ("HCM-FIN-1", "HCM-ASW-FIN", "HCMC-DIST-SW01"),
    "ospfv3": ("HCMC-DIST-SW01", "HCMC-CORE-SW01"),
    "provider-bgp": ("HCMC-EDGE-RTR01", "ISP-A"),
}


def _ios(node, host, command):
    deadline = time.monotonic() + 80
    with b._connect_telnet(host, node["console"], deadline) as conn:
        raw = bytearray()
        b._enter_ios_enable(conn, raw, deadline)
        b._ios_exec(conn, raw, "terminal length 0", b._IOS_EXEC_PROMPT_RE, deadline)
        return b._ios_exec(conn, raw, command, b._IOS_EXEC_PROMPT_RE, deadline, handle_more=True)


def _vpcs(node, host, command):
    deadline = time.monotonic() + 30
    with b._connect_telnet(host, node["console"], deadline) as conn:
        raw = bytearray()
        b._vpcs_exec(conn, raw, None, deadline)
        return b._vpcs_exec(conn, raw, command, deadline)


def _has_reply(output, target):
    return bool(re.search(r"(?i)" + re.escape(target) + r"\s+(?:icmp6_seq=\d+|icmp_seq=\d+|is alive)", output)
                or re.search(r"(?i)bytes from\s+" + re.escape(target), output))


def run_case(api, path, case, host, budget):
    required = CASES[case]
    power = b.LabPower(api, path)
    data = {"case": case, "project": PROJECT_NAME, "project_id": PROJECT_ID,
            "started_at_utc": datetime.now(timezone.utc).isoformat(), "nodes": list(required), "commands": {}}
    try:
        nodes = power.select(required, budget, pause=2)
        for name in required:
            node = nodes[name]
            if node.get("node_type") == "qemu":
                b.wait_ios_console(host, node["console"], timeout=240)
        nodes = power.snapshot()
        if case == "gateway":
            host_node = nodes["HCM-FIN-1"]
            vlan = next(z for z in b.ZONES if z.site == "HCM" and z.label == "FIN")
            prefix = b.ipv6_zone_prefix(vlan)
            physical = prefix.network_address + 2
            virtual = prefix.network_address + 1
            data["commands"]["host_ipv6"] = _vpcs(host_node, host, "show ipv6")
            if str(prefix.network_address + 6) not in data["commands"]["host_ipv6"]:
                raise RuntimeError("HCM-FIN-1 show ipv6 does not contain its planned static address")
            data["commands"]["HCMC-DIST-SW01_interfaces"] = _ios(nodes["HCMC-DIST-SW01"], host, "show ipv6 interface brief")
            data["commands"]["HCMC-DIST-SW01_hsrp"] = _ios(nodes["HCMC-DIST-SW01"], host, "show standby")
            data["commands"]["HCMC-DIST-SW01_fin_svi"] = _ios(nodes["HCMC-DIST-SW01"], host, "show running-config interface Vlan11")
            data["commands"]["ping_physical_gateway"] = _vpcs(host_node, host, f"ping {physical} -c 2")
            data["commands"]["ping_virtual_gateway"] = _vpcs(host_node, host, f"ping {virtual} -c 2")
            data["commands"]["HCMC-DIST-SW01_neighbors"] = _ios(nodes["HCMC-DIST-SW01"], host, "show ipv6 neighbors")
            if not _has_reply(data["commands"]["ping_physical_gateway"], str(physical)):
                raise RuntimeError("IPv6 ping to the physical FIN SVI did not reply: " + data["commands"]["ping_physical_gateway"][-500:])
            if not _has_reply(data["commands"]["ping_virtual_gateway"], str(virtual)):
                raise RuntimeError("IPv6 ping to the HSRP FIN virtual address did not reply: " + data["commands"]["ping_virtual_gateway"][-300:] +
                                   " ; HSRP=" + data["commands"]["HCMC-DIST-SW01_hsrp"][-1200:])
        elif case == "ospfv3":
            for name in required:
                data["commands"][name + "_ospfv3_neighbors"] = _ios(nodes[name], host, "show ipv6 ospf neighbor")
                data["commands"][name + "_ospfv3_routes"] = _ios(nodes[name], host, "show ipv6 route ospf")
            if not any(re.search(r"(?i)full", value) for key, value in data["commands"].items() if "neighbors" in key):
                raise RuntimeError("No FULL OSPFv3 adjacency observed for the selected HCM link")
        elif case == "provider-bgp":
            for name in required:
                data["commands"][name + "_bgp_ipv6"] = _ios(nodes[name], host, "show bgp ipv6 unicast summary")
            if not any(re.search(r"\bEstablished\b|\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+\d+\s+\d+\s+\S+\s+\S+\s+\d+\s+\d+", value, re.I)
                       for value in data["commands"].values()):
                # IOS 15 commonly shows the received-prefix count in the final column.
                if not any(re.search(r"(?m)^\s*2001:db8:101:10::1\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+\d+", value)
                           for value in data["commands"].values()):
                    raise RuntimeError("No IPv6 BGP neighbor summary row found")
        filename = _save_evidence(case, data)
        print("PASS", case, "evidence", filename.resolve())
        return True
    except Exception as exc:
        data["error"] = f"{type(exc).__name__}: {exc}"
        filename = _save_evidence(case, data)
        print("FAIL", case, "evidence", filename.resolve())
        raise
    finally:
        power.stop_except(())


def _save_evidence(case, data):
    out = Path("verification/ipv6/live-tests")
    out.mkdir(parents=True, exist_ok=True)
    filename = out / f"{case}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    filename.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return filename


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="10.8.0.1")
    parser.add_argument("--port", type=int, default=3080)
    parser.add_argument("--console-host")
    parser.add_argument("--project-id", default=PROJECT_ID)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--budget-mib", type=int, default=4096)
    parser.add_argument("--user", default="admin")
    parser.add_argument("--password", default=os.getenv("GNS3_PASSWORD", "admin"))
    parser.add_argument("--token", default=os.getenv("GNS3_TOKEN"))
    args = parser.parse_args()
    api = b.GNS3Client(args.host, args.port, args.user, args.password, args.token, api_version="auto")
    project = api.req("GET", "/projects/" + args.project_id)
    if project.get("name") != PROJECT_NAME or project.get("project_id") != PROJECT_ID:
        raise RuntimeError("Refusing to test a project other than the verified dev-ipv6 UUID")
    if project.get("status") != "opened":
        raise RuntimeError("Open dev-ipv6 in GNS3 before running these live checks")
    return 0 if run_case(api, "/projects/" + args.project_id, args.case,
                         args.console_host or args.host, args.budget_mib) else 1


if __name__ == "__main__":
    raise SystemExit(main())
