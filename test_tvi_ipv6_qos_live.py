#!/usr/bin/env python3
"""Verify dual-stack pings, IPv6 ACL failover and voice QoS on a supplied UUID."""
import ipaddress
import json
import re
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import build_tvi_ha as b
from tvi_live_session import LiveSession, arguments


def zone(site, label):
    return next(z for z in b.ZONES if z.site == site and z.label == label)


def endpoint(z, v6=True):
    host, offset = next(iter(z.hosts.items()))
    network = b.ipv6_zone_prefix(z) if v6 else ipaddress.ip_network(z.subnet)
    return host, str(network.network_address + offset)


def has_reply(output, target):
    for line in output.splitlines():
        if target.casefold() in line.casefold() and not re.search(r"timeout|unreachable|ICMP\s+type", line, re.I):
            if re.search(r"bytes from|time\s*[=<]|ttl[= ]|hlim[= ]|is alive", line, re.I):
                return True
    match = re.search(r"Success rate is (\d+) percent", output)
    return bool(match and int(match[1]) > 0)


def ping(s, source, destination, expect=True, count=3):
    cmd = (f"ping {destination} -c {count} -i 2000 -w 5000" if s.nodes[source]["node_type"] == "vpcs" else
           f"ping {'ipv6 ' if ':' in destination else ''}{destination} repeat {count} timeout 2")
    output = ""
    for attempt in range(1, s.args.attempts + 1):
        output = s.command(source, cmd, timeout=max(60, count * 8))
        reply = has_reply(output, destination)
        stable = (bool(re.search(r"Success rate is 100 percent", output)) or
                  sum(has_reply(line, destination) for line in output.splitlines()) >= count)
        negative = bool(re.search(r"timeout|unreachable|Success rate is 0|ICMP type", output, re.I))
        if expect and stable or not expect and negative and not reply:
            print("PING PASS" if expect else "BLOCK PASS", source, destination, "attempt", attempt, flush=True)
            return
        if not expect and reply:
            raise AssertionError(f"ACL bypass: {source} -> {destination}: {output}")
        if attempt < s.args.attempts:
            time.sleep(s.args.retry_gap)
    raise AssertionError(f"Expected reply={expect}: {source} -> {destination}: {output}")


def gateway_checks(s):
    for offset in range(0, len(b.ZONES), 4):
        group = b.ZONES[offset:offset + 4]
        s.select(list(dict.fromkeys(n for z in group for n in (b.home(z), z.switch, *z.hosts))))
        for z in group:
            for host in z.hosts:
                s.command(host, "show ipv6")
                ping(s, host, str(b.ipv6_zone_prefix(z).network_address + 1))
                ping(s, host, str(ipaddress.ip_network(z.subnet).network_address + 1))


def finance_access_checks(s):
    z = zone("HCM", "FIN")
    s.select([b.home(z), z.switch, *z.hosts])
    for src in z.hosts:
        ping(s, src, str(b.ipv6_zone_prefix(z).network_address + 1))
        ping(s, src, str(ipaddress.ip_network(z.subnet).network_address + 1))
        for dst, remote in z.hosts.items():
            if src == dst:
                continue
            ping(s, src, str(b.ipv6_zone_prefix(z).network_address + remote))
            ping(s, src, str(ipaddress.ip_network(z.subnet).network_address + remote))


def ospf_checks(s):
    _, _, loops = b.configurations(rubric=True, ipv6=True)
    for site in b.WAN_SITES:
        prefix = {"HCM": "HCMC-", "HN": "HANOI-", "DN": "DANANG-"}[site]
        names = [name for name in loops if name.startswith(prefix)]
        source = b.CORE if site == "HCM" else b.CAMPUS[site]
        groups = ([names] if site != "HCM" else
                  [[b.CORE, b.second(b.CORE), b.DIST, b.second(b.DIST), b.EDGE["HCM"], b.second(b.EDGE["HCM"])],
                   [b.CORE, b.LEAF, b.LEAF2, b.SPINE, b.second(b.SPINE)]])
        for group in groups:
            s.select(group)
            for name in group:
                for attempt in range(s.args.attempts):
                    output = s.command(name, "show ipv6 ospf neighbor")
                    if re.search(r"\bFULL\b", output, re.I):
                        break
                    if attempt + 1 == s.args.attempts:
                        raise AssertionError(name + " has no FULL OSPFv3 neighbor")
                    time.sleep(s.args.retry_gap)
                s.command(name, "show ipv6 route")
                address = b.ipv6_loopback(site, int(ipaddress.IPv4Address(loops[name])) & 255)
                ping(s, source, str(address))


