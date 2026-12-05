# TVI IPv6 Addressing Plan

All 2001:db8::/32 addresses below are RFC 3849 documentation-only lab prefixes. Obtain an RIR/ISP allocation before production use. IPv6 is dual-stacked on routed site links, provider handoffs and LANs. Provider GRE underlay endpoints stay IPv4; IPv6 site routes use MP-BGP over IPv6 GRE interfaces.

## Hierarchy

| Site | IPv6 allocation | Function | Prefix / convention |
|---|---|---|---|
| HCM | 2001:db8:10::/48 | Site summary | LAN /64 ordinal is listed per zone; loopbacks use /128 |
| HN | 2001:db8:20::/48 | Site summary | LAN /64 ordinal is listed per zone; loopbacks use /128 |
| DN | 2001:db8:30::/48 | Site summary | LAN /64 ordinal is listed per zone; loopbacks use /128 |

## LANs and endpoint addresses

| Site | Zone | VLAN | IPv6 /64 | Gateway device(s) | Physical gateway(s) | Virtual/default router | Endpoint(s) |
|---|---:|---:|---|---|---|---|---|
| HCM | EXEC | 10 | 2001:db8:10:1::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:1::2, 2001:db8:10:1::3 | 2001:db8:10:1::1 | HCM-HOST-EXEC=2001:db8:10:1::a |
| HCM | FIN | 11 | 2001:db8:10:2::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:2::2, 2001:db8:10:2::3 | 2001:db8:10:2::1 | HCM-FIN-1=2001:db8:10:2::6, HCM-FIN-2=2001:db8:10:2::7 |
| HCM | ENG | 20 | 2001:db8:10:3::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:3::2, 2001:db8:10:3::3 | 2001:db8:10:3::1 | HCM-HOST-ENG=2001:db8:10:3::a |
| HCM | RESEARCH | 22 | 2001:db8:10:4::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:4::2, 2001:db8:10:4::3 | 2001:db8:10:4::1 | HCM-HOST-RESEARCH=2001:db8:10:4::a |
| HCM | OFFICE | 21 | 2001:db8:10:5::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:5::2, 2001:db8:10:5::3 | 2001:db8:10:5::1 | HCM-HOST-OFFICE=2001:db8:10:5::a |
| HCM | VOICE | 48 | 2001:db8:10:6::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:6::2, 2001:db8:10:6::3 | 2001:db8:10:6::1 | HCM-HOST-VOICE=2001:db8:10:6::a |
| HCM | GUEST | 60 | 2001:db8:10:7::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:7::2, 2001:db8:10:7::3 | 2001:db8:10:7::1 | HCM-HOST-GUEST=2001:db8:10:7::a |
| HCM | MGMT | 99 | 2001:db8:10:8::/64 | HCMC-DIST-SW01, HCMC-DIST-SW02 | 2001:db8:10:8::2, 2001:db8:10:8::3 | 2001:db8:10:8::1 | HCM-HOST-MGMT=2001:db8:10:8::a |
| HCM | INFRA | 50 | 2001:db8:10:9::/64 | HCMC-BORDER-LEAF01 | 2001:db8:10:9::1 | 2001:db8:10:9::1 | HCM-HOST-INFRA=2001:db8:10:9::a |
| HCM | APP | 61 | 2001:db8:10:a::/64 | HCMC-BORDER-LEAF01 | 2001:db8:10:a::1 | 2001:db8:10:a::1 | HCM-HOST-APP=2001:db8:10:a::a |
| HCM | DB | 62 | 2001:db8:10:b::/64 | HCMC-BORDER-LEAF02 | 2001:db8:10:b::1 | 2001:db8:10:b::1 | HCM-HOST-DB=2001:db8:10:b::a |
| HCM | DMZ | 70 | 2001:db8:10:c::/64 | HCMC-EDGE-RTR01, HCMC-EDGE-RTR02 | 2001:db8:10:c::2, 2001:db8:10:c::3 | 2001:db8:10:c::1 | HCM-HOST-DMZ=2001:db8:10:c::a |
| DN | LOG | 30 | 2001:db8:30:1::/64 | DANANG-CORE-SW01, DANANG-CORE-SW02 | 2001:db8:30:1::2, 2001:db8:30:1::3 | 2001:db8:30:1::1 | DN-HOST-LOG=2001:db8:30:1::a |
| DN | IOT | 40 | 2001:db8:30:2::/64 | DANANG-CORE-SW01, DANANG-CORE-SW02 | 2001:db8:30:2::2, 2001:db8:30:2::3 | 2001:db8:30:2::1 | DN-HOST-IOT=2001:db8:30:2::a |
| DN | GUEST | 60 | 2001:db8:30:3::/64 | DANANG-CORE-SW01, DANANG-CORE-SW02 | 2001:db8:30:3::2, 2001:db8:30:3::3 | 2001:db8:30:3::1 | DN-HOST-GUEST=2001:db8:30:3::a |
| DN | MGMT | 99 | 2001:db8:30:4::/64 | DANANG-CORE-SW01, DANANG-CORE-SW02 | 2001:db8:30:4::2, 2001:db8:30:4::3 | 2001:db8:30:4::1 | DN-HOST-MGMT=2001:db8:30:4::a |
| HN | RND | 20 | 2001:db8:20:1::/64 | HANOI-CORE-SW01, HANOI-CORE-SW02 | 2001:db8:20:1::2, 2001:db8:20:1::3 | 2001:db8:20:1::1 | HN-HOST-RND=2001:db8:20:1::a |
| HN | AI | 25 | 2001:db8:20:2::/64 | HANOI-CORE-SW01, HANOI-CORE-SW02 | 2001:db8:20:2::2, 2001:db8:20:2::3 | 2001:db8:20:2::1 | HN-HOST-AI=2001:db8:20:2::a |
| HN | GUEST | 60 | 2001:db8:20:3::/64 | HANOI-CORE-SW01, HANOI-CORE-SW02 | 2001:db8:20:3::2, 2001:db8:20:3::3 | 2001:db8:20:3::1 | HN-HOST-GUEST=2001:db8:20:3::a |
| HN | MGMT | 99 | 2001:db8:20:4::/64 | HANOI-CORE-SW01, HANOI-CORE-SW02 | 2001:db8:20:4::2, 2001:db8:20:4::3 | 2001:db8:20:4::1 | HN-HOST-MGMT=2001:db8:20:4::a |

