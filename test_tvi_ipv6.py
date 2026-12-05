#!/usr/bin/env python3
"""Focused offline checks for the IPv6 configs exported for dev-ipv6."""
import ipaddress
import unittest
from pathlib import Path

import build_tvi_ha as tvi


class IPv6PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nodes, cls.wires = tvi.topology("ios", False)
        cls.ipv6_ios, cls.ipv6_vpcs, cls.loopbacks = tvi.configurations(rubric=True, ipv6=True)
        cls.ipv4_ios, cls.ipv4_vpcs, _ = tvi.configurations(rubric=True, ipv6=False)

    def test_site_and_zone_prefixes_are_unique_and_contained(self):
        prefixes = [tvi.ipv6_zone_prefix(zone) for zone in tvi.ZONES]
        self.assertEqual(len(prefixes), 20)
        self.assertEqual(len(set(prefixes)), len(prefixes))
        for zone, prefix in zip(tvi.ZONES, prefixes):
            self.assertEqual(prefix.prefixlen, 64)
            self.assertTrue(prefix.subnet_of(tvi.ipv6_site_prefix(zone.site)))

    def test_every_zone_has_gateway_and_dual_stack_endpoint_config(self):
        for zone in tvi.ZONES:
            prefix = tvi.ipv6_zone_prefix(zone)
            self.assertEqual(len(zone.hosts), len(set(zone.hosts)))
            for host, offset in zone.hosts.items():
                self.assertIn(f"ip {prefix.network_address + offset}/64", self.ipv6_vpcs[host])
                self.assertIn(f"ip {ipaddress.ip_network(zone.subnet)[offset]}/{ipaddress.ip_network(zone.subnet).prefixlen}", self.ipv6_vpcs[host])
            primary = tvi.home(zone)
            iface = tvi.cli_port(self.nodes, primary, zone.uplink) if zone.label == "DMZ" else f"Vlan{zone.vlan}"
            self.assertIn(f"interface {iface}", "\n".join(self.ipv6_ios[primary]))
            self.assertIn(f"ipv6 address {tvi.ipv6_gateway_addresses(zone, zone.parent != tvi.LEAF)[0]}/64",
                          "\n".join(self.ipv6_ios[primary]))

    def test_routed_devices_have_unique_ipv6_loopbacks_and_ospfv3(self):
        addresses = []
        for name in self.loopbacks:
            text = "\n".join(self.ipv6_ios[name])
            loop = next(line.split()[-1].split("/")[0] for line in self.ipv6_ios[name]
                        if line.startswith(" ipv6 address ") and "/128" in line)
            addresses.append(ipaddress.IPv6Address(loop))
            self.assertIn("ipv6 unicast-routing", self.ipv6_ios[name])
            self.assertIn("ipv6 router ospf 10", self.ipv6_ios[name])
            self.assertIn("ipv6 ospf 10 area 0", text)
        self.assertEqual(len(addresses), len(set(addresses)))

    def test_all_routed_site_links_are_dual_stacked(self):
        expected = [(w.left, w.lp, w.right, w.rp) for w in self.wires
                    if w.subnet and w.left in self.loopbacks and w.right in self.loopbacks]
        seen_prefixes = set()
        for left, lp, right, rp in expected:
            wire = next(w for w in self.wires if (w.left, w.lp, w.right, w.rp) == (left, lp, right, rp))
            left_if = "Vlan252" if wire.bundle else tvi.cli_port(self.nodes, left, lp)
            right_if = "Vlan252" if wire.bundle else tvi.cli_port(self.nodes, right, rp)
            left_text, right_text = "\n".join(self.ipv6_ios[left]), "\n".join(self.ipv6_ios[right])
            left_iface = self._interface_block(left_text, left_if)
            right_iface = self._interface_block(right_text, right_if)
            self.assertTrue(any(line.startswith("ipv6 address 2001:db8:ff00:") for line in left_iface))
            self.assertTrue(any(line.startswith("ipv6 address 2001:db8:ff00:") for line in right_iface))
            # Each routed wire receives two consecutive host addresses in one /64.
            left_addr = next(line.split()[-1] for line in left_iface if line.startswith("ipv6 address 2001:db8:ff00:"))
            right_addr = next(line.split()[-1] for line in right_iface if line.startswith("ipv6 address 2001:db8:ff00:"))
            network = ipaddress.IPv6Interface(left_addr).network
            self.assertEqual(ipaddress.IPv6Interface(right_addr).network, network)
            self.assertNotEqual(left_addr, right_addr)
            seen_prefixes.add(network)
            self.assertIn("ipv6 ospf 10 area 0", left_iface)
            self.assertIn("ipv6 ospf 10 area 0", right_iface)
        self.assertEqual(len(expected), len(seen_prefixes))

    @staticmethod
    def _interface_block(text, iface):
        lines = text.splitlines()
        starts = [i for i, line in enumerate(lines) if line == "interface " + iface]
        result = []
        for start in starts:
            end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "exit"), len(lines))
            result.extend(line.strip() for line in lines[start + 1:end])
        return result

    def test_mp_bgp_tunnels_cover_each_site_pair_and_provider(self):
        for (left, right), pair in tvi.PAIR_NETS.items():
            for provider in tvi.AS_ISP:
                left_edge, right_edge = tvi.wan_edge(left, provider), tvi.wan_edge(right, provider)
                left_text, right_text = "\n".join(self.ipv6_ios[left_edge]), "\n".join(self.ipv6_ios[right_edge])
                self.assertIn(f"interface Tunnel{pair}", left_text)
                self.assertIn(f"interface Tunnel{pair}", right_text)
                self.assertIn("address-family ipv6", left_text)
                self.assertIn("address-family ipv6", right_text)
                self.assertIn("ipv6 address 2001:db8:100:", left_text)
                self.assertIn("ipv6 address 2001:db8:100:", right_text)

    def test_ipv6_provider_bgp_uses_native_ipv6_peers_only(self):
        # Native IPv6 provider handoffs are configured separately from the
        # legacy IPv4 sessions. The old generated peer on 172.31.250.x was
        # sometimes the edge's own address and IOS rejects it as a neighbor.
        for site in tvi.WAN_SITES:
            for provider in tvi.AS_ISP:
                edge = tvi.wan_edge(site, provider)
                text = "\n".join(self.ipv6_ios[edge])
                self.assertNotRegex(text, r"(?m)^\s*neighbor 172\.31\.250\.\d+ remote-as")
                self.assertIn("neighbor 2001:db8:", text)
                permits = [line for line in text.splitlines()
                           if line.startswith("ipv6 prefix-list TVI-V6-SITES-OUT")]
                self.assertEqual(permits, [
                    f"ipv6 prefix-list TVI-V6-SITES-OUT seq 5 permit {tvi.ipv6_site_prefix(site)}"
                ])

    def test_ipv6_security_filters_cover_guest_iot_db_and_dmz(self):
        all_config = "\n".join("\n".join(lines) for lines in self.ipv6_ios.values())
        for required in ("TVI-V6-HCM-GUEST-IN", "TVI-V6-HN-GUEST-IN", "TVI-V6-DN-IOT-IN",
                         "TVI-V6-DB-IN", "TVI-V6-DMZ-IN", "ipv6 traffic-filter"):
            self.assertIn(required, all_config)
        self.assertIn("ipv6 access-list TVI-V6-DN-IOT-IN", all_config)
        iot_acl = all_config.split("ipv6 access-list TVI-V6-DN-IOT-IN", 1)[1].split("\n!", 1)[0]
        self.assertIn("deny ipv6 2001:db8:30:2::/64 2001:db8:10::/48", iot_acl)

    def test_failover_gateways_keep_ipv6_security_and_hsrp_control_traffic(self):
        for zone in tvi.ZONES:
            if zone.label not in ("GUEST", "IOT", "DMZ"):
                continue
            acl = "TVI-V6-DMZ-IN" if zone.label == "DMZ" else f"TVI-V6-{zone.site}-{zone.label}-IN"
            primary = tvi.home(zone)
            for gateway in (primary, tvi.second(primary)):
                text = "\n".join(self.ipv6_ios[gateway])
                iface = tvi.cli_port(self.nodes, gateway, zone.uplink) if zone.label == "DMZ" else f"Vlan{zone.vlan}"
                self.assertIn(f"ipv6 traffic-filter {acl} in", self._interface_block(text, iface))
                self.assertIn(" permit udp FE80::/10 host FF02::66 eq 2029", text)

    def test_remote_ipv6_routes_reach_the_igp_without_exporting_local_summary(self):
        for site in tvi.WAN_SITES:
            for provider in tvi.AS_ISP:
                text = "\n".join(self.ipv6_ios[tvi.wan_edge(site, provider)])
                allowed = {line.split()[-1] for line in text.splitlines()
                           if line.startswith("ipv6 prefix-list TVI-V6-TO-IGP ")}
                self.assertEqual(allowed, {str(tvi.ipv6_site_prefix(s)) for s in tvi.WAN_SITES if s != site}
                                 | {"2001:db8:ffff:1::/64"})
                self.assertRegex(text, rf"redistribute bgp {tvi.SITE_AS[site]} metric \d+ metric-type 1 route-map TVI-V6-BGP-TO-IGP")
                from_isp = [line.split()[-1] for line in text.splitlines()
                            if line.startswith("ipv6 prefix-list TVI-V6-FROM-ISP ")]
                self.assertEqual(from_isp, ["2001:db8:ffff:1::/64"])

    def test_voice_ipv6_marking_is_on_both_routed_wan_ingresses(self):
        for edge in (tvi.EDGE["HCM"], tvi.second(tvi.EDGE["HCM"])):
            text = "\n".join(self.ipv6_ios[edge])
            self.assertIn("ipv6 access-list TVI-VOICE6-SRC", text)
            self.assertIn("policy-map TVI-LAN-MARK\n class TVI-VOICE6-SRC\n  set dscp ef", text)
            for port in (2, 5):
                iface = tvi.cli_port(self.nodes, edge, port)
                self.assertIn("service-policy input TVI-LAN-MARK", self._interface_block(text, iface))
        for core in (tvi.CORE, tvi.second(tvi.CORE)):
            self.assertNotIn("interface Vlan48", self.ipv6_ios[core])

    def test_wan_dscp_classifier_uses_syntax_supported_by_live_iosv(self):
        for site in tvi.WAN_SITES:
            for provider in tvi.AS_ISP:
                lines = self.ipv6_ios[tvi.wan_edge(site, provider)]
                self.assertIn(" match dscp ef", lines)
                self.assertIn(" match dscp af31", lines)
                self.assertFalse(any("match ipv6 dscp" in line for line in lines))

    def test_second_provider_can_route_ipv6_to_the_external_network(self):
        for name, own, peer, peer_as, port in (("ISP-A", 1, 2, 65002, 4), ("ISP-B", 2, 1, 65001, 3)):
            text = "\n".join(self.ipv6_ios[name])
            self.assertIn(f"ipv6 address 2001:db8:fffe:1::{own}/64",
                          self._interface_block(text, tvi.cli_port(self.nodes, name, port)))
            self.assertIn(f"neighbor 2001:db8:fffe:1::{peer} remote-as {peer_as}", text)
            self.assertIn(f"neighbor 2001:db8:fffe:1::{peer} activate", text)

    def test_ipv6_hsrp_uses_separate_groups_and_matches_ipv4_priority(self):
        for zone in tvi.ZONES:
            if zone.parent == tvi.LEAF:
                continue
            group = tvi.ipv6_hsrp_group(zone)
            self.assertNotEqual(group, zone.vlan)
            primary = tvi.home(zone)
            secondary = tvi.second(primary)
            primary_lines = {line.strip() for line in self.ipv6_ios[primary]}
            secondary_lines = {line.strip() for line in self.ipv6_ios[secondary]}
            self.assertIn(f"standby {group} ipv6 {tvi.ipv6_zone_prefix(zone).network_address + 1}/64", primary_lines)
            self.assertIn(f"standby {group} priority 110", primary_lines)
            self.assertIn(f"standby {group} preempt", primary_lines)
            self.assertIn(f"standby {group} priority 100", secondary_lines)

    def test_ipv4_baseline_generation_is_unchanged_by_opt_in(self):
        self.assertNotIn("ipv6 unicast-routing", "\n".join(line for lines in self.ipv4_ios.values() for line in lines))
        self.assertEqual(set(self.ipv6_ios), set(self.ipv4_ios))
        self.assertEqual(set(self.ipv6_vpcs), set(self.ipv4_vpcs))
        for host, old in self.ipv4_vpcs.items():
            self.assertTrue(self.ipv6_vpcs[host].startswith(old))

    def test_exported_access_configs_enable_dai_for_static_hosts(self):
        for zone in tvi.ZONES:
            lines = self.ipv6_ios[zone.switch]
            exported = (Path(__file__).parent / "configs" / f"{zone.switch}.cfg").read_text()
            self.assertEqual(exported.splitlines(), lines)
            acl = f"TVI-ARP-{zone.site}-{zone.vlan}"
            self.assertIn(f"arp access-list {acl}", lines)
            self.assertIn(f"ip arp inspection filter {acl} vlan {zone.vlan}", lines)
            self.assertIn(f"ip arp inspection vlan {zone.vlan}", lines)
            for offset in zone.hosts.values():
                self.assertIn(f" permit ip host {ipaddress.ip_network(zone.subnet)[offset]} mac any", lines)
            self.assertEqual(lines.count(" ip arp inspection trust"),
                             1 if zone.parent == tvi.LEAF else 2)

    def test_ipsec_generator_protects_both_sides_of_each_gre_tunnel(self):
        ios, _, _ = tvi.configurations(rubric=True, ipv6=True, psk="offline-test-psk-123")
        for (left, right), pair in tvi.PAIR_NETS.items():
            for provider in tvi.AS_ISP:
                for site in (left, right):
                    lines = ios[tvi.wan_edge(site, provider)]
                    start = lines.index(f"interface Tunnel{pair}")
                    end = lines.index("exit", start)
                    self.assertIn(f" tunnel protection ipsec profile TVI-{pair}", lines[start:end])
                    self.assertIn(f"crypto ipsec profile TVI-{pair}", lines)

    def test_exported_wan_edges_use_one_lab_key_and_match_ipsec_generator(self):
        names = [tvi.wan_edge(site, provider) for site in tvi.WAN_SITES
                 for provider in tvi.AS_ISP]
        exported = {name: (Path(__file__).parent / "configs" / f"{name}.cfg").read_text().splitlines()
                    for name in names}
        keys = {line.strip().removeprefix("pre-shared-key ")
                for lines in exported.values() for line in lines
                if line.strip().startswith("pre-shared-key ")}
        self.assertEqual(len(keys), 1, "WAN edge configs must share the same lab key")
        key = keys.pop()
        self.assertRegex(key, r"^TVI-LAB-[0-9a-f]{40}$")
        generated, _, _ = tvi.configurations(rubric=True, ipv6=True, psk=key)
        for name in names:
            self.assertTrue(exported[name] == generated[name], f"{name} differs from IPsec generator")


if __name__ == "__main__":
    unittest.main(verbosity=2)