def provider_checks(s):
    # Finish on A so the following WAN phase can reuse its warm routers.
    for provider in reversed(tuple(b.AS_ISP)):
        edges = [b.wan_edge(site, provider) for site in b.WAN_SITES]
        s.select([provider, *edges])
        segment = 0x101 if provider == "ISP-A" else 0x102
        for site, edge in zip(b.WAN_SITES, edges):
            peer = f"2001:db8:{segment:x}:{b.IPV6_SITE_ID[site]:x}::2"
            for attempt in range(s.args.attempts):
                output = s.command(edge, "show bgp ipv6 unicast neighbors " + peer)
                if re.search(r"BGP state\s*=\s*Established", output):
                    break
                if attempt + 1 == s.args.attempts:
                    raise AssertionError(edge + " IPv6 BGP is not Established")
                time.sleep(s.args.retry_gap)
            ping(s, edge, peer)
            outside = "GigabitEthernet0/0" if provider == "ISP-A" else "GigabitEthernet0/1"
            before = s.command(edge, "show policy-map interface " + outside)
            ipv4_peer = f"{'192.0.2' if provider == 'ISP-A' else '198.51.100'}.{4 * b.WAN_SITES.index(site) + 1}"
            for tos in (184, 104):  # EF=46 and AF31=26 in the DSCP field.
                output = s.command(edge, f"ping ip {ipv4_peer} repeat 5 tos {tos} timeout 2")
                if not re.search(r"Success rate is 100 percent", output):
                    raise AssertionError(edge + " marked provider ping failed: " + output)
            for attempt in range(s.args.attempts):
                after = s.command(edge, "show policy-map interface " + outside)
                voice = class_packets(after, "TVI-VOICE") - class_packets(before, "TVI-VOICE")
                video = class_packets(after, "TVI-VIDEO") - class_packets(before, "TVI-VIDEO")
                if voice >= 5 and video >= 5 and re.search(r"Priority:\s*20%", after):
                    print("WAN QOS PASS", edge, "EF", voice, "AF31", video, flush=True)
                    break
                if attempt + 1 == s.args.attempts:
                    raise AssertionError(f"{edge} WAN QoS classification failed: EF={voice}, AF31={video}")
                time.sleep(s.args.retry_gap)


def remote_ospf_route(output, prefix):
    match = re.search(r"(?im)^Routing entry for ([0-9a-f:./]+)", output)
    return bool(match and ipaddress.ip_network(match[1]) == prefix and
                re.search(r'Known via "ospf 10"', output, re.I))


def wait_wan_routes(s, left, right):
    """Wait for the actual remote summaries, never a default or local Null0 route."""
    deadline = time.monotonic() + s.args.converge_wait
    pending = [(b.home(src), b.ipv6_site_prefix(dst.site), endpoint(dst)[1], True)
               for src, dst in ((left, right), (right, left))]
    pending += [(b.home(src), b.site_summary(dst.site), endpoint(dst, False)[1], False)
                for src, dst in ((left, right), (right, left))]
    while pending:
        remaining = []
        for node, prefix, address, v6 in pending:
            command = ("show ipv6 route " if v6 else "show ip route ") + address
            if remote_ospf_route(s.command(node, command), prefix):
                print("ROUTE READY", node, prefix, flush=True)
            else:
                remaining.append((node, prefix, address, v6))
        pending = remaining
        if pending:
            if time.monotonic() >= deadline:
                raise AssertionError("WAN summaries did not converge: " +
                                     ", ".join(f"{node}:{prefix}" for node, prefix, _, _ in pending))
            print("WAIT ROUTING", ", ".join(f"{node}:{prefix}" for node, prefix, _, _ in pending), flush=True)
            time.sleep(s.args.retry_gap)


