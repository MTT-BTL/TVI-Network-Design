"""Prevent false positive live results from timeout text or missing QoS data."""
import unittest
import time

from test_tvi_ipv6_qos_live import class_packets, has_reply, remote_ospf_route
import ipaddress
from build_tvi_ha import _startup_contains_command
import build_tvi_ha as b
from tvi_vpcs_neighbors import bindings, mac_from_output, overlay_commands


class LiveParserTests(unittest.TestCase):
    def test_ios_read_ignores_a_stale_prompt_for_an_earlier_command(self):
        class Connection:
            def __init__(self):
                self.chunks = iter([b"terminal length 0\r\nSPINE02#", b"show ipv6 ospf neighbor\r\n10.10.255.19 FULL/DR\r\nSPINE02#"])
                self.reads = 0
            def settimeout(self, timeout):
                pass
            def sendall(self, data):
                pass
            def recv(self, size):
                self.reads += 1
                return next(self.chunks)
        conn = Connection()
        output = b._ios_exec(conn, bytearray(), "show ipv6 ospf neighbor", b._IOS_EXEC_PROMPT_RE,
                             time.monotonic() + 5, expect_echo=True)
        self.assertEqual(conn.reads, 2)
        self.assertIn("FULL/DR", output)

    def test_ios_merged_dns_record_keeps_the_expected_ipv6_address(self):
        startup = "ip host hq-app.tvi.local 10.10.68.10 2001:DB8:10:A::A\n"
        self.assertTrue(_startup_contains_command(startup, "ipv6 host hq-app.tvi.local 2001:db8:10:a::a"))
        self.assertFalse(_startup_contains_command(startup, "ipv6 host hq-db.tvi.local 2001:db8:10:a::a"))
        self.assertFalse(_startup_contains_command(startup, "ipv6 host hq-app.tvi.local 2001:db8:10:a::b"))

    def test_ipv6_sequence_number_alone_is_not_a_reply(self):
        self.assertFalse(has_reply("2001:db8:10:1::1 icmp6_seq=1 timeout", "2001:db8:10:1::1"))
        self.assertTrue(has_reply("2001:db8:10:1::1 icmp6_seq=1 ttl=64 time=0.8 ms", "2001:db8:10:1::1"))

    def test_ios_ping_requires_a_positive_success_rate(self):
        self.assertFalse(has_reply("Success rate is 0 percent (0/3)", "2001:db8::1"))
        self.assertTrue(has_reply("Success rate is 66 percent (2/3)", "2001:db8::1"))

    def test_an_icmp_error_from_the_target_is_not_an_echo_reply(self):
        self.assertFalse(has_reply(
            "*2001:db8::1 icmp6_seq=1 ttl=64 time=0.8 ms (ICMP type:1, code:1, Administratively prohibited)",
            "2001:db8::1"))

    def test_counters_are_taken_from_the_requested_class(self):
        sample = "Class-map: TVI-VOICE-SRC (match-all)\r\n 9 packets, 800 bytes\r\nClass-map: TVI-VOICE6-SRC (match-all)\r\n 7 packets, 600 bytes"
        self.assertEqual(class_packets(sample, "TVI-VOICE6-SRC"), 7)
        with self.assertRaises(AssertionError):
            class_packets(sample, "TVI-VOICE")

    def test_vpcs_mac_parser_rejects_missing_and_multicast_addresses(self):
        self.assertEqual(mac_from_output("MAC : 00:50:79:66:68:09\r\n"), "0050.7966.6809")
        for output in ("MAC: unknown", "MAC: 01:50:79:66:68:09", "MAC: 00:00:00:00:00:00"):
            with self.assertRaises(ValueError):
                mac_from_output(output)

    def test_vpcs_neighbors_cover_both_hsrp_members_but_only_the_existing_server_leaf(self):
        rows = bindings()
        for z in b.ZONES:
            for host in z.hosts:
                actual = {r["gateway"] for r in rows if r["host"] == host}
                expected = {b.home(z)} if z.parent == b.LEAF else {b.home(z), b.second(b.home(z))}
                self.assertEqual(actual, expected)
        self.assertEqual([r["gateway"] for r in rows if r["host"] == b.EXT], ["ISP-A"])

    def test_neighbor_overlays_use_only_the_endpoint_lan(self):
        rows = bindings()
        dmz = [r for r in rows if r["host"] == "HCM-HOST-DMZ"]
        self.assertEqual({r["interface"] for r in dmz}, {"GigabitEthernet0/3"})
        voice = [r for r in rows if r["host"] == "HCM-HOST-VOICE"]
        commands = overlay_commands(voice, {"HCM-HOST-VOICE": "0050.7966.6809"})
        self.assertTrue(all(" Vlan48 " in line for lines in commands.values() for line in lines))

    def test_wan_readiness_requires_the_remote_ospf_summary(self):
        prefix = ipaddress.ip_network("2001:db8:30::/48")
        self.assertTrue(remote_ospf_route('Routing entry for 2001:DB8:30::/48\nKnown via "ospf 10", distance 110', prefix))
        self.assertFalse(remote_ospf_route('Routing entry for ::/0\nKnown via "ospf 10", distance 110', prefix))
        self.assertFalse(remote_ospf_route('Routing entry for 2001:DB8:30::/48\nKnown via "static", distance 1', prefix))
        self.assertFalse(remote_ospf_route('% Route not found', prefix))


if __name__ == "__main__":
    unittest.main()
