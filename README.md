# TVI-Network-Design

GNS3 lab for the HCMC, Hanoi and Da Nang network. Python 3.10+ is required;
the build, deployment and verification commands use the standard library.

## IPv6 and QoS maintenance

The reviewed dual-stack configurations are in `configs/`. IPv6 WAN prefixes
are filtered before redistribution into OSPFv3. Inter-site IPv6 uses the GRE
peers protected by IPsec; the native provider peers supply the simulated
external network. Both providers have an IPv6 interconnect.

Guest, IoT and DMZ IPv6 ACLs apply to both HSRP gateways. HQ voice marking for
IPv4 and IPv6 runs at both WAN routers' routed LAN ingress. WAN classes use
the IOSv-supported `match dscp` syntax. The old Core01 Vlan48 marking is removed
when migrating an existing lab.

Set `GNS3_PASSWORD` in your environment, or let the scripts prompt for it.
Supply the intended project UUID explicitly:

```bash
python deploy_tvi_ipv6_qos.py --host 10.8.0.1 --port 3080 --user admin \
  --project-id 29e8ca61-13ca-4f96-80c2-d24665aadadb --budget-mib 10240

python test_tvi_ipv6_qos_live.py --host 10.8.0.1 --port 3080 --user admin \
  --project-id 29e8ca61-13ca-4f96-80c2-d24665aadadb --case all --budget-mib 10240
```

Deployment targets must be stopped; unrelated nodes are preserved and count toward the RAM budget. It backs up running configurations, boots
up to ten nodes within the RAM budget, configures up to four consoles in
parallel, saves/verifies each configuration, and stops each completed node.
Use `--nodes NAME ...` or repeated `--skip NAME` for a scoped reapplication.
Connection/configuration failures are retried up to three times.

Deployment also reads each VPCS MAC address and writes a project-specific
overlay under `configs/vpcs-neighbors/`. Both HSRP members receive static IPv6
neighbors for their attached VPCS; ISP-A receives the EXT-PC entry. These
entries avoid a VPCS limitation in responding to unicast Neighbor Solicitation,
which caused periodic packet loss after IOS changed a neighbor to PROBE.
The portable base configurations retain normal dynamic Neighbor Discovery.
Refresh the overlay after changing/replacing VPCS nodes or their MAC addresses:

```bash
python deploy_tvi_ipv6_qos.py --host 10.8.0.1 --port 3080 --user admin \
  --project-id 29e8ca61-13ca-4f96-80c2-d24665aadadb --neighbors-only --budget-mib 10240
```

The compatibility decision follows the multicast-only checks in
[VPCS's NDP handler](https://github.com/GNS3/vpcs/blob/master/src/packets6.c)
and IOS's support for
[static IPv6 neighbors](https://www.cisco.com/c/en/us/td/docs/ios/ipv6/command/reference/ipv6_book/ipv6_07.html).
Before the overlay, long Voice-to-EXT IPv6 probes lost packets; after installing
entries at both endpoint gateways, a 20-packet probe received all 20 replies.
The full verification suite is still required after deployment.

The live tests boot only their required nodes. Available cases are `finance-access`, `gateway`,
`ospfv3`, `provider-bgp`, `intersite`, `security-failover`, and `qos`.
Use `dmz-failover` or `dc-security` to resume those parts without rerunning
the completed Guest/IoT checks. Completed HSRP cases and interrupted phases
also save their console evidence before cleanup.
Ping failures are retried up to three times. ACL tests include working control
pings and repeat after a real gateway-interface shutdown; the interface is
restored in a `finally` block. The security phase also checks APP/DB isolation
and the alternate spine path after a real leaf-to-spine interface shutdown.
Temporary test changes are never saved. Maintenance sessions temporarily hold
project auto-close off, then restore its original setting.
The WAN phase first waits up to 240 seconds for the specific remote IPv4/IPv6
summaries to appear in the campus OSPF table; a default route or a local Null0
summary does not satisfy this check. Payload pings then get at most three
attempts. Each completed site pair has its own evidence file.
Use `--wan-providers ISP-A` and/or `--wan-pairs HCM-DN` to rerun a scoped WAN
check; the evidence records these selections.

Provider verification checks EF/AF31 counters on all six WAN routers with
marked pings. Inter-site tests also verify EF queue counters for IPv4 and IPv6
voice traffic inside the protected GRE tunnels. The QoS phase generates
IPv4/IPv6 voice-subnet pings, checks ingress
marking and WAN EF packet-counter increases, and checks the configured priority
queue on both HQ WAN routers. This verifies classification/marking and queue
selection; it does not measure VoIP latency under congestion.
VPCS probes use a 2-second interval and a 5-second response timeout and require
all requested replies in a successful attempt; up to three attempts are allowed.

CLI evidence, pre-change backups and JSON results are written under
`verification/ipv6-qos/`. A PASS from an offline test is separate from a PASS
recorded by the live suite.

## Offline checks

```bash
python -m unittest test_tvi_ipv6 test_tvi_live_parsers -v
python build_tvi_ha.py --plan
python test_tvi_ha.py --list
```