def wan_checks(s):
    pairs = [(zone("HCM", "FIN"), zone("HN", "RND")),
             (zone("HCM", "FIN"), zone("DN", "LOG")),
             (zone("HN", "RND"), zone("DN", "LOG"))]
    pairs = [(left, right) for left, right in pairs if left.site + "-" + right.site in s.args.wan_pairs]
    for provider in s.args.wan_providers:
        for left, right in (pairs if provider == "ISP-A" else list(reversed(pairs))):
            names = [provider]
            for z in (left, right):
                names.extend([b.wan_edge(z.site, provider), b.home(z), z.switch, endpoint(z)[0]])
                if z.site == "HCM":
                    names.append(b.CORE)
                    voice = zone("HCM", "VOICE")
                    names.extend([voice.switch, endpoint(voice)[0]])
            s.select(list(dict.fromkeys(names)))
            s.evidence.setdefault("resource_samples", []).append({
                "phase": "intersite", "provider": provider, "sites": [left.site, right.site],
                "statistics": s.api.req("GET", "/statistics")})
            wait_wan_routes(s, left, right)
            for src, dst in ((left, right), (right, left)):
                ping(s, endpoint(src)[0], endpoint(dst)[1])
                ping(s, endpoint(src, False)[0], endpoint(dst, False)[1])
            if left.site == "HCM":
                edge = b.wan_edge("HCM", provider)
                outside = "GigabitEthernet0/0" if provider == "ISP-A" else "GigabitEthernet0/1"
                for v6 in (True, False):
                    before = s.command(edge, "show policy-map interface " + outside)
                    try:
                        ping(s, endpoint(voice, v6)[0], endpoint(right, v6)[1], count=5)
                    except Exception:
                        # Keep evidence of marking, routing and drops before
                        # the runner stops its nodes after a failed probe.
                        for command in ("show policy-map interface " + outside,
                                        "show policy-map interface GigabitEthernet0/2",
                                        "show policy-map interface GigabitEthernet0/5",
                                        "show ipv6 route " + endpoint(right)[1],
                                        "show crypto ipsec sa"):
                            try:
                                s.command(edge, command)
                            except (OSError, RuntimeError) as exc:
                                print("DIAGNOSTIC FAILED", edge, str(exc), flush=True)
                        raise
                    for attempt in range(s.args.attempts):
                        after = s.command(edge, "show policy-map interface " + outside)
                        delta = class_packets(after, "TVI-VOICE") - class_packets(before, "TVI-VOICE")
                        if delta >= 5:
                            print("GRE QOS PASS", provider, right.site, "IPv6" if v6 else "IPv4", delta, flush=True)
                            break
                        if attempt + 1 == s.args.attempts:
                            raise AssertionError(f"{edge} encrypted voice traffic missed its EF queue: {delta}")
                        time.sleep(s.args.retry_gap)
            for z in (left, right):
                edge = b.wan_edge(z.site, provider)
                s.command(edge, "show bgp ipv6 unicast summary")
                output = s.command(edge, "show crypto ipsec sa")
                if not all(re.search(r"#pkts " + key + r":\s*[1-9]\d*", output) for key in ("encaps", "decaps")):
                    raise AssertionError(edge + " has no bidirectional IPsec counters")
            s.evidence.setdefault("wan_results", []).append(
                {"provider": provider, "sites": [left.site, right.site], "result": "PASS"})
            s.save_evidence(f"wan-{provider.lower()}-{left.site.lower()}-{right.site.lower()}",
                            result="PASS", wan_provider=provider, wan_sites=[left.site, right.site])


def active(s, node, group):
    for attempt in range(s.args.attempts):
        output = s.command(node, "show standby")
        match = re.search(rf"(?is)\bGroup\s+{group}\b(.*?)(?=\n\S.*? - Group|\Z)", output)
        if match and re.search(r"State is Active", match.group(1), re.I):
            return
        if attempt + 1 < s.args.attempts:
            time.sleep(s.args.retry_gap)
    raise AssertionError(f"{node} HSRPv6 group {group} did not become Active")