## Routing and design notes

- Site routers use deterministic IPv4-derived OSPF router IDs; OSPFv3 process 10 runs on routed site links, VLAN SVIs and loopbacks. User-facing VLANs are passive.
- IPv4 HSRP retains each VLAN ID. IPv6 HSRP uses group `1000 + VLAN` because IOSvL2 requires one address family per group; primary/secondary priorities are 110/100 with preemption. Paired interface addresses are `::2` and `::3`, with virtual default router `::1`; single-homed server VLANs use `::1` directly.
- Routed physical links use unique `2001:db8:ff00:<link-id>::/64` prefixes. Each IPv4 GRE tunnel pair has a separate IPv6 /64; see `ipv6_interfaces.csv` for device-to-prefix mapping.
- MP-BGP IPv6 exchanges each site /48 over protected GRE peers. Native ISP peers receive local summaries for the external return path, but only the simulated external /64 is accepted from providers. Remote /48s and the external /64 are redistributed into OSPFv3 through an explicit allow-list with primary/secondary metrics 20/50. ISP-A and ISP-B also peer over IPv6. No NAT66 is configured.
- VPCS endpoints use static IPv6 assignments alongside existing IPv4 addresses; this avoids assuming a DHCPv6 server exists. Routers advertise their LAN prefix and the HSRP virtual address is the configured VPCS default gateway.
- IPv6 DNS AAAA records are generated on the HQ DNS router. Endpoint verification here uses numeric addresses; VPCS supports ip dns6, but a client resolver is not provisioned by these static host files.
- WAN policies classify both IPv4 and IPv6 EF/AF31 DSCP. Both HQ WAN routers mark IPv6 voice at routed LAN ingress using TVI-LAN-MARK, alongside IPv4 marking. No marking policy is attached to a non-forwarding Core01 Vlan48. Guest/IoT/DMZ IPv6 filters are installed on both HSRP gateways and permit HSRPv6 link-local control traffic.
- The existing IOSv/IOSvL2 images and VPCS runtime must be checked at the console before claiming live support for OSPFv3, IPv6 HSRP, filters, QoS, and endpoint commands.

## Loopbacks

| Device | Site | IPv6 /128 |
|---|---|---|
| DANANG-CORE-SW01 | DN | 2001:db8:30:ffff::15 |
| DANANG-CORE-SW02 | DN | 2001:db8:30:ffff::1b |
| DANANG-EDGE-RTR01 | DN | 2001:db8:30:ffff::d |
| DANANG-EDGE-RTR02 | DN | 2001:db8:30:ffff::e |
| HANOI-CORE-SW01 | HN | 2001:db8:20:ffff::16 |
| HANOI-CORE-SW02 | HN | 2001:db8:20:ffff::1c |
| HANOI-EDGE-RTR01 | HN | 2001:db8:20:ffff::f |
| HANOI-EDGE-RTR02 | HN | 2001:db8:20:ffff::10 |
| HCMC-BORDER-LEAF01 | HCM | 2001:db8:10:ffff::13 |
| HCMC-BORDER-LEAF02 | HCM | 2001:db8:10:ffff::19 |
| HCMC-CORE-SW01 | HCM | 2001:db8:10:ffff::12 |
| HCMC-CORE-SW02 | HCM | 2001:db8:10:ffff::18 |
| HCMC-DIST-SW01 | HCM | 2001:db8:10:ffff::11 |
| HCMC-DIST-SW02 | HCM | 2001:db8:10:ffff::17 |
| HCMC-EDGE-RTR01 | HCM | 2001:db8:10:ffff::b |
| HCMC-EDGE-RTR02 | HCM | 2001:db8:10:ffff::c |
| HCMC-SPINE01 | HCM | 2001:db8:10:ffff::14 |
| HCMC-SPINE02 | HCM | 2001:db8:10:ffff::1a |