def hsrp_security_checks(s, cases=None):
    if cases is None:
        cases = [(zone(site, "GUEST"), zone(site, "FIN" if site == "HCM" else "RND" if site == "HN" else "LOG"))
                 for site in b.WAN_SITES]
        cases += [(zone("DN", "IOT"), zone("DN", "LOG")), (zone("HCM", "DMZ"), zone("HCM", "FIN"))]
    specs, _ = b.topology("ios", False)
    for src, dst in cases:
        primary, secondary = b.home(src), b.second(b.home(src))
        names = [primary, secondary, src.switch, endpoint(src)[0], b.home(dst), dst.switch, endpoint(dst)[0]]
        if src.label == "DMZ":
            names.append(b.CORE)
        s.select(list(dict.fromkeys(names)))
        iface = b.cli_port(specs, primary, src.uplink) if src.label == "DMZ" else f"Vlan{src.vlan}"
        def verify():
            ping(s, endpoint(src)[0], str(b.ipv6_zone_prefix(src).network_address + 1))
            ping(s, endpoint(dst)[0], str(b.ipv6_zone_prefix(dst).network_address + 1))
            if src.label == "IOT":
                ping(s, endpoint(src)[0], endpoint(dst)[1])
                ping(s, endpoint(src)[0], str(b.ipv6_zone_prefix(zone("DN", "MGMT")).network_address + 2), False)
            else:
                if src.label == "DMZ":
                    ping(s, endpoint(dst)[0], endpoint(src)[1])
                ping(s, endpoint(src)[0], endpoint(dst)[1], False)
        verify()
        try:
            s.configure(primary, ["interface " + iface, "shutdown", "exit"])
            active(s, secondary, b.ipv6_hsrp_group(src))
            verify()
        finally:
            s.configure(primary, ["interface " + iface, "no shutdown", "exit"])
        s.evidence.setdefault("security_results", []).append(
            {"site": src.site, "zone": src.label, "result": "PASS"})
        s.save_evidence(f"security-{src.site.lower()}-{src.label.lower()}", result="PASS")


def dc_security_checks(s):
    # Exercise the existing routed DC fabric and its reply-only DB policy.
    # This tests a spine-link failure; it does not claim leaf redundancy.
    app, db = zone("HCM", "APP"), zone("HCM", "DB")
    s.select([b.LEAF, b.LEAF2, b.SPINE, b.second(b.SPINE),
              app.switch, db.switch, endpoint(app)[0], endpoint(db)[0]])
    for z in (app, db):
        ping(s, endpoint(z)[0], str(b.ipv6_zone_prefix(z).network_address + 1))
    for v6 in (True, False):
        ping(s, endpoint(app, v6)[0], endpoint(db, v6)[1])
        ping(s, endpoint(db, v6)[0], endpoint(app, v6)[1], False)
    try:
        s.configure(b.LEAF, ["interface GigabitEthernet0/1", "shutdown", "exit"])
        for v6 in (True, False):
            ping(s, endpoint(app, v6)[0], endpoint(db, v6)[1])
    finally:
        s.configure(b.LEAF, ["interface GigabitEthernet0/1", "no shutdown", "exit"])


def dmz_security_checks(s):
    hsrp_security_checks(s, [(zone("HCM", "DMZ"), zone("HCM", "FIN"))])


def security_checks(s):
    hsrp_security_checks(s)
    dc_security_checks(s)


def class_packets(output, name):
    match = re.search(r"Class-map:\s*" + re.escape(name) + r"\s*\([^)]*\)\s+(\d+) packets", output)
    if not match:
        raise AssertionError("Missing statistics for " + name + ": " + output)
    return int(match[1])


def qos_checks(s):
    z = zone("HCM", "VOICE")
    host = endpoint(z)[0]
    for provider in b.AS_ISP:
        edge = b.wan_edge("HCM", provider)
        names = [edge, b.CORE, b.DIST, z.switch, host, provider, b.EXT]
        if provider == "ISP-B":
            names.append("ISP-A")
        s.select(names)
        ping(s, host, "203.0.113.10")
        ping(s, host, "2001:db8:ffff:1::a")
        outside = "GigabitEthernet0/0" if provider == "ISP-A" else "GigabitEthernet0/1"
        before_in = s.command(edge, "show policy-map interface GigabitEthernet0/2")
        before_out = s.command(edge, "show policy-map interface " + outside)
        ping(s, host, "203.0.113.10", count=8)
        ping(s, host, "2001:db8:ffff:1::a", count=8)
        for attempt in range(s.args.attempts):
            after_in = s.command(edge, "show policy-map interface GigabitEthernet0/2")
            after_out = s.command(edge, "show policy-map interface " + outside)
            d4 = class_packets(after_in, "TVI-VOICE-SRC") - class_packets(before_in, "TVI-VOICE-SRC")
            d6 = class_packets(after_in, "TVI-VOICE6-SRC") - class_packets(before_in, "TVI-VOICE6-SRC")
            dout = class_packets(after_out, "TVI-VOICE") - class_packets(before_out, "TVI-VOICE")
            if d4 >= 8 and d6 >= 8 and dout >= 16:
                if not re.search(r"Priority:\s*20%", after_out):
                    raise AssertionError(edge + " is missing the priority queue")
                print("QOS PASS", edge, "IPv4 marked", d4, "IPv6 marked", d6, "EF egress", dout, flush=True)
                break
            if attempt + 1 == s.args.attempts:
                raise AssertionError(f"{edge} QoS counters did not increase: {d4}, {d6}, {dout}")
            time.sleep(s.args.retry_gap)


CASES = {"finance-access": finance_access_checks, "gateway": gateway_checks, "ospfv3": ospf_checks, "provider-bgp": provider_checks,
         "intersite": wan_checks, "security-failover": security_checks, "qos": qos_checks,
         "dmz-failover": dmz_security_checks, "dc-security": dc_security_checks}
DEFAULT_CASES = ["finance-access", "gateway", "ospfv3", "provider-bgp", "intersite", "security-failover", "qos"]


def main():
    p = arguments(__doc__)
    selection = p.add_mutually_exclusive_group()
    selection.add_argument("--case", choices=["all", *CASES], default="all")
    selection.add_argument("--cases", nargs="+", choices=CASES, help="Run selected phases in the supplied order")
    p.add_argument("--attempts", type=int, default=3)
    p.add_argument("--retry-gap", type=float, default=10)
    p.add_argument("--converge-wait", type=float, default=240,
                   help="Wait for remote IPv4/IPv6 OSPF summaries before starting the three ping attempts")
    p.add_argument("--wan-providers", nargs="+", choices=b.AS_ISP, default=list(b.AS_ISP))
    p.add_argument("--wan-pairs", nargs="+", choices=("HCM-HN", "HCM-DN", "HN-DN"),
                   default=["HCM-HN", "HCM-DN", "HN-DN"])
    p.set_defaults(budget_mib=10240)
    args = p.parse_args()
    if not 1 <= args.attempts <= 3:
        p.error("--attempts must be between 1 and 3")
    s = LiveSession(args)
    s.evidence["verification_selection"] = {"cases": args.cases or args.case,
        "wan_providers": args.wan_providers, "wan_pairs": args.wan_pairs,
        "converge_wait_seconds": args.converge_wait}
    s.validate_topology()
    if any(node.get("status") != "stopped" for node in s.nodes.values()):
        raise RuntimeError("Start the verification suite with a stopped lab so ISP paths are isolated")
    results = []
    try:
        names = args.cases or (DEFAULT_CASES if args.case == "all" else [args.case])
        for name in names:
            check = CASES[name]
            print("CASE", name, flush=True)
            try:
                check(s)
                results.append({"case": name, "result": "PASS"})
                s.save_evidence(name, result="PASS")
            except (Exception, KeyboardInterrupt) as exc:
                result = "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else "FAIL"
                results.append({"case": name, "result": result, "error": str(exc)})
                s.save_evidence(name, result=result, error=str(exc))
                raise
        s.save_evidence("suite", result="PASS", results=results)
    finally:
        (s.out / "test-progress.json").write_text(json.dumps(results, indent=2))
        s.close()


if __name__ == "__main__":
    main()
