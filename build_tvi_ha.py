#!/usr/bin/env python3
"""Dựng lab HA ba miền từ template IOSv, IOSvL2 và VPCS. Python 3.10+.
API theo gns3(1).py: v3 Bearer hoặc v2 Basic, POST template rồi PUT tên node.

    python build_tvi_ha.py --plan
    python build_tvi_ha.py --export-config configs-ha
    python build_tvi_ha.py --stages
    python build_tvi_ha.py --host 10.8.0.1 --inventory
    python build_tvi_ha.py --host 10.8.0.1
    python build_tvi_ha.py --host 10.8.0.1 --project-id UUID --configure HCM-ASW-FIN HCM-FIN-1 HCM-FIN-2
    python build_tvi_ha.py --host 10.8.0.1 --start hcm-fin
    python build_tvi_ha.py --host 10.8.0.1 --stop hcm-fin
    python build_tvi_ha.py --host 10.8.0.1 --backup HCM-ASW-FIN

Project mặc định là TVI_3Sites_HA. Switch access và switch bàn giao WAN dùng IOSvL2.
Thêm --nat lúc build để gắn node NAT GNS3, sau đó tự cấu hình uplink này.
--project-id UUID chọn project có sẵn. Thêm --clean khi muốn xóa mọi node, dây
và cấu hình gắn với node trong đúng project đó rồi dựng lại từ đầu.
Lưu IOS bằng write memory, VPCS bằng save trước khi dừng một lượt.
Sửa ZONES để thay VLAN/subnet, topology() để thay vai trò và dây.

--configure mở từng console để bạn cấu hình/lưu trong UI. Không nêu tên node
thì duyệt lần lượt toàn bộ project. --config-dir DIR tự động nạp DIR/TEN-NODE.cfg
cho IOS và DIR/vpcs/TEN-NODE.txt cho VPCS qua Telnet, rồi lưu và kiểm chứng
startup-config/show ip trước khi tắt node. Thêm --auto để chạy một mạch không
cần bấm phím từng node, --skip NODE để bỏ qua node đã cấu hình.
File .cfg chứa lệnh bên trong configure terminal. Bỏ enable, conf t, end và
write memory khỏi file. (Chỉ --backup cần cài thêm Netmiko.)
"""
import argparse
import base64
import ipaddress
import json
import math
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from getpass import getpass
from pathlib import Path
from uuid import UUID
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class Node:
    kind: str
    x: int
    y: int
    role: str
    vlan: int = 0
    tagged_uplink: bool = False


@dataclass(frozen=True)
class Wire:
    left: str
    lp: int
    right: str
    rp: int
    purpose: str
    subnet: str = ""  # Với /30, đầu trái có IP đầu tiên, đầu phải có IP thứ hai.
    bundle: int = 0
    cost: int = 10


@dataclass(frozen=True)
class Zone:
    site: str
    label: str
    vlan: int
    subnet: str
    parent: str
    uplink: int
    x: int
    y: int

    @property
    def switch(self):
        return f"{self.site}-ASW-{self.label}"

    @property
    def hosts(self):
        if self.label == "FIN":
            return {"HCM-FIN-1": 6, "HCM-FIN-2": 7}
        return {f"{self.site}-HOST-{self.label}": 10}


DIST = "HCMC-DIST-SW01"
CORE = "HCMC-CORE-SW01"
LEAF = "HCMC-BORDER-LEAF01"
SPINE = "HCMC-SPINE01"
EDGE = {site: prefix + "-EDGE-RTR01" for site, prefix in
        [("HCM", "HCMC"), ("DN", "DANANG"), ("HN", "HANOI")]}
CAMPUS = {"DN": "DANANG-CORE-SW01", "HN": "HANOI-CORE-SW01"}
MPLS = "WAN-MPLS-HANDOFF"
NAT = "NAT-INTERNET"
EXT = "EXT-PC"
ZONES = (
    Zone("HCM","EXEC",10,"10.10.1.0/26",DIST,1,-2680,375),
    Zone("HCM","FIN",11,"10.10.1.64/26",DIST,2,-2480,375),
    Zone("HCM","ENG",20,"10.10.2.0/25",DIST,3,-2280,375),
    Zone("HCM","RESEARCH",22,"10.10.2.128/25",DIST,4,-2080,375),
    Zone("HCM","OFFICE",21,"10.10.16.0/24",DIST,5,-1880,375),
    Zone("HCM","VOICE",48,"10.10.32.0/24",DIST,6,-1680,375),
    Zone("HCM","GUEST",60,"10.10.40.0/24",DIST,7,-1480,375),
    Zone("HCM","MGMT",99,"10.10.99.0/26",DIST,8,-1280,375),
    Zone("HCM","INFRA",50,"10.10.64.0/26",LEAF,2,-1000,375),
    Zone("HCM","APP",61,"10.10.68.0/26",LEAF,3,-800,375),
    Zone("HCM","DB",62,"10.10.72.0/27",LEAF,4,-600,375),
    Zone("HCM","DMZ",70,"10.10.80.0/24",EDGE["HCM"],3,-2300,-305),
    Zone("DN","LOG",30,"10.30.30.0/24",CAMPUS["DN"],1,0,375),
    Zone("DN","IOT",40,"10.30.64.0/24",CAMPUS["DN"],2,220,375),
    Zone("DN","GUEST",60,"10.30.60.0/24",CAMPUS["DN"],3,440,375),
    Zone("DN","MGMT",99,"10.30.240.0/26",CAMPUS["DN"],4,660,375),
    Zone("HN","RND",20,"10.20.20.0/23",CAMPUS["HN"],1,1200,375),
    Zone("HN","AI",25,"10.20.24.0/24",CAMPUS["HN"],2,1420,375),
    Zone("HN","GUEST",60,"10.20.60.0/24",CAMPUS["HN"],3,1640,375),
    Zone("HN","MGMT",99,"10.20.240.0/26",CAMPUS["HN"],4,1860,375),
)
# Thông số IPv4 cho các mạng WAN dùng chung.
SITE_NUMBER = {"HCM": 10, "DN": 30, "HN": 20}
IPV6_SITE_ID = {"HCM": 0x10, "HN": 0x20, "DN": 0x30}
HANDOFF_HOST = {"HCM": 1, "HN": 2, "DN": 3}
HANDOFF_NET = "172.31.250.0/29"
EXT_NET = "203.0.113.0/27"


def second(name):
    if not name.endswith("01"):
        raise ValueError(f"Thiết bị không có cặp: {name}")
    return name[:-2] + "02"


LEAF2 = second(LEAF)
WAN_SITES = ("HCM", "HN", "DN")
SITE_AS = {site: 65100 + SITE_NUMBER[site] for site in WAN_SITES}
AS_ISP = {"ISP-A": 65001, "ISP-B": 65002}
PAIR_NETS = {("HCM", "HN"): 12, ("HCM", "DN"): 13, ("HN", "DN"): 23}


def home(zone):
    return LEAF2 if zone.site == "HCM" and zone.label == "DB" else zone.parent


def wan_edge(site, provider):
    return EDGE[site] if provider == "ISP-A" else second(EDGE[site])


def topology(access, nat, instances=None):
    nodes = {
        "ISP-A": Node("router", -450, -1010, "Internet A / AS 65001"),
        "ISP-B": Node("router", 1080, -1010, "Internet B / AS 65002"),
        MPLS: Node("switch", 340, -820, "Bàn giao WAN riêng L2, VLAN 1"),
        EXT: Node("vpcs", -880, -1010, "Máy ngoài mô phỏng"),
        EDGE["HCM"]: Node("router", -1700, -575, "WAN A và DMZ"),
        CORE: Node("switch", -1710, -355, "Core01"),
        DIST: Node("switch", -2220, -80, "Distribution01 / HSRP"),
        LEAF: Node("switch", -980, 80, "Leaf01 / Infra và App"),
        SPINE: Node("router", -980, -140, "Spine01 / Fabric L3"),
    }
    pairs = [
        (EDGE["HCM"], 290, 0), (CORE, 290, 0), (DIST, 380, 0),
        (LEAF, 430, 0), (SPINE, 430, 0),
    ]
    for site, x in (("DN", 240), ("HN", 1480)):
        nodes[EDGE[site]] = Node("router", x-155, -575, "WAN A")
        nodes[CAMPUS[site]] = Node("switch", x-155, -170, "Core/Dist01 / HSRP")
        pairs.extend(((EDGE[site], 310, 0), (CAMPUS[site], 310, 0)))
    for primary, dx, dy in pairs:
        a = nodes[primary]
        nodes[second(primary)] = Node(a.kind, a.x + dx, a.y + dy, "Thiết bị 02 trong cặp " + primary)

    wires = []
    def routed(left, lp, right, rp, subnet, purpose, cost=10):
        wires.append(Wire(left, lp, right, rp, purpose, subnet, cost=cost))

    def lag(left, lp, right, rp, subnet):
        wires.append(Wire(left, lp, right, rp, "Po1 LACP / SVI252", subnet, bundle=1, cost=35))
        wires.append(Wire(left, lp+1, right, rp+1, "Po1 LACP / member 2", bundle=1))

    for port, site in enumerate(WAN_SITES):
        for provider, prefix in (("ISP-A", "192.0.2"), ("ISP-B", "198.51.100")):
            edge = wan_edge(site, provider)
            edge_port = 0 if provider == "ISP-A" else 1
            routed(provider, port, edge, edge_port, f"{prefix}.{4*port}/30", f"WAN {site}")
            offset = port + (0 if provider == "ISP-A" else 3)
            addr = ipaddress.ip_network(HANDOFF_NET)[offset+1]
            wires.append(Wire(MPLS, offset, edge, 4, f"Bàn giao L2 riêng {addr}/29"))
    wires.append(Wire("ISP-A", 3, EXT, 0, f"EXT {EXT_NET}, ISP .1 / VPCS .10"))
    routed("ISP-A", 4, "ISP-B", 3, "172.31.254.0/30", "Peering nhà mạng")

    routed(DIST, 0, CORE, 0, "10.10.252.0/30", "Đường core chính cần thử shutdown", 5)
    routed(CORE, 1, LEAF, 0, "10.10.252.4/30", "Core01 ↔ Leaf01", 55)
    routed(CORE, 2, EDGE["HCM"], 2, "10.10.252.8/30", "Core01 ↔ Edge01", 5)
    routed(LEAF, 1, SPINE, 0, "10.10.252.12/30", "Fabric L3", 5)
    hcm_extra = [
        (DIST, 9, second(CORE), 0, "Dist01 ↔ Core02", 15),
        (second(DIST), 0, CORE, 3, "Dist02 ↔ Core01", 15),
        (second(DIST), 9, second(CORE), 3, "Dist02 ↔ Core02", 5),
        (second(CORE), 2, EDGE["HCM"], 5, "Core02 ↔ Edge01", 15),
        (CORE, 4, second(EDGE["HCM"]), 2, "Core01 ↔ Edge02", 15),
        (second(CORE), 4, second(EDGE["HCM"]), 5, "Core02 ↔ Edge02", 5),
        (second(CORE), 1, LEAF, 5, "Core02 ↔ Leaf01", 55),
        (CORE, 5, LEAF2, 0, "Core01 ↔ Leaf02", 55),
        (second(CORE), 5, LEAF2, 5, "Core02 ↔ Leaf02", 55),
        (LEAF, 6, second(SPINE), 0, "Leaf01 ↔ Spine02", 15),
        (LEAF2, 1, SPINE, 1, "Leaf02 ↔ Spine01", 5),
        (LEAF2, 6, second(SPINE), 1, "Leaf02 ↔ Spine02", 15),
    ]
    for offset, (left, lp, right, rp, purpose, cost) in enumerate(hcm_extra, 4):
        routed(left, lp, right, rp, f"10.10.252.{4*offset}/30", purpose, cost)
    lag(CORE, 6, second(CORE), 6, "10.10.252.64/30")

    for site in CAMPUS:
        switch, edge = CAMPUS[site], EDGE[site]
        prefix = f"10.{SITE_NUMBER[site]}.252."
        routed(edge, 2, switch, 0, prefix + "0/30", "Edge01 ↔ Core01", 5)
        routed(edge, 5, second(switch), 0, prefix + "4/30", "Edge01 ↔ Core02", 15)
        routed(second(edge), 2, switch, 5, prefix + "8/30", "Edge02 ↔ Core01", 15)
        routed(second(edge), 5, second(switch), 5, prefix + "12/30", "Edge02 ↔ Core02", 5)
        lag(switch, 6, second(switch), 6, prefix + "16/30")

    for zone in ZONES:
        primary = home(zone)
        tagged = zone.label != "DMZ"
        dual = zone.parent != LEAF
        nodes[zone.switch] = Node("ios", zone.x, zone.y, "Access " + zone.label, zone.vlan, tagged)
        purpose = ("Trunk" if tagged else "Untagged") + f" VLAN {zone.vlan}"
        wires.append(Wire(primary, zone.uplink, zone.switch, 0, purpose))
        if dual:
            wires.append(Wire(second(primary), zone.uplink, zone.switch, 3, purpose))
        for index, host in enumerate(zone.hosts, 1):
            x = zone.x + ((index-1)*100-50 if len(zone.hosts)>1 else 0)
            y = zone.y + 170
            if zone.label == "DMZ":
                x, y = zone.x - 260, zone.y
            nodes[host] = Node("vpcs", x, y, f"VLAN {zone.vlan}")
            wires.append(Wire(zone.switch, index, host, 0, f"Access VLAN {zone.vlan}"))
    if nat or NAT in (instances or {}):
        nodes[NAT] = Node("nat", -450, -1210, "Internet qua compute GNS3")
        wires.append(Wire("ISP-A", 5, NAT, 0, "Uplink NAT GNS3 tùy chọn"))
    return nodes, wires


@dataclass(frozen=True)
class Stage:
    names: tuple
    goal: str


def stages():
    return {
        "hcm-fin": Stage(("HCM-ASW-FIN", "HCM-FIN-1", "HCM-FIN-2"), "VLAN 11 và MAC learning"),
        "hcm-core-ha": Stage((DIST, CORE, second(CORE), EDGE["HCM"], "HCM-ASW-FIN", "HCM-FIN-1"),
                             "OSPF có hai đường. Shutdown NIC0 trên Dist01"),
        "hcm-hsrp": Stage((DIST, second(DIST), CORE, EDGE["HCM"], "HCM-ASW-FIN", "HCM-FIN-1"),
                          "Ping Edge, shutdown SVI11 trên Dist01 và quan sát HSRP"),
        "dc-fabric": Stage((LEAF, LEAF2, SPINE, second(SPINE), "HCM-ASW-APP", "HCM-ASW-DB",
                            "HCM-HOST-APP", "HCM-HOST-DB"), "App đến DB qua fabric"),
    }


def port_pair(spec, index):
    return (0,index) if spec.kind == "builtin" else (index,0)


def port_label(spec, i):
    if spec.kind in ("router","switch","ios"):
        return f"NIC{i}"  # Thứ tự adapter GNS3. Tên Gi thực phụ thuộc template.
    return f"Ethernet{i}" if spec.kind == "builtin" else ("nat0" if spec.kind=="nat" else "eth0")


def validate(nodes, wires, groups):
    used = set()
    subnets = [ipaddress.ip_network(s) for s in [HANDOFF_NET,EXT_NET,*[z.subnet for z in ZONES]]]
    for wire in wires:
        for name, i in ((wire.left, wire.lp),(wire.right, wire.rp)):
            end = (name, *port_pair(nodes[name],i))
            if end in used:
                raise ValueError(f"Hai dây dùng chung cổng {end}")
            used.add(end)
        if wire.subnet:
            subnets.append(ipaddress.ip_network(wire.subnet))
    for i, subnet in enumerate(subnets):
        if any(subnet.overlaps(other) for other in subnets[i+1:]):
            raise ValueError(f"Subnet trùng {subnet}")
    for key, group in groups.items():
        names = set(group.names)
        if key == "hcm-internet" and NAT not in nodes:
            continue
        if len(names)!=len(group.names) or names - nodes.keys():
            raise ValueError(f"Lượt {key} có tên node sai hoặc bị lặp")
        reachable = {group.names[0]}
        while True:
            before = len(reachable)
            for link in wires:
                if {link.left,link.right} <= names and {link.left,link.right} & reachable:
                    reachable.update((link.left,link.right))
            if before == len(reachable):
                break
        if reachable != names:
            raise ValueError(f"Lượt {key} thiếu node trung chuyển")


def print_plan(nodes, wires):
    print(f"{len(nodes)} node, {len(wires)} dây. NIC0, NIC1... là thứ tự adapter GNS3 từ 0.")
    print("Đối chiếu tên Gi thực ở nhãn cổng GNS3 và show ip interface brief trên IOS.\n")
    print("Vai trò các thiết bị hạ tầng")
    for name, spec in nodes.items():
        if name == MPLS or spec.kind not in ("vpcs", "ios", "builtin"):
            print(f"  {name:<22} {spec.role}")
    print("\nBảng cổng")
    for w in wires:
        description = w.purpose
        if w.subnet:
            net = ipaddress.ip_network(w.subnet)
            description += f" | {net[1]}/{net.prefixlen} ↔ {net[2]}/{net.prefixlen}"
        print(f"{w.left} {port_label(nodes[w.left],w.lp)} ↔ {w.right} {port_label(nodes[w.right],w.rp)} | {description}")
    print("\nĐịa chỉ để bạn tự cấu hình. Lệnh ip bên dưới nhập tại VPCS.")
    for z in ZONES:
        net = ipaddress.ip_network(z.subnet)
        print(f"{z.site} VLAN {z.vlan:<2} {z.label:<9} {net} | GW {net[1]} tại {home(z)}")
        for host, offset in z.hosts.items():
            print(f"  {host}: ip {net[offset]}/{net.prefixlen} {net[1]}")
    print(f"  {EXT}: ip {ipaddress.ip_network(EXT_NET)[10]}/27 {ipaddress.ip_network(EXT_NET)[1]}")


def print_stages(nodes, groups):
    for name, group in groups.items():
        count = sum(nodes[n].kind in ("ios","switch","router") for n in group.names if n in nodes)
        print(f"{name:<20} {count} Cisco | {group.goal}\n  {', '.join(group.names)}")


class APIError(RuntimeError):
    def __init__(self,status,method,path,detail):
        self.status=status
        super().__init__(f"HTTP {status} · {method} {path} · {detail}")


class GNS3Client:
    """Giao diện GNS3Client(host, port, user, password, token) và req() của gns3(1).py."""

    def __init__(self, host, port, user, password, token, *, scheme="http", api_version="auto", no_auth=False):
        self.root = f"{scheme}://{host}:{port}"
        self.api_prefix = "/v2" if api_version == "2" or no_auth else "/v3"
        self.headers = {"Accept": "application/json, text/plain, */*", "Content-Type": "application/json"}
        if no_auth:
            return
        if token:
            if self.api_prefix != "/v3":
                raise ValueError("Bearer token dùng cho v3. Với v2 dùng --user hoặc --no-auth.")
            self.headers["Authorization"] = "Bearer " + token
            return
        if self.api_prefix == "/v3" and self._authenticate(user, password or "", api_version):
            return
        self.api_prefix = "/v2"
        basic = base64.b64encode(f"{user}:{password or ''}".encode()).decode()
        self.headers["Authorization"] = "Basic " + basic

    def _authenticate(self, user, password, api_version):
        credentials = {"username": user, "password": password}
        for form in (True, False):
            try:
                result = self.req("POST", "/access/token", credentials, form=form)
            except APIError as exc:
                if form and exc.status in (400, 415, 422):
                    continue
                if exc.status not in (404, 405):
                    raise
                # Một số bản v3 dùng đường dẫn đăng nhập JSON của controller.
                try:
                    result = self.req("POST", "/access/users/authenticate", credentials)
                except APIError as alternate:
                    if api_version == "auto" and alternate.status in (404, 405):
                        return False
                    raise
            if not isinstance(result, dict) or not result.get("access_token"):
                if form:
                    continue
                raise RuntimeError("GNS3 v3 chưa trả access_token. Kiểm tra controller hoặc cung cấp GNS3_TOKEN.")
            self.headers["Authorization"] = "Bearer " + result["access_token"]
            return True

    def req(self, method, path, body=None, *, form=False):
        # GNS3 v3 (FastAPI) có route POST như /nodes/{id}/start yêu cầu body JSON (ít nhất là {}).
        if body is None and method == "POST" and self.api_prefix == "/v3":
            body = {}
        data = None
        headers = self.headers.copy()
        if body is not None:
            if form:
                data = urllib.parse.urlencode(body).encode()
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                data = json.dumps(body).encode()
        else:
            headers.pop("Content-Type", None)
        route = self.api_prefix + path
        request = urllib.request.Request(self.root + route, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read()
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            detail = exc.reason if path.startswith("/access/") else exc.read(1400).decode(errors="replace")
            raise APIError(exc.code, method, route, detail) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"{method} {self.root}{route}: {exc.reason}. Kiểm tra host, port và --scheme.") from exc


def pick_template(templates,kind,override):
    flag={"router":"--router-template","switch":"--switch-template","vpcs":"--vpcs-template"}[kind]
    if override:
        matches=[t for t in templates if override.casefold() in (t["name"].casefold(),t["template_id"].casefold())]
    else:
        matches=[]
        for t in templates:
            name=re.sub(r"[^a-z0-9]","",t["name"].lower())
            is_ios="iosv" in name or "vios" in name
            match=((kind=="router" and is_ios and "l2" not in name)
                   or (kind=="switch" and is_ios and "l2" in name)
                   or (kind=="vpcs" and t.get("template_type")=="vpcs"))
            if match:
                matches.append(t)
    if len(matches)!=1:
        names=", ".join(t["name"] for t in matches) or "không có"
        raise ValueError(f"Template {kind}: {names}. Xem --inventory rồi chọn {flag} với tên đầy đủ hoặc ID.")
    expected="vpcs" if kind=="vpcs" else "qemu"
    if matches[0].get("template_type")!=expected:
        raise ValueError(f"{flag} phải là template {expected}.")
    return matches[0]


def select_compute(api, override):
    if not override:
        return None
    matches = [c for c in api.req("GET", "/computes") if override in (c["compute_id"], c.get("name"))]
    if len(matches) != 1:
        raise ValueError("Kiểm tra --compute bằng --inventory.")
    return matches[0]["compute_id"]


def project_path(api, args, create):
    if args.project_id:
        pid = str(UUID(args.project_id))
        project = api.req("GET",f"/projects/{pid}")
    else:
        name = args.project or f"TVI_3Sites_HA"
        matches = [p for p in api.req("GET","/projects") if p["name"]==name]
        if len(matches)>1:
            raise ValueError("Có nhiều project cùng tên. Chọn bằng --project-id.")
        if matches:
            project = matches[0]
        elif create:
            project = api.req("POST","/projects",{
                "name":name, "auto_start":False, "auto_close":False,
                "scene_width":6000, "scene_height":3000,
            })
        else:
            raise ValueError(f"Chưa có project {name}. Chạy lệnh build trước.")
    path = "/projects/" + project["project_id"]
    if project.get("status") != "opened":
        if project.get("auto_start"):
            raise ValueError("Project cũ đang bật auto_start. Bỏ tùy chọn này trước khi mở trên máy 8 GB.")
        api.req("POST",path+"/open")
    print(f"Project {project['name']} ({project['project_id']})")
    return path


def engine(spec):
    return {"router":"qemu","switch":"qemu","ios":"qemu","builtin":"ethernet_switch"}.get(spec.kind,spec.kind)


def port_counts(nodes, wires):
    counts = dict.fromkeys(nodes,0)
    for w in wires:
        counts[w.left] = max(counts[w.left],w.lp+1)
        counts[w.right] = max(counts[w.right],w.rp+1)
    return counts


def switch_ports(spec, count):
    ports = []
    for i in range(count):
        trunk = (i==0 and spec.tagged_uplink)
        ports.append({
            "name":f"Ethernet{i}", "port_number":i, "type":"dot1q" if trunk else "access",
            "vlan":1 if trunk else (spec.vlan or 1),
        })
    return ports


def ensure_node(api, path, name, spec, previous, template, compute, count):
    node = previous
    if node is None:
        print(f"  Tạo {name} ({template['name'] if template else engine(spec)}, compute {compute})", flush=True)
        body = {"x": spec.x, "y": spec.y, "compute_id": compute}
        if template:
            route = f"{path}/templates/{template['template_id']}"
            node = api.req("POST", route, body)
            node = api.req("PUT", f"{path}/nodes/{node['node_id']}", {"name": name})
        else:
            body.update(name=name, node_type=engine(spec))
            if engine(spec)=="ethernet_switch":
                body["properties"] = {"ports_mapping":switch_ports(spec,count)}
            try:
                node = api.req("POST",path+"/nodes",body)
            except APIError as exc:
                if spec.kind == "builtin" and exc.status == 409 and "could not find dynamips" in str(exc).lower():
                    raise RuntimeError(f"{name}: compute {compute} thiếu Dynamips cho switch tích hợp. "
                                       "Chọn --access ios để dùng IOSvL2, hoặc chọn compute đã có Dynamips cho bản builtin. "
                                       f"Chi tiết: {exc}") from exc
                raise
    route = f"{path}/nodes/{node['node_id']}"
    if not node.get("ports") or (node["node_type"]=="qemu" and not node.get("properties")):
        node = api.req("GET",route)
    if node["node_type"] != engine(spec) or (template and node.get("template_id") not in (None,template["template_id"])):
        raise ValueError(f"{name} dùng loại/template khác. Kiểm tra --access hoặc --project.")
    if node["node_type"]=="qemu":
        adapters = node.get("properties",{}).get("adapters")
        if isinstance(adapters,int) and adapters<count:
            if node.get("status")!="stopped":
                raise ValueError(f"Lưu rồi dừng {name} để tăng số NIC từ {adapters} lên {count}.")
            print(f"  {name}: tăng từ {adapters} lên {count} NIC.",flush=True)
            node = api.req("PUT",route,{"properties":{"adapters":count}})
            if not node.get("ports") or len(node["ports"]) < count:
                node = api.req("GET",route)
    return node


def labels(api, path):
    captions = [
        (-1160,-880,"WAN  |  Hai ISP và mạng bàn giao riêng"),
        (-2260,-145,"TP. HỒ CHÍ MINH  |  10.10.0.0/16"),
        (-2590,-430,"DMZ"),
        (-2600,130,"OFFICE"),
        (-1010,0,"DATA CENTER"),
        (30,-145,"ĐÀ NẴNG  |  10.30.0.0/16"),
        (1210,-145,"HÀ NỘI  |  10.20.0.0/16"),
    ]
    existing = api.req("GET", path + "/drawings")
    for x, y, title in captions:
        # Dấu nhận diện nằm trong SVG nên vẫn hoạt động khi kéo tiêu đề sang vị trí khác.
        marker = f'tvi-label-{abs(x)}-{abs(y)}'
        if any(marker in row.get("svg", "") for row in existing):
            continue
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" id="{marker}" width="510" height="40">'
               f'<text x="2" y="27" fill="#555555" font-family="sans-serif" font-size="19">{escape(title)}</text></svg>')
        api.req("POST", path + "/drawings", {"svg": svg, "x": x, "y": y, "z": -2})


def wire_project(api, path, nodes, wires, instances):
    existing = api.req("GET",path+"/links")
    linked = {frozenset((e["node_id"],e["adapter_number"],e["port_number"]) for e in l["nodes"]) for l in existing}
    planned = {}
    for w in wires:
        ends = []
        titles = []
        for name,i in ((w.left,w.lp),(w.right,w.rp)):
            n = instances[name]
            adapter,port = port_pair(nodes[name],i)
            actual = next((p for p in n.get("ports",[]) if (p["adapter_number"],p["port_number"])==(adapter,port)),None)
            if actual is None:
                raise ValueError(f"{name}: thiếu NIC {i} (adapter {adapter}, port {port}). Kiểm tra Network trong GUI.")
            ends.append((n["node_id"],adapter,port))
            titles.append(f"{name} {actual.get('short_name') or actual.get('name') or port_label(nodes[name],i)}")
        planned[frozenset(ends)] = (ends,titles)
    if linked - planned.keys():
        raise ValueError("Có dây khác sơ đồ trong project. Kiểm tra ở GUI hoặc chọn project riêng bằng --project.")
    for pair,(ends,titles) in planned.items():
        if pair not in linked:
            payload = [{"node_id":nid,"adapter_number":a,"port_number":p} for nid,a,p in ends]
            api.req("POST",path+"/links",{"nodes":payload})
        print("  " + " ↔ ".join(titles))


def read_nodes(api, path):
    rows = api.req("GET",path+"/nodes")
    found = {n["name"]:n for n in rows}
    if len(rows)!=len(found):
        raise ValueError("Tên node bị trùng trong project.")
    return found


def clean_project(api, path, instances):
    """--clean có cùng phạm vi với source: xóa toàn bộ node và các dây nối với chúng."""
    print(f"[CLEAN] Dựng lại {path}, xóa {len(instances)} node và cấu hình của chúng.", flush=True)
    for name, node in instances.items():
        route = f"{path}/nodes/{node['node_id']}"
        if node.get("status") in ("started", "suspended") and node["node_type"] not in (
            "cloud", "nat", "ethernet_hub", "ethernet_switch", "frame_relay_switch", "atm_switch"
        ):
            api.req("POST", route + "/stop")
        api.req("DELETE", route)
        print("  - " + name, flush=True)


def template_for(spec, selected):
    return selected.get("switch" if spec.kind == "ios" else spec.kind)


def resume_renames(api, path, nodes, selected, instances):
    """Tiếp tục khi POST template đã xong nhưng PUT tên chưa tới controller."""
    extra = instances.keys() - nodes.keys()
    if not extra:
        return
    wired = {e["node_id"] for link in api.req("GET", path + "/links") for e in link["nodes"]}
    pending = {}
    for name in nodes.keys() - instances.keys():
        spec = nodes[name]
        template = template_for(spec, selected)
        if template:
            pending[(spec.x, spec.y, template["template_id"])] = name
    fixes = []
    for old_name in sorted(extra):
        node = instances[old_name]
        key = (node.get("x"), node.get("y"), node.get("template_id"))
        name = pending.pop(key, None)
        # Tên do template sinh thường có dạng {name}-{0}, R{0} hoặc PC{0}.
        template = template_for(nodes[name], selected) if name else None
        fmt = (template or {}).get("default_name_format") or "{name}-{0}"
        pattern = re.escape(fmt.replace("{name}", (template or {}).get("name", "")))
        pattern = pattern.replace(re.escape("{0}"), r"\d+")
        if (not name or node.get("status") != "stopped" or node["node_id"] in wired
                or not re.fullmatch(pattern, old_name) or node["node_type"] != engine(nodes[name])):
            raise ValueError(f"Node ngoài sơ đồ: {old_name}. Dùng --project TEN_MOI để dựng riêng."
                             + (f" Nếu build bị ngắt khi đặt tên, kiểm tra rồi đổi tên node thành {name} trong GUI." if name else ""))
        fixes.append((old_name, name))
    for old_name, name in fixes:
        route = f"{path}/nodes/{instances[old_name]['node_id']}"
        instances[name] = api.req("PUT", route, {"name": name})
        del instances[old_name]


def build(api, args, selected, compute):
    path = project_path(api,args,create=True)
    instances = read_nodes(api,path)
    if args.clean:
        clean_project(api, path, instances)
        instances = {}
    nodes, wires = topology(args.access, args.nat, instances)
    validate(nodes, wires, stages())
    resume_renames(api, path, nodes, selected, instances)
    if instances:
        print(f"Tiếp tục với {len(instances)} node đã có trong project.", flush=True)
    counts = port_counts(nodes,wires)
    for name, spec in nodes.items():
        template = template_for(spec, selected)
        # Một template có thể ghim trên VM, template khác chạy ở local, như trong script gốc.
        # Node tích hợp WAN/NAT đi cùng compute của router nếu không chỉ định --compute.
        node_compute = compute or (template or selected["router"]).get("compute_id") or "local"
        instances[name] = ensure_node(api, path, name, spec, instances.get(name), template, node_compute, counts[name])
    wire_project(api,path,nodes,wires,instances)
    try:
        labels(api, path)
    except APIError as exc:
        if exc.status not in (403, 404, 405):
            raise
        print(f"Controller trả HTTP {exc.status} khi vẽ nhãn khu vực. Có thể nhận diện từng khu theo tên node.")
    print(f"Đã dựng {len(nodes)} node và {len(wires)} dây. Dùng --stages để chọn lượt bật.")


def budget_check(api, path, instances, chosen, limit, stopping=()):
    if limit == 0:
        return
    total = 0
    for name,n in instances.items():
        if name in stopping:
            continue
        if n["node_type"]!="qemu" or (name not in chosen and n.get("status")=="stopped"):
            continue
        ram = n.get("properties",{}).get("ram")
        if not isinstance(ram,int):
            detail = api.req("GET",f"{path}/nodes/{n['node_id']}")
            ram = detail.get("properties",{}).get("ram")
        if not isinstance(ram,int) or ram<=0:
            raise ValueError(f"Thiếu thông tin RAM QEMU của {name}. Kiểm tra template trong GNS3.")
        total += ram
    print(f"RAM cấu hình cộng dồn của QEMU trong project sau khi bật: {total} MiB, ngân sách {limit} MiB.")
    if total>limit:
        raise ValueError("Vượt ngân sách QEMU (tính cả node đang chạy hoặc suspend). "
                         "Dừng bớt node cũ, hoặc đặt --budget-mib cao hơn / 0 nếu server đủ RAM.")


class LabPower:
    """Theo dõi các node do chính phiên này bật."""

    def __init__(self, api, path):
        self.api = api
        self.path = path
        self.owned = {}  # tên -> UUID, giữ thứ tự bật để dừng theo thứ tự ngược

    def snapshot(self):
        return read_nodes(self.api, self.path)

    def stop_except(self, names):
        current = self.snapshot()
        for name in reversed(tuple(self.owned)):
            if name in names:
                continue
            node = current.get(name)
            if node and node["node_id"] == self.owned[name] and node.get("status") != "stopped":
                print(f"  STOP {name}", flush=True)
                self.api.req("POST", f"{self.path}/nodes/{node['node_id']}/stop")
            del self.owned[name]

    def select(self, ordered, limit, leave_off=(), pause=2):
        wanted = set(ordered)
        current = self.snapshot()
        missing = wanted - current.keys()
        if missing:
            raise ValueError("Thiếu node trong project: " + ", ".join(sorted(missing)))
        release = {
            name for name, nid in self.owned.items()
            if name not in wanted and current.get(name, {}).get("node_id") == nid
        }
        left_on = [name for name in leave_off if name in current and name not in release
                   and current[name].get("status") != "stopped"]
        if left_on:
            raise ValueError("Để kiểm chứng đường này, dừng trong UI: " + ", ".join(left_on))
        budget_check(self.api, self.path, current, wanted, limit, release)
        self.stop_except(wanted)
        current = self.snapshot()
        budget_check(self.api, self.path, current, wanted, limit)
        for name in ordered:
            node = current[name]
            if node["node_type"] not in ("qemu", "vpcs") or node["status"] == "started":
                continue
            if node["status"] not in ("stopped", "suspended"):
                raise ValueError(f"{name} đang {node['status']}. Kiểm tra GNS3.")
            verb = "RESUME" if node["status"] == "suspended" else "START"
            print(f"  {verb} {name}", flush=True)
            # Ghi nhận trước POST để vẫn biết node nào cần kiểm tra nếu HTTP bị ngắt.
            self.owned[name] = node["node_id"]
            self.api.req("POST", f"{self.path}/nodes/{node['node_id']}/start")
            if node["node_type"] == "qemu" and pause:
                time.sleep(pause)
        return self.snapshot()


_ANSI_RE = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")
_TELNET_IAC_RE = re.compile(rb"\xff([\xfb-\xfe])([\x00-\xff])")
_IOS_USER_PROMPT_RE = re.compile(r"(?:^|[\r\n])[A-Za-z0-9][A-Za-z0-9_.-]{0,62}>[ \t]*$")
_IOS_EXEC_PROMPT_RE = re.compile(r"(?:^|[\r\n])[A-Za-z0-9][A-Za-z0-9_.-]{0,62}#[ \t]*$")
_IOS_CFG_PROMPT_RE = re.compile(r"(?:^|[\r\n])[A-Za-z0-9][A-Za-z0-9_.-]{0,62}\([^)\r\n]+\)#[ \t]*$")
_IOS_PROMPT_RE = re.compile(r"(?:^|[\r\n])[A-Za-z0-9][A-Za-z0-9_.-]{0,62}(?:\([^)\r\n]+\))?[>#][ \t]*$")
_IOS_AUTH_RE = re.compile(r"(?:^|[\r\n])(?:Username|Password):\s*$", re.IGNORECASE)
_IOS_DIALOG_RE = re.compile(r"initial configuration dialog\?\s*\[yes/no\]:\s*$", re.IGNORECASE)
_IOS_AUTOINSTALL_RE = re.compile(r"terminate autoinstall\?\s*\[yes\]:\s*$", re.IGNORECASE)
_IOS_RETURN_RE = re.compile(r"Press RETURN to get started!", re.IGNORECASE)
_IOS_CLI_ERR_RE = re.compile(
    r"^(?:%\s*(?:Invalid|Incomplete|Ambiguous|Error|Bad|Overlaps|Duplicate|Cannot|Unknown|Unrecognized|Conflict|Group)"
    r"|%Error\b|Command rejected:)",
    re.IGNORECASE,
)
_VPCS_PROMPT_RE = re.compile(r"(?:^|[\r\n])[^\r\n\x00-\x1f>]{1,80}>[ \t]*$")


def _drain_telnet_text(connection, raw_buf, chunk):
    raw_buf.extend(chunk)
    while True:
        option = _TELNET_IAC_RE.search(raw_buf)
        if not option:
            break
        verb, number = option.groups()
        if verb in (b"\xfb", b"\xfd"):  # WILL -> DONT, DO -> WONT.
            connection.sendall(b"\xff" + (b"\xfe" if verb == b"\xfb" else b"\xfc") + number)
        del raw_buf[option.start():option.end()]
    cut = len(raw_buf)
    if cut >= 2 and raw_buf[-2] == 0xFF and 0xFB <= raw_buf[-1] <= 0xFE:
        cut -= 2
    elif cut >= 1 and raw_buf[-1] == 0xFF:
        cut -= 1
    payload = bytes(raw_buf[:cut])
    del raw_buf[:cut]
    return _ANSI_RE.sub(b"", payload).replace(b"\x00", b"").decode("utf-8", errors="replace")


def _connect_telnet(host, port, deadline):
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"Quá thời gian chờ cổng console Telnet {host}:{port}.")
        try:
            return socket.create_connection((host, port), timeout=min(5.0, remaining))
        except OSError:
            time.sleep(min(1.0, max(0.1, remaining)))


def wait_ios_console(host, port, *, timeout=300):
    """Chờ IOS khởi động xong, tự bỏ qua setup dialog nếu gặp và dừng khi có prompt."""
    deadline = time.monotonic() + timeout
    eof_retries = 0
    while True:
        with _connect_telnet(host, port, deadline) as conn:
            raw_buf = bytearray()
            text = ""
            saw_bytes = False
            confirmed = False
            last_nudge = time.monotonic()
            last_dialog = 0.0
            while (remaining := deadline - time.monotonic()) > 0:
                conn.settimeout(min(3.0, remaining))
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    if time.monotonic() - last_nudge >= 3.0:
                        conn.sendall(b"\r")
                        last_nudge = time.monotonic()
                    continue
                if not chunk:
                    if not saw_bytes and eof_retries < 3:
                        eof_retries += 1
                        break
                    raise RuntimeError(
                        "Console Telnet đóng kết nối ngay — hãy đóng tab console của node này trong GNS3 Web/GUI rồi thử lại."
                    )
                saw_bytes = True
                text = (text + _drain_telnet_text(conn, raw_buf, chunk))[-8192:]
                tail = re.sub(r"[\x07\x08]+", "", text[-1024:])
                now = time.monotonic()
                if (re.search(r"initial configuration dialog\?\s*\[yes/no\]:", tail, re.I)
                        and now - last_dialog >= 5.0):
                    conn.sendall(b"no\r")
                    text = ""
                    last_dialog = now
                    last_nudge = now
                elif _IOS_AUTOINSTALL_RE.search(tail):
                    conn.sendall(b"yes\r")
                    text = ""
                    last_nudge = now
                elif _IOS_AUTH_RE.search(tail):
                    return
                elif _IOS_PROMPT_RE.search(tail):
                    if confirmed:
                        return
                    confirmed = True
                    text = ""
                    conn.sendall(b"\r")
                    last_nudge = now
                elif _IOS_RETURN_RE.search(tail) and now - last_nudge >= 1.5:
                    conn.sendall(b"\r")
                    text = ""
                    last_nudge = now
                elif now - last_nudge >= 4.0:
                    conn.sendall(b"\r")
                    last_nudge = now
            else:
                raise TimeoutError(f"IOS không lên được prompt trong {int(timeout)}s.")
        time.sleep(1.0)


def _ios_exec(conn, raw_buf, command, prompt_re, deadline, *, handle_more=False, confirm_prompts=False, nudge_after=3.0, expect_echo=False):
    if command is not None:
        conn.sendall(command.encode("ascii") + b"\r")
    text = ""
    confirm_at = -1
    confirm_count = 0
    last_rx = time.monotonic()
    last_nudge = last_rx
    while (remaining := deadline - time.monotonic()) > 0:
        conn.settimeout(min(2.0, remaining))
        try:
            chunk = conn.recv(4096)
        except socket.timeout:
            now = time.monotonic()
            # Gửi Enter đánh thức lại prompt nếu syslog bất đồng bộ (%LINK/%SYS) chen sau dấu #.
            if now - last_rx >= nudge_after and now - last_nudge >= nudge_after:
                conn.sendall(b"\r")
                last_nudge = now
            continue
        if not chunk:
            raise ConnectionError("Console IOS đóng kết nối đột ngột.")
        last_rx = time.monotonic()
        text += _drain_telnet_text(conn, raw_buf, chunk)
        tail = re.sub(r"[\x07]+", "", text[-1024:])
        if handle_more and re.search(r"--More--[\s\x08]*$", tail):
            conn.sendall(b" ")
            text = re.sub(r"--More--[\s\x08]*$", "", text)
            last_nudge = time.monotonic()
            continue
        clean_tail = re.sub(r"[\x08]+[ \x08]*", "", tail)
        if confirm_prompts and confirm_count < 2 and len(text) != confirm_at and re.search(
            r"(?:\[confirm\]|overwrite[^?]*\?|destination filename[^?]*\?)\s*$", clean_tail, re.I
        ):
            conn.sendall(b"\r")
            confirm_at = len(text)
            confirm_count += 1
            last_nudge = time.monotonic()
            continue
        if prompt_re.search(clean_tail) and (not expect_echo or not command or command in text):
            return text
    raise TimeoutError(f"IOS không trả prompt khi chạy `{command or '<connect>'}`.")


def _enter_ios_enable(conn, raw_buf, deadline):
    out = _ios_exec(conn, raw_buf, "", _IOS_PROMPT_RE, deadline)
    tail = out[-256:]
    if _IOS_CFG_PROMPT_RE.search(tail):
        _ios_exec(conn, raw_buf, "end", _IOS_EXEC_PROMPT_RE, deadline)
        return
    if _IOS_EXEC_PROMPT_RE.search(tail):
        return
    enable_re = re.compile(r"(?:" + _IOS_PROMPT_RE.pattern + r"|Password:\s*$)", re.I)
    out = _ios_exec(conn, raw_buf, "enable", enable_re, deadline)
    if re.search(r"Password:\s*$", out[-64:], re.I):
        secret = os.getenv("TVI_ENABLE_SECRET", "")
        if not secret:
            raise RuntimeError("IOS yêu cầu enable password. Đặt biến môi trường TVI_ENABLE_SECRET rồi chạy lại.")
        _ios_exec(conn, raw_buf, secret, _IOS_EXEC_PROMPT_RE, deadline)


def _check_ios_line_output(line, output):
    for raw_line in output.splitlines():
        err_line = raw_line.strip()
        if not _IOS_CLI_ERR_RE.match(err_line):
            continue
        lower = err_line.lower()
        if line.lower() == "switchport trunk encapsulation dot1q" and (
            "invalid" in lower or "incomplete" in lower or "ambiguous" in lower or "command rejected" in lower
        ):
            return True
        raise RuntimeError(f"IOS từ chối `{line}`: {err_line}")
    return False


def _startup_contains_command(startup, command):
    normalized = re.sub(r"\s+", " ", startup).casefold()
    if re.sub(r"\s+", " ", command).casefold() in normalized:
        return True
    # IOS merges A and AAAA mappings into one `ip host` startup-config line.
    # Validate the hostname and IPv6 addresses, rather than requiring the
    # input spelling `ipv6 host` to survive normalization byte for byte.
    parts = command.split()
    if parts[:2] != ["ipv6", "host"] or len(parts) < 4:
        return False
    records = re.findall(r"(?im)^\s*(?:ip|ipv6) host " + re.escape(parts[2]) + r"\s+([^\r\n]+)", startup)
    expected = {ipaddress.IPv6Address(value) for value in parts[3:]}
    for record in records:
        actual = set()
        for token in record.split():
            try:
                actual.add(ipaddress.IPv6Address(token))
            except ipaddress.AddressValueError:
                pass
        if expected <= actual:
            return True
    return False


def apply_ios_file(node, host, source, *, boot_timeout=180):
    """Chờ boot, nạp từng dòng qua Telnet đồng bộ theo prompt #, lưu NVRAM và kiểm chứng."""
    if node.get("console_type") != "telnet" or not node.get("console"):
        raise ValueError("Cần console Telnet cho chế độ nạp file IOS.")
    lines = [line.strip() for line in source.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.lstrip().startswith("!")]
    if not lines or any(re.match(r"^(enable|conf(?:igure)?\s+t(?:erminal)?|end|write|copy|reload|erase|delete)(?:\s|$)", line, re.I)
                        for line in lines):
        raise ValueError(f"{source.name}: chỉ nhập các lệnh bên trong configure terminal.")
    wait_ios_console(host, node["console"], timeout=boot_timeout)
    time.sleep(0.5)
    is_switch = any(line.lower().startswith("spanning-tree ") for line in lines)
    expected_host = next((line.split(None, 1)[1].strip() for line in lines if line.lower().startswith("hostname ")), None)
    deadline = time.monotonic() + max(180.0, len(lines) * 2.5)
    with _connect_telnet(host, node["console"], deadline) as conn:
        raw_buf = bytearray()
        _enter_ios_enable(conn, raw_buf, deadline)
        _ios_exec(conn, raw_buf, "terminal length 0", _IOS_EXEC_PROMPT_RE, deadline)
        _ios_exec(conn, raw_buf, "configure terminal", _IOS_CFG_PROMPT_RE, deadline)
        # Tắt tạm syslog trên line con 0 để không chen ngang lúc nạp từng lệnh.
        _ios_exec(conn, raw_buf, "no logging console", _IOS_CFG_PROMPT_RE, deadline)
        skipped_dot1q = 0
        try:
            if is_switch:
                # Đưa switch về VTP transparent để VLAN cũng được ghi trực tiếp vào startup-config.
                _ios_exec(conn, raw_buf, "vtp mode transparent", _IOS_CFG_PROMPT_RE, deadline)
            for line_index, line in enumerate(lines, 1):
                cmd_deadline = min(deadline, time.monotonic() + 45.0)
                out = _ios_exec(conn, raw_buf, line, _IOS_CFG_PROMPT_RE, cmd_deadline)
                if _check_ios_line_output(line, out):
                    skipped_dot1q += 1
                if line_index % 50 == 0:
                    print(f"  {source.stem}: {line_index}/{len(lines)} lệnh", flush=True)
        finally:
            try:
                _ios_exec(conn, raw_buf, "logging console", _IOS_CFG_PROMPT_RE, time.monotonic() + 10.0)
            except Exception:
                pass
        if skipped_dot1q:
            print(f"  [Lưu ý] Đã bỏ qua {skipped_dot1q} dòng 'switchport trunk encapsulation dot1q' (image chỉ hỗ trợ dot1q).")
        _ios_exec(conn, raw_buf, "end", _IOS_EXEC_PROMPT_RE, deadline)
        # Đợi syslog %SYS-5-CONFIG_I thoát khỏi console rồi đồng bộ lại dấu # trước khi lưu/kiểm tra.
        time.sleep(0.4)
        _ios_exec(conn, raw_buf, "", _IOS_EXEC_PROMPT_RE, min(deadline, time.monotonic() + 20.0), nudge_after=1.5)
        _ios_exec(conn, raw_buf, "write memory", _IOS_EXEC_PROMPT_RE, time.monotonic() + 90.0,
                  confirm_prompts=True, nudge_after=5.0)
        startup = _ios_exec(conn, raw_buf, "show startup-config", _IOS_EXEC_PROMPT_RE,
                            time.monotonic() + 45.0, handle_more=True, nudge_after=3.0)
        if not startup.strip() or "startup-config is not present" in startup.lower():
            raise RuntimeError("startup-config chưa được tạo sau lệnh write memory.")
        if expected_host and not re.search(rf"(?m)^hostname\s+{re.escape(expected_host)}\b", startup):
            raise RuntimeError(f"startup-config chưa ghi nhận hostname {expected_host}.")
        ipv6_required = [line.strip() for line in lines if re.match(
            r"^(?:ipv6 unicast-routing|ipv6 address |ipv6 ospf |ipv6 router ospf |ipv6 traffic-filter |ipv6 prefix-list |ipv6 route |ipv6 host |standby \d+ ipv6 |match ipv6 dscp )",
            line.strip(), re.I)]
        missing_ipv6 = [line for line in ipv6_required
                        if not _startup_contains_command(startup, line)]
        # Some IOSvL2 images acknowledge `write memory` before the NVRAM
        # snapshot is immediately readable. Recheck only when IPv6 lines are
        # absent, so transient storage lag does not leave a saved node marked
        # as failed.
        for _ in range(5):
            if not missing_ipv6:
                break
            time.sleep(1.5)
            startup = _ios_exec(conn, raw_buf, "show startup-config", _IOS_EXEC_PROMPT_RE,
                                time.monotonic() + 45.0, handle_more=True, nudge_after=3.0)
            missing_ipv6 = [line for line in ipv6_required
                            if not _startup_contains_command(startup, line)]
        if missing_ipv6:
            raise RuntimeError("startup-config thiếu IPv6 commands: " + "; ".join(missing_ipv6[:8]))
        if is_switch:
            declared_vlans = re.findall(r"(?m)^vlan\s+(\d+)\b", "\n".join(lines))
            if declared_vlans:
                vlan_brief = _ios_exec(conn, raw_buf, "show vlan brief", _IOS_EXEC_PROMPT_RE,
                                       time.monotonic() + 30.0, handle_more=True, nudge_after=3.0)
                missing = [v for v in dict.fromkeys(declared_vlans)
                           if not re.search(rf"(?m)^{re.escape(v)}\s+", vlan_brief)]
                if missing:
                    raise RuntimeError("VLAN chưa hiện trong show vlan brief: " + ", ".join(missing))
    time.sleep(1.5)


def _drain_idle(conn, raw_buf, quiet_s=0.25, max_s=0.8):
    """Đọc hết mọi byte/prompt dư đang trên đường truyền cho tới khi console yên hẳn."""
    deadline = time.monotonic() + max_s
    while (remaining := deadline - time.monotonic()) > 0:
        conn.settimeout(min(quiet_s, remaining))
        try:
            chunk = conn.recv(4096)
        except socket.timeout:
            break
        if not chunk:
            break
        _drain_telnet_text(conn, raw_buf, chunk)


def _vpcs_exec(conn, raw_buf, command, deadline):
    if command is not None:
        _drain_idle(conn, raw_buf, quiet_s=0.05, max_s=0.15)
        conn.sendall(command.encode("ascii") + b"\r")
    text = ""
    while (remaining := deadline - time.monotonic()) > 0:
        nudge = 1.5 if command is None else 5.0
        conn.settimeout(min(nudge, remaining))
        try:
            chunk = conn.recv(4096)
        except socket.timeout:
            conn.sendall(b"\r")
            continue
        if not chunk:
            raise ConnectionError("Console VPCS đóng kết nối (hãy đóng tab console VPCS trong UI nếu đang mở).")
        text += _drain_telnet_text(conn, raw_buf, chunk)
        if _VPCS_PROMPT_RE.search(text):
            return text
    raise TimeoutError(f"Không thấy prompt VPCS khi chạy: {command or '<connect>'}")


def apply_vpcs_file(node, host, source, *, timeout=45):
    """Nạp cấu hình tĩnh từ file vpcs/*.txt, lưu và xác nhận lại bằng show ip."""
    if node.get("console_type") != "telnet" or not node.get("console"):
        raise ValueError("Cần console Telnet cho chế độ nạp file VPCS.")
    lines = [line.strip() for line in source.read_text(encoding="utf-8-sig").splitlines()
             if line.strip() and not line.lstrip().startswith(("!", "#"))]
    if not lines:
        raise ValueError(f"{source.name}: file cấu hình VPCS trống.")
    deadline = time.monotonic() + timeout
    with _connect_telnet(host, node["console"], deadline) as conn:
        raw_buf = bytearray()
        _vpcs_exec(conn, raw_buf, None, deadline)
        _drain_idle(conn, raw_buf, quiet_s=0.25, max_s=0.8)
        for cmd in lines:
            out = _vpcs_exec(conn, raw_buf, cmd, deadline)
            if re.search(r"(?i)\b(?:Invalid|Error|Bad)\b|(?<!Checking for )\bduplicate\b", out):
                raise RuntimeError(f"VPCS từ chối lệnh `{cmd}`: {out.strip()}")
            if re.match(r"^ip\s+", cmd, re.I):
                # Đợi DAD hoàn tất sạch sẽ trước khi chạy save/show ip.
                _drain_idle(conn, raw_buf, quiet_s=0.2, max_s=0.5)
        ip_line = next((line for line in lines if re.match(r"^ip\s+\S+", line, re.I)), None)
        if ip_line:
            expected_ip = ip_line.split()[1].split("/")[0]
            show_out = ""
            for _ in range(3):
                _drain_idle(conn, raw_buf, quiet_s=0.2, max_s=0.5)
                show_out = _vpcs_exec(conn, raw_buf, "show ip", deadline)
                if re.search(rf"(?m)^[ \t]*IP/MASK[ \t]*:[ \t]*{re.escape(expected_ip)}(?:/|\s|$)", show_out):
                    break
                time.sleep(0.5)
            else:
                preview = " | ".join(line.strip() for line in show_out.splitlines() if line.strip())[-200:]
                raise RuntimeError(f"VPCS chưa nhận IP {expected_ip} sau khi save (show ip: {preview}).")
    time.sleep(0.3)


def _backup_via_telnet(host, port):
    """Thu show running-config & show ip interface brief trực tiếp qua Telnet làm phương án dự phòng."""
    deadline = time.monotonic() + 120.0
    with _connect_telnet(host, port, deadline) as conn:
        raw_buf = bytearray()
        _enter_ios_enable(conn, raw_buf, deadline)
        _ios_exec(conn, raw_buf, "terminal length 0", _IOS_EXEC_PROMPT_RE, deadline)
        cfg_raw = _ios_exec(conn, raw_buf, "show running-config", _IOS_EXEC_PROMPT_RE, deadline, handle_more=True)
        if_raw = _ios_exec(conn, raw_buf, "show ip interface brief", _IOS_EXEC_PROMPT_RE, deadline, handle_more=True)

    def _clean(cmd, raw_out):
        lines = raw_out.splitlines()
        if lines and cmd in lines[0]:
            lines = lines[1:]
        if lines and _IOS_EXEC_PROMPT_RE.match("\n" + lines[-1]):
            lines = lines[:-1]
        return "\n".join(lines).strip()

    return _clean("show running-config", cfg_raw), _clean("show ip interface brief", if_raw)


def backup_live(api, args):
    path = project_path(api, args, create=False)
    name = args.backup
    node = read_nodes(api, path).get(name)
    if not node or node.get("node_type") != "qemu" or node.get("status") != "started":
        raise ValueError(f"Bật node Cisco {name} trước khi backup.")
    if node.get("console_type") != "telnet" or not node.get("console"):
        raise ValueError(f"{name} cần console Telnet GNS3.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        raise ValueError("Tên node không hợp lệ cho file backup.")
    args.backup_dir.mkdir(parents=True, exist_ok=True)
    moment = datetime.now().astimezone()
    timestamp = moment.strftime("%Y%m%d-%H%M%S-%f")
    logfile = args.backup_dir / "automation.log"
    console_host = args.console_host or args.host
    try:
        config = interfaces = ""
        try:
            from netmiko import ConnectHandler
            with ConnectHandler(device_type="cisco_ios_telnet", host=console_host,
                                port=node["console"], secret=os.getenv("TVI_ENABLE_SECRET", ""),
                                conn_timeout=15, banner_timeout=30, auth_timeout=30) as connection:
                connection.enable()
                config = connection.send_command("show running-config", read_timeout=90)
                interfaces = connection.send_command("show ip interface brief", read_timeout=30)
        except Exception:
            # Fallback sang engine Telnet nội bộ nếu Netmiko chưa cài hoặc timeout trên phiên chậm.
            config, interfaces = _backup_via_telnet(console_host, node["console"])
        if not config.strip() or re.search(r"(?m)^%\s", config) or not interfaces.strip():
            raise RuntimeError("IOS không trả về dữ liệu show hợp lệ.")
        for suffix, data in (("_backup.cfg", config), ("_interfaces.txt", interfaces)):
            filename = args.backup_dir / (name + "_" + timestamp + suffix)
            with filename.open("x", encoding="utf-8") as out:
                out.write(data + "\n")
            print(filename)
    except Exception as exc:
        with logfile.open("a", encoding="utf-8") as out:
            out.write(f"{moment.isoformat()} FAIL {name} {type(exc).__name__}\n")
        raise RuntimeError(f"Backup {name} gặp {type(exc).__name__}. Kiểm console và automation.log.") from exc
    with logfile.open("a", encoding="utf-8") as out:
        out.write(f"{moment.isoformat()} PASS {name} running-config và IP interfaces\n")


def _config_source_for(config_dir, name, node):
    if not config_dir or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        return None
    if node["node_type"] == "qemu":
        return config_dir / (name + ".cfg")
    if node["node_type"] == "vpcs":
        return config_dir / "vpcs" / (name + ".txt")
    return None


def configure_queue(api, args):
    path = project_path(api, args, create=False)
    power = LabPower(api, path)
    nodes = power.snapshot()
    if set(args.configure) - nodes.keys():
        raise ValueError("Không tìm thấy trong project: " + ", ".join(sorted(set(args.configure) - nodes.keys())))
    skip = {item.strip() for raw in args.skip for item in raw.split(",") if item.strip()}
    if skip - nodes.keys():
        raise ValueError("Không tìm thấy trong --skip: " + ", ".join(sorted(skip - nodes.keys())))
    queue = list(dict.fromkeys(args.configure)) or list(nodes)
    queue = [
        name for name in queue
        if nodes[name]["node_type"] in ("qemu", "vpcs")
        and name not in skip
        and not (args.skip_suspended and nodes[name].get("status") == "suspended")
    ]
    if not queue:
        raise ValueError("Không còn node IOS/VPCS nào để cấu hình.")
    if args.config_dir:
        if not args.config_dir.is_dir():
            raise ValueError("--config-dir cần trỏ tới một thư mục cấu hình có sẵn.")
        if args.auto:
            missing_files = [
                name for name in queue
                if not ((src := _config_source_for(args.config_dir, name, nodes[name])) and src.is_file())
            ]
            if missing_files:
                raise ValueError(f"Thiếu file cấu hình trong {args.config_dir}: " + ", ".join(missing_files))
    # Cho phép các node ngoài hàng đợi đang suspend hoặc chạy được giữ nguyên.
    active_in_queue = [name for name in queue if nodes[name].get("status") == "started"]
    if active_in_queue:
        raise ValueError(
            "Lưu cấu hình và dừng các node đang chạy trong danh sách cấu hình (hoặc dùng --skip): "
            + ", ".join(active_in_queue)
        )
    kept = [
        name for name, node in nodes.items()
        if name not in queue and node["node_type"] in ("qemu", "vpcs") and node.get("status") != "stopped"
    ]
    if kept:
        print(f"Giữ nguyên {len(kept)} node đang chạy/suspend ngoài hàng đợi: " + ", ".join(kept))
    console_host = args.console_host or args.host
    configured = []
    for index, name in enumerate(queue, 1):
        if not args.auto:
            choice = input(f"\n[{index}/{len(queue)}] {name}. Enter bật, n bỏ qua, q thoát: ").strip().lower()
            if choice == "q":
                break
            if choice == "n":
                continue
        else:
            print(f"\n[{index}/{len(queue)}] {name} ({nodes[name]['node_type']})", flush=True)
        current = power.select((name,), args.budget_mib, pause=0)
        node = current[name]
        source = _config_source_for(args.config_dir, name, node)
        if args.auto:
            attempts = 1 + max(0, args.retries)
            last_exc = None
            for attempt_num in range(1, attempts + 1):
                try:
                    if attempt_num > 1:
                        print(f"  [Thử lại {attempt_num}/{attempts}] {name}...", flush=True)
                    if node["node_type"] == "qemu":
                        print(f"  Đợi IOS boot và nạp {source.name}...", flush=True)
                        apply_ios_file(node, console_host, source, boot_timeout=args.boot_wait)
                    else:
                        print(f"  Nạp {source.name} và xác nhận IP...", flush=True)
                        apply_vpcs_file(node, console_host, source)
                    print("  VERIFY OK (đã lưu và kiểm chứng)", flush=True)
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempt_num >= attempts:
                        break
                    print(f"  [Cảnh báo] Lần {attempt_num}/{attempts} ở {name} chưa xong: {exc}", flush=True)
                    if attempt_num == attempts - 1 and attempts >= 3:
                        # Lần cuối thử khởi động sạch lại node nếu console/VM kẹt nặng.
                        print(f"  [Reset] Dừng và bật lại {name} cho lần thử cuối...", flush=True)
                        power.stop_except(())
                        time.sleep(2.5)
                        node = power.select((name,), args.budget_mib, pause=0)[name]
                    else:
                        time.sleep(2.0)
            if last_exc is not None:
                done = ", ".join(configured) if configured else "chưa có"
                raise RuntimeError(
                    f"Lỗi ở {name} sau {attempts} lần thử: {last_exc}. Node vẫn đang bật để bạn kiểm tra trong UI. "
                    f"Các node đã lưu xong ({len(configured)}): {done}"
                ) from last_exc
            power.stop_except(())
            configured.append(name)
            continue
        print(f"Mở console {name} trong GNS3. IOS lưu bằng write memory, VPCS dùng save.")
        if source and source.is_file():
            print(f"Đóng tab console của {name} nếu đang mở, rồi chọn nạp tự động {source.name}.")
            upload = input("a nạp file và lưu, Enter để cấu hình tay, q để thoát và giữ node bật: ").strip().lower()
            if upload == "q":
                return
            if upload == "a":
                try:
                    if node["node_type"] == "qemu":
                        apply_ios_file(node, console_host, source, boot_timeout=args.boot_wait)
                    else:
                        apply_vpcs_file(node, console_host, source)
                    print("Đã nạp, lưu và kiểm chứng xong (startup-config / show ip OK).")
                except Exception as exc:
                    print(f"Nạp file gặp lỗi: {type(exc).__name__}: {exc}\nNode vẫn bật. Kiểm tra console trước khi lưu.")
        while True:
            answer = input("Đã lưu và muốn qua node tiếp theo? Enter xác nhận, q thoát và giữ node bật: ").strip().lower()
            if answer == "q":
                return
            if not answer:
                break
        power.stop_except(())
        configured.append(name)
    print(f"Đã xác nhận lưu {len(configured)} node: " + ", ".join(configured))


def run_stage(api, args, key, groups):
    path = project_path(api,args,create=False)
    instances = read_nodes(api,path)
    group = groups[key]
    specs,_ = topology(args.access, False, instances)
    for name in group.names:
        if name not in instances:
            tip = " Chạy build với --nat để thêm ngõ ra Internet thật." if name==NAT else " Chạy lại build để hoàn tất."
            raise ValueError("Thiếu node " + name + "." + tip)
        if instances[name]["node_type"]!=engine(specs[name]):
            raise ValueError(f"{name} khác loại dự kiến. Kiểm tra --project và --access.")
    action = "start" if args.start else "stop"
    if args.start:
        budget_check(api,path,instances,set(group.names),args.budget_mib)
    else:
        print("Dừng các node đang chạy trong lượt, kể cả node dùng chung với lượt khác.")
    for name in (group.names if args.start else reversed(group.names)):
        n = instances[name]
        if n["node_type"] not in ("qemu","vpcs"):
            continue  # NAT và switch tích hợp hoạt động theo project.
        status = n.get("status")
        if status == ("started" if args.start else "stopped"):
            continue
        verb = "resume" if args.start and status == "suspended" else action
        print(f"  {verb}: {name}",flush=True)
        api.req("POST",f"{path}/nodes/{n['node_id']}/{action}")
    print(f"{key} | {group.goal}")
    if args.start:
        print("Chờ IOS vào được console; cấu hình và quan sát ping tại thiết bị.")
        if MPLS in group.names and specs[MPLS].kind == "switch":
            print(f"Trên {MPLS}, đặt NIC0, NIC1 và NIC2 ở switchport mode access, switchport access vlan 1 và no shutdown.")


def cli_port(nodes, name, index):
    if nodes[name].kind == "router":
        return f"GigabitEthernet0/{index}"
    return f"GigabitEthernet{index//4}/{index%4}"


def block(lines, context, *commands):
    lines.extend([context, *(" " + command for command in commands), "exit"])


def interface_address(network, offset):
    return f"ip address {network[offset]} {network.netmask}"


def ospf_port(cost):
    return ("ip ospf 10 area 0", "ip ospf network point-to-point", f"ip ospf cost {cost}")


def prefix_list(lines, name, networks):
    for seq, network in enumerate(networks, 1):
        lines.append(f"ip prefix-list {name} seq {seq*5} permit {network}")


def configure_isp(lines, provider, networks, nodes):
    # Link to external VPCS plus the underlay prefixes only.
    if provider == "ISP-A":
        block(lines, "interface " + cli_port(nodes, provider, 3),
              interface_address(ipaddress.ip_network(EXT_NET), 1), "no shutdown")
    opposite = "ISP-B" if provider == "ISP-A" else "ISP-A"
    peering_ip = "172.31.254.2" if provider == "ISP-A" else "172.31.254.1"
    commands = [f"neighbor {peering_ip} remote-as {AS_ISP[opposite]}"]
    for port, site in enumerate(WAN_SITES):
        network = networks[provider, site]
        commands.extend([f"neighbor {network[2]} remote-as {SITE_AS[site]}",
                         f"network {network.network_address} mask {network.netmask}"])
    if provider == "ISP-A":
        net = ipaddress.ip_network(EXT_NET)
        commands.append(f"network {net.network_address} mask {net.netmask}")
    block(lines, f"router bgp {AS_ISP[provider]}", "bgp log-neighbor-changes", *commands)


def protect_gre(lines, peer_ip, index, psk):
    label = f"TVI-{index}"
    lines.extend([f"crypto ikev2 keyring {label}", " peer REMOTE", f"  address {peer_ip}",
                  f"  pre-shared-key {psk}", " exit", "exit"])
    block(lines, "crypto ikev2 profile " + label, f"match identity remote address {peer_ip} 255.255.255.255",
          "authentication local pre-share", "authentication remote pre-share", "keyring local " + label)
    block(lines, "crypto ipsec profile " + label, "set transform-set TVI-ESP", "set ikev2-profile " + label)
    return "tunnel protection ipsec profile " + label


def site_summary(site):
    return ipaddress.ip_network(f"10.{SITE_NUMBER[site]}.0.0/16")


def ipv6_site_prefix(site):
    """RFC 3849 documentation /48, kept separate from any production allocation."""
    return ipaddress.ip_network(f"2001:db8:{IPV6_SITE_ID[site]:x}::/48")


def ipv6_zone_prefix(zone):
    # Ordinal is deliberately independent of VLAN decimal/hex notation.
    ordinal = [z for z in ZONES if z.site == zone.site].index(zone) + 1
    address = ipaddress.IPv6Address(int(ipv6_site_prefix(zone.site).network_address) | (ordinal << 64))
    return ipaddress.ip_network(f"{address}/64", strict=False)


def ipv6_loopback(site, index):
    # A dedicated ffff::/64 inside the site's /48, with a stable host ID.
    address = int(ipv6_site_prefix(site).network_address) | (0xffff << 64) | index
    return ipaddress.IPv6Address(address)


def ipv6_gateway_addresses(zone, active_pair):
    prefix = ipv6_zone_prefix(zone)
    if active_pair:
        return (prefix.network_address + 2, prefix.network_address + 3, prefix.network_address + 1)
    return (prefix.network_address + 1,)


def ipv6_hsrp_group(zone):
    # IOSvL2 uses one HSRP address family per group number; keep the existing
    # IPv4 VLAN group and allocate the parallel IPv6 group from a separate range.
    return 1000 + zone.vlan


def add_ipv6_config(ios, vpcs, loopbacks, nodes, wires, rubric=False):
    """Add a dual-stack IPv6 overlay while retaining the existing IPv4 config."""
    routed = set(loopbacks)
    site_by_node = {name: site for site, edge in EDGE.items() for name in (edge, second(edge))}
    site_by_node.update({DIST:"HCM", CORE:"HCM", LEAF:"HCM", SPINE:"HCM",
                         **{name:site for site,name in CAMPUS.items()}})
    site_by_node.update({second(name):site for name,site in list(site_by_node.items()) if name.endswith("01")})
    for name in routed:
        ios[name].append("ipv6 unicast-routing")
        rid = ipaddress.IPv4Address(loopbacks[name])
        block(ios[name], "ipv6 router ospf 10", f"router-id {rid}", "passive-interface default")
        loop6 = ipv6_loopback(site_by_node[name], int(ipaddress.IPv4Address(loopbacks[name])) & 0xff)
        block(ios[name], "interface Loopback0", f"ipv6 address {loop6}/128",
              "ipv6 ospf 10 area 0")

    # Site links and routed VLANs get deterministic point-to-point /64s from a
    # separate documentation block. Zone access links are L2 and skipped.
    link_map = {}
    transit_index = 1
    for wire in wires:
        if not wire.subnet or wire.left not in routed or wire.right not in routed:
            continue
        prefix = ipaddress.ip_network(f"2001:db8:ff00:{transit_index:x}::/64")
        link_map[(wire.left, wire.lp, wire.right, wire.rp)] = prefix
        for idx, (name, port) in enumerate(((wire.left, wire.lp), (wire.right, wire.rp)), 1):
            # The LACP pair's routed boundary is its SVI, never its member ports.
            iface = "Vlan252" if wire.bundle else cli_port(nodes, name, port)
            block(ios[name], "interface " + iface, f"ipv6 address {prefix.network_address + idx}/64",
                  "ipv6 ospf 10 area 0", f"ipv6 ospf cost {wire.cost}")
            block(ios[name], "ipv6 router ospf 10", "no passive-interface " + iface)
        transit_index += 1

    # Campus and server VLAN interfaces. HSRP IPv6 virtual address ::1 is also
    # the endpoint default router; physical SVI addresses use ::2 and ::3.
    for zone in ZONES:
        prefix = ipv6_zone_prefix(zone)
        primary = home(zone)
        active_pair = zone.parent != LEAF
        gateways = (primary, second(primary)) if active_pair else (primary,)
        addresses = ipv6_gateway_addresses(zone, active_pair)
        for idx, name in enumerate(gateways):
            iface = cli_port(nodes, name, zone.uplink) if zone.label == "DMZ" else f"Vlan{zone.vlan}"
            commands = [f"ipv6 address {addresses[idx]}/64", "ipv6 ospf 10 area 0"]
            if active_pair:
                group = ipv6_hsrp_group(zone)
                commands.extend([f"standby {group} ipv6 {addresses[2]}/64",
                                 f"standby {group} priority {110 if idx == 0 else 100}",
                                 f"standby {group} preempt"])
            block(ios[name], "interface " + iface, *commands)

        for host, offset in zone.hosts.items():
            # VPCS stores both addresses and accepts a static IPv6 default router.
            vpcs[host] = vpcs[host].rstrip() + f"\nip {prefix.network_address + offset}/64 {addresses[2] if active_pair else addresses[0]}\nsave\n"

    # GRE remains IPv4-transported; MP-BGP carries the IPv6 site routes.
    tunnel_addresses = {}
    for provider_id, provider in enumerate(("ISP-A", "ISP-B"), 1):
        for (left, right), pair_id in PAIR_NETS.items():
            prefix = ipaddress.ip_network(f"2001:db8:100:{provider_id * 0x100 + pair_id:x}::/64")
            for site in (left, right):
                name = wan_edge(site, provider)
                own_id = 1 if site == left else 2
                peer_id = 3 - own_id
                local = prefix.network_address + own_id
                remote = prefix.network_address + peer_id
                tunnel_addresses[name, pair_id] = (local, remote)
                block(ios[name], f"interface Tunnel{pair_id}", f"ipv6 address {local}/64")

    provider6 = {}
    provider_port = {"ISP-A": 0, "ISP-B": 1}
    for provider in AS_ISP:
        isp_port = {"HCM": 0, "HN": 1, "DN": 2}
        for site in WAN_SITES:
            segment = 0x101 if provider == "ISP-A" else 0x102
            prefix = ipaddress.ip_network(f"2001:db8:{segment:x}:{IPV6_SITE_ID[site]:x}::/64")
            edge = wan_edge(site, provider)
            edge_if = cli_port(nodes, edge, provider_port[provider])
            isp_if = cli_port(nodes, provider, isp_port[site])
            edge_addr, isp_addr = prefix.network_address + 1, prefix.network_address + 2
            provider6[provider, site] = (edge_addr, isp_addr)
            block(ios[edge], "interface " + edge_if, f"ipv6 address {edge_addr}/64")
            block(ios[provider], "interface " + isp_if, f"ipv6 address {isp_addr}/64")

    for site in WAN_SITES:
        prefix = ipv6_site_prefix(site)
        for provider in AS_ISP:
            name = wan_edge(site, provider)
            neighbors = []
            for (left, right), pair_id in PAIR_NETS.items():
                if site in (left, right):
                    neighbors.append((tunnel_addresses[name, pair_id][1], SITE_AS[right if site == left else left], "TVI-V6-SITES-OUT"))
            # Native IPv6 eBGP peers on the provider handoff. The existing
            # IPv4 BGP peer is already configured in the IPv4 section below;
            # do not add it again here (for ISP-A it would be this router's
            # own WAN-MPLS address on several edges).
            provider6_peer = provider6[provider, site][1]
            # The /48 is installed locally so IOS can originate the deterministic summary.
            lines = ios[name]
            lines.append(f"ipv6 route {prefix} Null0")
            bgp_lines = [f"neighbor {provider6_peer} remote-as {AS_ISP[provider]}"]
            for peer, remote_as, _ in neighbors:
                bgp_lines.append(f"neighbor {peer} remote-as {remote_as}")
            block(ios[name], f"router bgp {SITE_AS[site]}", *bgp_lines,
                  "address-family ipv6", f"network {prefix}",
                  f"neighbor {provider6_peer} activate", f"neighbor {provider6_peer} prefix-list TVI-V6-SITE-OUT out",
                  f"neighbor {provider6_peer} prefix-list TVI-V6-FROM-ISP in",
                  *[line for peer, _, _ in neighbors for line in (f"neighbor {peer} activate", f"neighbor {peer} prefix-list TVI-V6-SITES-OUT out", f"neighbor {peer} prefix-list TVI-V6-SITES-IN in")],
                  "exit-address-family")
            ios[name].append("ipv6 prefix-list TVI-V6-SITE-OUT seq 5 permit " + str(prefix))
            # Inter-site traffic must use the protected GRE peers, rather than
            # bypassing IPsec through native provider IPv6 routing.
            ios[name].extend(["no ipv6 prefix-list TVI-V6-FROM-ISP",
                              "ipv6 prefix-list TVI-V6-FROM-ISP seq 5 permit 2001:db8:ffff:1::/64"])
            # The same local summary is advertised to both remote site peers;
            # it needs one prefix-list entry, not one duplicate per neighbor.
            ios[name].append(f"ipv6 prefix-list TVI-V6-SITES-OUT seq 5 permit {ipv6_site_prefix(site)}")
            for i, other in enumerate((s for s in WAN_SITES if s != site), 1):
                ios[name].append(f"ipv6 prefix-list TVI-V6-SITES-IN seq {i*5} permit {ipv6_site_prefix(other)}")
            remote_prefixes = [*(ipv6_site_prefix(s) for s in WAN_SITES if s != site),
                               ipaddress.ip_network("2001:db8:ffff:1::/64")]
            for i, allowed in enumerate(remote_prefixes, 1):
                lines.append(f"ipv6 prefix-list TVI-V6-TO-IGP seq {i*5} permit {allowed}")
            block(lines, "route-map TVI-V6-BGP-TO-IGP permit 10",
                  "match ipv6 address prefix-list TVI-V6-TO-IGP")
            block(lines, "ipv6 router ospf 10",
                  f"redistribute bgp {SITE_AS[site]} metric {20 if provider == 'ISP-A' else 50} metric-type 1 route-map TVI-V6-BGP-TO-IGP")

    # ISP routers exchange all three site summaries and the simulated external
    # prefix; IPv4 BGP remains exactly as before.
    ext_prefix = ipaddress.ip_network("2001:db8:ffff:1::/64")
    for provider in AS_ISP:
        lines = ios[provider]
        lines.append("ipv6 unicast-routing")
        if provider == "ISP-A":
            block(lines, "interface " + cli_port(nodes, provider, 3), f"ipv6 address {ext_prefix.network_address + 1}/64")
            vpcs[EXT] = vpcs[EXT].rstrip() + f"\nip {ext_prefix.network_address + 10}/64 {ext_prefix.network_address + 1}\nsave\n"
        # The second provider needs a native route to the simulated Internet,
        # including the return path, when the primary provider handoff fails.
        inter_isp = ipaddress.ip_network("2001:db8:fffe:1::/64")
        own_id = 1 if provider == "ISP-A" else 2
        peer_id = 3 - own_id
        peer_provider = "ISP-B" if provider == "ISP-A" else "ISP-A"
        block(lines, "interface " + cli_port(nodes, provider, 4 if provider == "ISP-A" else 3),
              f"ipv6 address {inter_isp.network_address + own_id}/64")
        bgp_af = [f"neighbor {provider6[provider, site][0]} remote-as {SITE_AS[site]}" for site in WAN_SITES]
        bgp_af.append(f"neighbor {inter_isp.network_address + peer_id} remote-as {AS_ISP[peer_provider]}")
        bgp_af.extend(["address-family ipv6", *[f"neighbor {provider6[provider, site][0]} activate" for site in WAN_SITES]])
        bgp_af.append(f"neighbor {inter_isp.network_address + peer_id} activate")
        if provider == "ISP-A":
            bgp_af.append(f"network {ext_prefix}")
        block(lines, f"router bgp {AS_ISP[provider]}", *bgp_af, "exit-address-family")
        # ISP BGP sees each site's summary when advertised by its edge.

    # Preserve required ICMPv6 control traffic while enforcing the same broad
    # Guest/IoT isolation boundary as the IPv4 rubric ACLs.
    if rubric:
        site_prefixes = [str(ipv6_site_prefix(s)) for s in WAN_SITES]
        ext_prefix = ipaddress.ip_network("2001:db8:ffff:1::/64")
        for zone in ZONES:
            target = home(zone)
            src = ipv6_zone_prefix(zone)
            if zone.label in ("GUEST", "IOT"):
                acl = f"TVI-V6-{zone.site}-{zone.label}-IN"
                rules = ["permit icmp any any nd-ns", "permit icmp any any nd-na",
                         "permit icmp any any router-solicitation", "permit icmp any any router-advertisement",
                         "permit icmp any any packet-too-big", "permit udp any eq 546 any eq 547",
                         "permit udp FE80::/10 host FF02::66 eq 2029",
                         f"permit icmp {src} host {src.network_address + 1} echo-request",
                         f"permit icmp {src} host {src.network_address + 1} echo-reply"]
                if zone.label == "IOT":
                    log_zone = next(z for z in ZONES if z.site == zone.site and z.label == "LOG")
                    rules.extend([f"permit ipv6 {src} {ipv6_zone_prefix(log_zone)}",
                                  f"permit ipv6 {src} {ext_prefix}"])
                    rules.extend(f"deny ipv6 {src} {p}" for p in site_prefixes)
                    rules.append(f"deny ipv6 {src} any")
                else:
                    rules.append(f"permit ipv6 {src} {ext_prefix}")
                    rules.extend(f"deny ipv6 {src} {p}" for p in site_prefixes)
                    rules.append(f"deny ipv6 {src} any")
                for gateway in (target, second(target)):
                    ios[gateway].append(f"no ipv6 access-list {acl}")
                    block(ios[gateway], f"ipv6 access-list {acl}", *rules)
                    block(ios[gateway], "interface Vlan" + str(zone.vlan), f"ipv6 traffic-filter {acl} in")
            elif zone.label == "DB":
                acl = "TVI-V6-DB-IN"
                destinations = [ipv6_zone_prefix(z) for z in ZONES if z.site == "HCM" and z.label in ("APP", "INFRA", "MGMT")]
                rules = ["permit icmp any any nd-ns", "permit icmp any any nd-na", "permit icmp any any packet-too-big",
                         "permit udp any eq 546 any eq 547",
                         f"permit icmp {src} host {src.network_address + 1} echo-request",
                         *[f"permit icmp {src} {dst} echo-reply" for dst in destinations],
                         *[f"permit tcp {src} {dst} established" for dst in destinations],
                         "deny ipv6 any any"]
                ios[target].append(f"no ipv6 access-list {acl}")
                block(ios[target], f"ipv6 access-list {acl}", *rules)
                block(ios[target], "interface Vlan62", f"ipv6 traffic-filter {acl} in")
            elif zone.label == "DMZ":
                acl = "TVI-V6-DMZ-IN"
                rules = ["permit icmp any any nd-ns", "permit icmp any any nd-na", "permit icmp any any packet-too-big",
                         "permit udp any eq 546 any eq 547",
                         "permit udp FE80::/10 host FF02::66 eq 2029",
                         f"permit icmp {src} host {src.network_address + 1} echo-request",
                         f"permit ipv6 {src} {ext_prefix}",
                         *[f"permit icmp {src} {ipv6_site_prefix(s)} echo-reply" for s in WAN_SITES],
                         *[f"permit tcp {src} {ipv6_site_prefix(s)} established" for s in WAN_SITES],
                         *[f"deny ipv6 {src} {p}" for p in site_prefixes], "deny ipv6 any any"]
                for gateway in (target, second(target)):
                    ios[gateway].append(f"no ipv6 access-list {acl}")
                    block(ios[gateway], f"ipv6 access-list {acl}", *rules)
                    block(ios[gateway], "interface " + cli_port(nodes, gateway, zone.uplink), f"ipv6 traffic-filter {acl} in")

        # Add explicit IPv6 DSCP recognition alongside the existing IPv4 classes.
        # IOSv supports the address-family-neutral `match dscp` command.
        # `match ipv6 dscp` is rejected by the actual 15.9(3)M8 image.
        voice = next(z for z in ZONES if z.site == "HCM" and z.label == "VOICE")
        voice_prefix = ipv6_zone_prefix(voice)
        # Mark at both WAN routers' routed LAN ingress. The previous Core01
        # Vlan48 policy was outside the voice forwarding path, and IOSvL2 SVI
        # QoS support cannot be assumed. Keep IPv4 and IPv6 in one input policy.
        for edge in (EDGE["HCM"], second(EDGE["HCM"])):
            block(ios[edge], "ipv6 access-list TVI-VOICE6-SRC", f"permit ipv6 {voice_prefix} any")
            block(ios[edge], "class-map match-all TVI-VOICE6-SRC", "match access-group name TVI-VOICE6-SRC")
            ios[edge].extend(["policy-map TVI-LAN-MARK", " class TVI-VOICE6-SRC", "  set dscp ef", " exit", "exit"])

    if rubric:
        for label, zone in (("hq-app", "APP"), ("hq-db", "DB"), ("hq-dmz", "DMZ"),
                            ("hn-rnd", "RND"), ("dn-log", "LOG")):
            match = next(z for z in ZONES if z.label == zone)
            host = next(iter(match.hosts))
            host_offset = next(iter(match.hosts.values()))
            address = ipv6_zone_prefix(match).network_address + host_offset
            ios[EDGE["HCM"]].append(f"ipv6 host {label}.tvi.local {address}")


def ipv6_schema(nodes, wires, loopbacks):
    rows = ["# TVI IPv6 Addressing Plan", "", "All 2001:db8::/32 addresses below are RFC 3849 documentation-only lab prefixes. Obtain an RIR/ISP allocation before production use. IPv6 is dual-stacked on routed site links, provider handoffs and LANs. Provider GRE underlay endpoints stay IPv4; IPv6 site routes use MP-BGP over IPv6 GRE interfaces.",
            "", "## Hierarchy", "", "| Site | IPv6 allocation | Function | Prefix / convention |", "|---|---|---|---|"]
    for site in WAN_SITES:
        rows.append(f"| {site} | {ipv6_site_prefix(site)} | Site summary | LAN /64 ordinal is listed per zone; loopbacks use /128 |")
    rows.extend(["", "## LANs and endpoint addresses", "", "| Site | Zone | VLAN | IPv6 /64 | Gateway device(s) | Physical gateway(s) | Virtual/default router | Endpoint(s) |", "|---|---:|---:|---|---|---|---|---|"])
    for zone in ZONES:
        prefix = ipv6_zone_prefix(zone); active = zone.parent != LEAF
        gws = ipv6_gateway_addresses(zone, active)
        primary = home(zone)
        devices = f"{primary}, {second(primary)}" if active else primary
        gateway = f"{gws[0]}, {gws[1]}" if active else str(gws[0])
        router = str(gws[2] if active else gws[0])
        hosts = ", ".join(f"{h}={prefix.network_address + off}" for h,off in zone.hosts.items())
        rows.append(f"| {zone.site} | {zone.label} | {zone.vlan} | {prefix} | {devices} | {gateway} | {router} | {hosts} |")
    rows.extend(["", "## Routing and design notes", "", "- Site routers use deterministic IPv4-derived OSPF router IDs; OSPFv3 process 10 runs on routed site links, VLAN SVIs and loopbacks. User-facing VLANs are passive.", "- IPv4 HSRP retains each VLAN ID. IPv6 HSRP uses group `1000 + VLAN` because IOSvL2 requires one address family per group; primary/secondary priorities are 110/100 with preemption. Paired interface addresses are `::2` and `::3`, with virtual default router `::1`; single-homed server VLANs use `::1` directly.", "- Routed physical links use unique `2001:db8:ff00:<link-id>::/64` prefixes. Each IPv4 GRE tunnel pair has a separate IPv6 /64; see `ipv6_interfaces.csv` for device-to-prefix mapping.", "- MP-BGP IPv6 exchanges each site /48 over protected GRE peers. Native ISP peers receive local summaries for the external return path, but only the simulated external /64 is accepted from providers. Remote /48s and the external /64 are redistributed into OSPFv3 through an explicit allow-list with primary/secondary metrics 20/50. ISP-A and ISP-B also peer over IPv6. No NAT66 is configured.", "- VPCS endpoints use static IPv6 assignments alongside existing IPv4 addresses; this avoids assuming a DHCPv6 server exists. Routers advertise their LAN prefix and the HSRP virtual address is the configured VPCS default gateway.", "- IPv6 DNS AAAA records are generated on the HQ DNS router. Endpoint verification here uses numeric addresses; VPCS supports ip dns6, but a client resolver is not provisioned by these static host files.", "- WAN policies classify both IPv4 and IPv6 EF/AF31 DSCP. Both HQ WAN routers mark IPv6 voice at routed LAN ingress using TVI-LAN-MARK, alongside IPv4 marking. No marking policy is attached to a non-forwarding Core01 Vlan48. Guest/IoT/DMZ IPv6 filters are installed on both HSRP gateways and permit HSRPv6 link-local control traffic.", "- The existing IOSv/IOSvL2 images and VPCS runtime must be checked at the console before claiming live support for OSPFv3, IPv6 HSRP, filters, QoS, and endpoint commands.", "", "## Loopbacks", "", "| Device | Site | IPv6 /128 |", "|---|---|---|"])
    for name, addr in sorted(loopbacks.items()):
        site = {"HCMC":"HCM", "HANOI":"HN", "DANANG":"DN"}[name.split("-")[0]]
        value = ipv6_loopback(site, int(ipaddress.IPv4Address(addr)) & 0xff)
        rows.append(f"| {name} | {site} | {value} |")
    return "\n".join(rows) + "\n"


def configure_edge(lines, nodes, site, provider, networks, local_nets, all_nets, psk, rubric=False):
    name = wan_edge(site, provider)
    asn = SITE_AS[site]
    subnet = networks[provider, site]
    outside = cli_port(nodes, name, 0 if provider == "ISP-A" else 1)
    if rubric:
        other_summaries = [site_summary(other) for other in WAN_SITES if other != site]
        prefix_list(lines, "TVI-LOCAL", [site_summary(site)])
        prefix_list(lines, "TVI-TO-IGP", [EXT_NET, *other_summaries])
    else:
        prefix_list(lines, "TVI-LOCAL", local_nets)
        prefix_list(lines, "TVI-TO-IGP", [EXT_NET, *(n for n in all_nets if n not in local_nets)])
    lines.append("ip prefix-list TVI-NO-EXPORT seq 5 deny 0.0.0.0/0 le 32")
    block(lines, "route-map TVI-BGP-TO-IGP permit 10", "match ip address prefix-list TVI-TO-IGP",
          f"set metric {20 if provider == 'ISP-A' else 50}")
    block(lines, "router ospf 10", f"redistribute bgp {asn} subnets route-map TVI-BGP-TO-IGP")
    block(lines, "interface " + outside, "ip nat outside")
    block(lines, "ip access-list extended TVI-PAT", *[
        f"permit ip {n.network_address} {n.hostmask} host 203.0.113.10" for n in local_nets
    ])
    block(lines, "route-map TVI-PAT permit 10", "match ip address TVI-PAT")
    lines.append(f"ip nat inside source route-map TVI-PAT interface {outside} overload")

    if rubric:
        block(lines, "class-map match-any TVI-VOICE", "no match ip dscp ef", "match dscp ef")
        block(lines, "class-map match-any TVI-VIDEO", "no match ip dscp af31", "match dscp af31")
        lines.extend([
            "policy-map TVI-WAN-QOS",
            " class TVI-VOICE", "  priority percent 20", " exit",
            " class TVI-VIDEO", "  bandwidth percent 25", " exit",
            " class class-default", "  fair-queue", " exit",
            "exit",
        ])
        if name in (EDGE["HCM"], second(EDGE["HCM"])):
            block(lines, "ip access-list extended TVI-VOICE-ACL", "permit ip 10.10.32.0 0.0.0.255 any")
            block(lines, "class-map match-all TVI-VOICE-SRC", "match access-group name TVI-VOICE-ACL")
            lines.extend(["policy-map TVI-LAN-MARK", " class TVI-VOICE-SRC", "  set ip dscp ef", " exit", "exit"])
            for lan_idx in (2, 5):
                block(lines, "interface " + cli_port(nodes, name, lan_idx), "service-policy input TVI-LAN-MARK")
        block(lines, "interface " + outside, "service-policy output TVI-WAN-QOS")

    # Không quảng bá LAN qua phiên eBGP với ISP. Phát LAN qua GRE giữa các site.
    bgp = ["bgp log-neighbor-changes", f"neighbor {subnet[1]} remote-as {AS_ISP[provider]}",
           f"neighbor {subnet[1]} prefix-list TVI-NO-EXPORT out"]
    bgp.extend(f"network {n.network_address} mask {n.netmask}" for n in local_nets)
    if rubric:
        own_sum = site_summary(site)
        bgp.append(f"aggregate-address {own_sum.network_address} {own_sum.netmask} summary-only")
    if psk:
        block(lines, "crypto ikev2 proposal TVI-BASE", "encryption aes-cbc-256", "integrity sha256", "group 14")
        block(lines, "crypto ikev2 policy TVI-BASE", "proposal TVI-BASE")
        block(lines, "crypto ipsec transform-set TVI-ESP esp-aes 256 esp-sha-hmac", "mode transport")
    for (left,right), index in PAIR_NETS.items():
        if site not in (left,right):
            continue
        peer = right if site == left else left
        tun = ipaddress.ip_network(f"{'172.16' if provider=='ISP-A' else '172.17'}.{index}.0/30")
        own = 1 if site == left else 2
        remote = tun[3-own]
        wan_remote = networks[provider,peer][2]
        protection = [protect_gre(lines, wan_remote, index, psk)] if psk else []
        block(lines, f"interface Tunnel{index}",
              interface_address(tun, own), f"tunnel source {subnet[2]}",
              f"tunnel destination {wan_remote}", *protection, "no shutdown")
        bgp.extend([f"neighbor {remote} remote-as {SITE_AS[peer]}",
                    f"neighbor {remote} prefix-list TVI-LOCAL out"])
    block(lines, f"router bgp {asn}", *bgp)


def configure_rubric_services(ios, nodes, wires, routing):
    """Bổ sung VLAN 999 blackhole, Centralized DHCP/DNS, SNMPv3, NTP và hardening SSH biên VTY."""
    counts = port_counts(nodes, wires)
    used_ports = {n: set() for n in nodes}
    for w in wires:
        used_ports[w.left].add(w.lp)
        used_ports[w.right].add(w.rp)

    for name, spec in nodes.items():
        if name not in ios or name in AS_ISP or name == MPLS:
            continue
        lines = ios[name]
        lines.extend([
            "service password-encryption",
            "ip domain name tvi.local",
            "no ip http server",
            "logging buffered 16384 informational",
            "banner motd $ TVI Enterprise Network - Authorized Access Only $",
            "snmp-server group TVI-RO v3 priv",
        ])
        lines.append("ntp master 5" if name == EDGE["HCM"] else "ntp server 10.10.255.11")
        block(lines, "line vty 0 4", "login local", "transport input ssh")
        if name in (CAMPUS["DN"], second(CAMPUS["DN"])):
            iot_acl = (
                "permit icmp 10.30.64.0 0.0.0.255 host 10.30.64.1 echo",
                "permit udp 10.30.64.0 0.0.0.255 host 224.0.0.102 eq 1985",
                "permit ip 10.30.64.0 0.0.0.255 10.30.30.0 0.0.0.255",
                "permit ip 10.30.64.0 0.0.0.255 host 203.0.113.10",
                "permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps",
                "deny ip 10.30.64.0 0.0.0.255 10.0.0.0 0.255.255.255",
                "deny ip any any",
            )
            lines.append("no ip access-list extended TVI-IOT-IN")
            block(lines, "ip access-list extended TVI-IOT-IN", *iot_acl)
            block(lines, "interface Vlan40", "ip access-group TVI-IOT-IN in")
        if name == LEAF2:
            db_acl = (
                "permit icmp 10.10.72.0 0.0.0.31 host 10.10.72.1 echo",
                "permit icmp 10.10.72.0 0.0.0.31 10.10.68.0 0.0.0.63 echo-reply",
                "permit icmp 10.10.72.0 0.0.0.31 10.10.64.0 0.0.0.63 echo-reply",
                "permit icmp 10.10.72.0 0.0.0.31 10.10.99.0 0.0.0.63 echo-reply",
                "permit tcp 10.10.72.0 0.0.0.31 10.10.68.0 0.0.0.63 established",
                "permit tcp 10.10.72.0 0.0.0.31 10.10.64.0 0.0.0.63 established",
                "permit tcp 10.10.72.0 0.0.0.31 10.10.99.0 0.0.0.63 established",
                "permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps",
                "deny ip any any",
            )
            lines.append("no ip access-list extended TVI-DB-IN")
            block(lines, "ip access-list extended TVI-DB-IN", *db_acl)
            block(lines, "interface Vlan62", "ip access-group TVI-DB-IN in")
        if name in (EDGE["HCM"], second(EDGE["HCM"])):
            dmz_acl = (
                "permit icmp 10.10.80.0 0.0.0.255 host 10.10.80.1 echo",
                "permit udp 10.10.80.0 0.0.0.255 host 224.0.0.102 eq 1985",
                "permit ip 10.10.80.0 0.0.0.255 host 203.0.113.10",
                "permit icmp 10.10.80.0 0.0.0.255 10.0.0.0 0.255.255.255 echo-reply",
                "permit tcp 10.10.80.0 0.0.0.255 10.0.0.0 0.255.255.255 established",
                "permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps",
                "deny ip 10.10.80.0 0.0.0.255 10.0.0.0 0.255.255.255",
                "deny ip any any",
            )
            lines.append("no ip access-list extended TVI-DMZ-IN")
            block(lines, "ip access-list extended TVI-DMZ-IN", *dmz_acl)
            block(lines, "interface " + cli_port(nodes, name, 3), "ip access-group TVI-DMZ-IN in")
        if spec.kind in ("switch", "ios"):
            block(lines, "vlan 999", "name BLACKHOLE")
            for idx in sorted(set(range(counts[name])) - used_ports[name]):
                block(lines, "interface " + cli_port(nodes, name, idx),
                      "switchport mode access", "switchport access vlan 999", "shutdown")

    ios[EDGE["HCM"]].extend([
        "ip dns server",
        "ip host hq-app.tvi.local 10.10.68.10",
        "ip host hq-db.tvi.local 10.10.72.10",
        "ip host hq-dmz.tvi.local 10.10.80.10",
        "ip host hn-rnd.tvi.local 10.20.20.10",
        "ip host dn-log.tvi.local 10.30.30.10",
    ])
    dhcp_ios = ios[CORE]
    dhcp_ios.append("service dhcp")
    for z in ZONES:
        if z.parent == LEAF or z.label == "DMZ":
            continue
        net = ipaddress.ip_network(z.subnet)
        end_excl = net[min(20, net.num_addresses - 2)]
        dhcp_ios.append(f"ip dhcp excluded-address {net[1]} {end_excl}")
        block(dhcp_ios, f"ip dhcp pool TVI_{z.site}_{z.label}",
              f"network {net.network_address} {net.netmask}",
              f"default-router {net[1]}",
              "dns-server 10.10.255.11")


def configurations(nat=False, psk=None, rubric=False, ipv6=False):
    nodes, wires = topology("ios", nat)
    ios = {n: [f"hostname {n}", "no ip domain lookup"] for n,s in nodes.items() if s.kind in ("router","switch","ios")}
    vpcs = {EXT: f"ip 203.0.113.10/27 203.0.113.1\nsave\n"}
    endpoints = {name:site for site,primary in EDGE.items() for name in (primary, second(primary))}
    dist_site = {DIST:"HCM", CORE:"HCM", LEAF:"HCM", SPINE:"HCM", **{n:s for s,n in CAMPUS.items()}}
    routing = {**endpoints, **dist_site, **{second(n):s for n,s in dist_site.items()}}
    loopbacks = {}
    for index,(name,site) in enumerate(routing.items(), 11):
        addr = f"10.{SITE_NUMBER[site]}.255.{index}"
        loopbacks[name] = addr
        block(ios[name], "router ospf 10", f"router-id {addr}", "passive-interface default")
        block(ios[name], "interface Loopback0", f"ip address {addr} 255.255.255.255", "ip ospf 10 area 0")
    for name, spec in nodes.items():
        if spec.kind in ("switch","ios"):
            ios[name].append("spanning-tree mode rapid-pvst")
        if spec.kind == "switch" and name in routing:
            ios[name].append("ip routing")

    for link in wires:
        if link.bundle:
            if link.subnet:
                net = ipaddress.ip_network(link.subnet)
                for idx, name in enumerate((link.left,link.right),1):
                    block(ios[name], "vlan 252", "name CORE_TRANSIT")
                    block(ios[name], "interface Port-channel1", "switchport", "switchport mode access",
                          "switchport access vlan 252", "no shutdown")
                    block(ios[name], "interface Vlan252", interface_address(net,idx), *ospf_port(link.cost), "no shutdown")
                    block(ios[name], "router ospf 10", "no passive-interface Vlan252")
            for name, port in ((link.left, link.lp),(link.right,link.rp)):
                block(ios[name], "interface " + cli_port(nodes,name,port),
                      "switchport", "switchport mode access", "switchport access vlan 252",
                      "channel-group 1 mode active", "no shutdown")
            continue
        if not link.subnet:
            continue
        net = ipaddress.ip_network(link.subnet)
        for idx,(name,port) in enumerate(((link.left,link.lp),(link.right,link.rp)),1):
            iface = cli_port(nodes,name,port)
            commands = ["no switchport"] if nodes[name].kind == "switch" else []
            commands.extend([interface_address(net,idx),"no shutdown"])
            if link.left in routing and link.right in routing:
                commands.extend(ospf_port(link.cost))
                if name in endpoints:
                    commands.append("ip nat inside")
            block(ios[name], "interface " + iface, *commands)
            if link.left in routing and link.right in routing:
                block(ios[name], "router ospf 10", "no passive-interface " + iface)

    for port,site in enumerate(WAN_SITES):
        for idx,provider in enumerate(AS_ISP):
            edge = wan_edge(site,provider)
            network = ipaddress.ip_network(HANDOFF_NET)
            block(ios[edge], "interface " + cli_port(nodes,edge,4),
                  interface_address(network, port+1+3*idx), "no shutdown")
            block(ios[MPLS], "interface " + cli_port(nodes,MPLS,port+3*idx),
                  "switchport mode access", "switchport access vlan 1", "no shutdown")
    for zone in ZONES:
        primary = home(zone)
        net = ipaddress.ip_network(zone.subnet)
        vlan = zone.vlan
        access = ios[zone.switch]
        block(access, f"vlan {vlan}", "name " + zone.label)
        active_pair = zone.parent != LEAF
        gateway_nodes = (primary,second(primary)) if active_pair else (primary,)
        trunk = ("switchport trunk encapsulation dot1q", "switchport mode trunk",
                 f"switchport trunk allowed vlan {vlan}", "no shutdown")
        untagged = ("switchport mode access",f"switchport access vlan {vlan}","no shutdown")
        if rubric and active_pair and zone.label != "DMZ":
            access.extend(["ip dhcp snooping", f"ip dhcp snooping vlan {vlan}", "no ip dhcp snooping information option"])
        if rubric:
            # VPCS endpoints use static IPv4 addresses, so DHCP snooping has no
            # bindings for them. Permit only the planned sender IPs in DAI;
            # their runtime MAC addresses are not available at export time.
            arp_acl = f"TVI-ARP-{zone.site}-{vlan}"
            block(access, f"arp access-list {arp_acl}",
                  *(f"permit ip host {net[offset]} mac any" for offset in zone.hosts.values()))
            access.extend([f"ip arp inspection filter {arp_acl} vlan {vlan}",
                           f"ip arp inspection vlan {vlan}"])
        for idx,name in enumerate(gateway_nodes, 1):
            uplink_cmds = list(untagged if zone.label=="DMZ" else trunk)
            if rubric and active_pair and zone.label != "DMZ":
                uplink_cmds.append("ip dhcp snooping trust")
            if rubric:
                uplink_cmds.append("ip arp inspection trust")
            block(access, "interface " + cli_port(nodes,zone.switch,0 if idx==1 else 3), *uplink_cmds)
            target = ios[name]
            if zone.label=="DMZ":
                gateway_if = cli_port(nodes,name,zone.uplink)
            else:
                block(target, f"vlan {vlan}", "name " + zone.label)
                block(target, "interface " + cli_port(nodes,name,zone.uplink), *trunk)
                gateway_if = f"Vlan{vlan}"
                if active_pair:
                    target.append(f"spanning-tree vlan {vlan} root {'primary' if idx == 1 else 'secondary'}")
            commands = [interface_address(net, idx+1 if active_pair else 1), "ip ospf 10 area 0", "no shutdown"]
            if active_pair:
                commands.extend(["standby version 2", f"standby {vlan} ip {net[1]}",
                                 f"standby {vlan} priority {110 if idx==1 else 100}", f"standby {vlan} preempt"])
            if rubric and active_pair and zone.label != "DMZ":
                commands.append("ip helper-address 10.10.255.18")
            if zone.label == "DMZ":
                commands.append("ip nat inside")
            if zone.label == "GUEST":
                guest_acl = [
                    f"permit icmp {net.network_address} {net.hostmask} host {net[1]} echo",
                    f"deny ip {net.network_address} {net.hostmask} 10.0.0.0 0.255.255.255",
                    f"permit ip {net.network_address} {net.hostmask} host 203.0.113.10",
                ]
                if rubric:
                    guest_acl.append("permit udp host 0.0.0.0 eq bootpc host 255.255.255.255 eq bootps")
                    target.append("no ip access-list extended TVI-GUEST-IN")
                guest_acl.append("deny ip any any")
                block(target, "ip access-list extended TVI-GUEST-IN", *guest_acl)
                commands.append("ip access-group TVI-GUEST-IN in")
            block(target, "interface " + gateway_if, *commands)
        for idx,(host,offset) in enumerate(zone.hosts.items(),1):
            host_cmds = [*untagged, "spanning-tree portfast", "spanning-tree bpduguard enable"]
            if rubric:
                host_cmds.extend(["switchport port-security", "switchport port-security maximum 2",
                                  "switchport port-security mac-address sticky", "switchport port-security violation restrict"])
            block(access, "interface " + cli_port(nodes,zone.switch,idx), *host_cmds)
            vpcs[host] = f"ip {net[offset]}/{net.prefixlen} {net[1]}\nsave\n"

    wan_networks = {(provider,site):ipaddress.ip_network(f"{prefix}.{4*idx}/30")
                    for provider,prefix in (("ISP-A","192.0.2"),("ISP-B","198.51.100"))
                    for idx,site in enumerate(WAN_SITES)}
    all_nets = [ipaddress.ip_network(z.subnet) for z in ZONES]
    for provider in AS_ISP:
        configure_isp(ios[provider], provider, wan_networks, nodes)
        for site in WAN_SITES:
            local_nets = [ipaddress.ip_network(z.subnet) for z in ZONES if z.site == site]
            configure_edge(ios[wan_edge(site,provider)], nodes, site, provider, wan_networks, local_nets, all_nets, psk, rubric=rubric)
    if rubric:
        configure_rubric_services(ios, nodes, wires, routing)
    if ipv6:
        add_ipv6_config(ios, vpcs, loopbacks, nodes, wires, rubric=rubric)
    return ios, vpcs, loopbacks


def export_configs(folder, nat, psk=None, rubric=False, ipv6=False):
    ios, vpcs, loopbacks = configurations(nat, psk, rubric=rubric, ipv6=ipv6)
    nodes, wires = topology("ios",nat)
    files = {folder/(name+".cfg"):"\n".join(lines)+"\n" for name,lines in ios.items()}
    files.update({folder/"vpcs"/(name+".txt"):data for name,data in vpcs.items()})
    files[folder/"interfaces.csv"] = (
        "node_a;interface_a;node_b;interface_b;use;subnet\n" +
        "\n".join(";".join([w.left,cli_port(nodes,w.left,w.lp) if w.left in ios else port_label(nodes[w.left],w.lp),
                             w.right,cli_port(nodes,w.right,w.rp) if w.right in ios else port_label(nodes[w.right],w.rp),
                             w.purpose,w.subnet]) for w in wires) + "\n"
    )
    files[folder/"loopbacks.csv"] = "node;IPv4\n" + "".join(f"{n};{a}\n" for n,a in loopbacks.items())
    if ipv6:
        files[folder/"ipv6-addressing.md"] = ipv6_schema(nodes, wires, loopbacks)
        files[folder/"ipv6_loopbacks.csv"] = "node;site;IPv6\n" + "".join(
            f"{name};{next(s for s in WAN_SITES if name.startswith({'HCM':'HCMC-', 'HN':'HANOI-', 'DN':'DANANG-'}[s]))};{ipv6_loopback(next(s for s in WAN_SITES if name.startswith({'HCM':'HCMC-', 'HN':'HANOI-', 'DN':'DANANG-'}[s])), int(ipaddress.IPv4Address(addr)) & 0xff)}\n"
            for name,addr in loopbacks.items())
        ipv6_rows = ["device;interface;IPv6 address;prefix;peer;use"]
        for zone in ZONES:
            prefix = ipv6_zone_prefix(zone); active = zone.parent != LEAF
            primary = home(zone); gateways = (primary, second(primary)) if active else (primary,)
            addresses = ipv6_gateway_addresses(zone, active)
            for idx, name in enumerate(gateways):
                iface = cli_port(nodes, name, zone.uplink) if zone.label == "DMZ" else f"Vlan{zone.vlan}"
                ipv6_rows.append(f"{name};{iface};{addresses[idx]};{prefix};{addresses[2] if active else addresses[0]};{zone.site} {zone.label} gateway")
        link_index = 0
        for w in wires:
            if w.subnet and w.left in loopbacks and w.right in loopbacks:
                link_index += 1
                prefix = ipaddress.ip_network(f"2001:db8:ff00:{link_index:x}::/64")
                for idx, (name, port, peer) in enumerate(((w.left,w.lp,w.right),(w.right,w.rp,w.left)), 1):
                    iface = "Vlan252" if w.bundle else cli_port(nodes,name,port)
                    ipv6_rows.append(f"{name};{iface};{prefix.network_address+idx}/64;{prefix};{peer};{w.purpose}")
        for provider_id, provider in enumerate(("ISP-A", "ISP-B"), 1):
            for (left, right), pair_id in PAIR_NETS.items():
                prefix = ipaddress.ip_network(f"2001:db8:100:{provider_id*0x100+pair_id:x}::/64")
                for site in (left,right):
                    name = wan_edge(site, provider); own = 1 if site == left else 2
                    peer = right if site == left else left
                    ipv6_rows.append(f"{name};Tunnel{pair_id};{prefix.network_address+own}/64;{prefix};{wan_edge(peer,provider)};IPv6 over IPv4 GRE underlay")
        for provider in AS_ISP:
            segment = 0x101 if provider == "ISP-A" else 0x102
            for site in WAN_SITES:
                prefix = ipaddress.ip_network(f"2001:db8:{segment:x}:{IPV6_SITE_ID[site]:x}::/64")
                edge = wan_edge(site, provider); edge_port = 0 if provider == "ISP-A" else 1
                isp_port = {"HCM":0,"HN":1,"DN":2}[site]
                ipv6_rows.extend([f"{edge};{cli_port(nodes,edge,edge_port)};{prefix.network_address+1}/64;{prefix};{provider};IPv6 eBGP handoff",
                                  f"{provider};{cli_port(nodes,provider,isp_port)};{prefix.network_address+2}/64;{prefix};{edge};IPv6 eBGP handoff"])
        inter_isp = ipaddress.ip_network("2001:db8:fffe:1::/64")
        for name, port, own, peer in (("ISP-A", 4, 1, "ISP-B"), ("ISP-B", 3, 2, "ISP-A")):
            ipv6_rows.append(f"{name};{cli_port(nodes,name,port)};{inter_isp.network_address+own}/64;{inter_isp};{peer};IPv6 inter-ISP peering")
        files[folder/"ipv6_interfaces.csv"] = "\n".join(ipv6_rows) + "\n"
    for path, content in files.items():
        if path.exists() and path.read_text(encoding="utf-8") != content:
            raise ValueError(f"Đã có file {path} với nội dung khác. Chọn thư mục export khác để giữ cấu hình bạn đã chỉnh.")
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            if psk and "pre-shared-key" in content:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as out:
                    out.write(content)
            else:
                path.write_text(content, encoding="utf-8")
    print(f"{len(ios)} file IOS, {len(vpcs)} file VPCS và bảng cổng ở {folder.resolve()}")
    print("File IOS là phần nằm trong configure terminal. Đối chiếu interface thật trước khi nạp.")


def main():
    p = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--export-config", type=Path, metavar="DIR", help="Xuất baseline HA IPv4, IOS CLI và IP VPCS")
    mode.add_argument("--export-ipv6-config", type=Path, metavar="DIR", help="Xuất dual-stack IPv4/IPv6 configs plus IPv6 address schema")
    mode.add_argument("--plan",action="store_true",help="Xem toàn bộ dây, subnet và IP VPCS, dùng offline")
    mode.add_argument("--stages",action="store_true",help="Danh sách bài ping, các node và số máy Cisco cần bật")
    mode.add_argument("--inventory",action="store_true",help="Đọc danh sách template và compute")
    mode.add_argument("--start",metavar="LUOT",help="Chỉ bật node trong lượt. Xem --stages")
    mode.add_argument("--stop",metavar="LUOT",help="Dừng các node của lượt kể cả node dùng chung. Lưu cấu hình trước")
    mode.add_argument("--configure", nargs="*", metavar="NODE", help="Mở từng node để cấu hình và lưu trong UI")
    mode.add_argument("--backup", metavar="NODE", help="Thu running-config và IP interfaces từ IOS đang chạy")
    p.set_defaults(access="ios")
    p.add_argument("--nat",action="store_true",help="Nối thêm NAT GNS3 sau ISP-A khi build")
    p.add_argument("--ipsec", action="store_true", help="Khi export, bảo vệ GRE qua IKEv2. Đọc TVI_IPSEC_PSK hoặc hỏi lúc chạy")
    p.add_argument("--rubric", action="store_true",
                   help="Khi export, bổ sung cấu hình bù Rubric (VLAN 999, Port Security, DHCP/DNS Relay, Route Summary /16, QoS, Hardening SSH)")
    p.add_argument("--budget-mib",type=int,default=4096,help="Trần RAM QEMU của project khi --start (mặc định 4096 MiB; 0 bỏ trần)")
    p.add_argument("--host",help="IP/hostname controller GNS3, ví dụ 127.0.0.1 hoặc 10.8.0.1")
    p.add_argument("--port",type=int,default=3080)
    p.add_argument("--scheme",choices=["http","https"],default="http")
    p.add_argument("--api-version",choices=["auto","2","3"],default="auto")
    p.add_argument("--user",default="admin")
    p.add_argument("--password", default=os.getenv("GNS3_PASSWORD", "admin"),
                   help="Mật khẩu GNS3 (mặc định admin, hoặc đặt GNS3_PASSWORD; truyền - để nhập tay)")
    auth = p.add_mutually_exclusive_group()
    auth.add_argument("--token",help="Bearer v3, cũng có thể đặt GNS3_TOKEN trong môi trường")
    auth.add_argument("--no-auth",action="store_true",help="GNS3 v2 tắt xác thực")
    project = p.add_mutually_exclusive_group()
    project.add_argument("--project",help="Tên project, mặc định TVI_3Sites_HA")
    project.add_argument("--project-id",help="UUID project bạn đã dành cho bản vẽ này")
    p.add_argument("--clean", action="store_true", help="Xóa toàn bộ node, dây và cấu hình node rồi dựng lại; cần --project-id")
    p.add_argument("--compute",help="Tên hoặc ID nơi đã cài images")
    p.add_argument("--config-dir", type=Path, help="Nạp file IOS (.cfg) và VPCS (vpcs/*.txt) nếu có, cùng chế độ --configure")
    p.add_argument("--auto", action="store_true", help="Tự động boot, nạp config, lưu và kiểm chứng từng node không cần bấm phím")
    p.add_argument("--skip", action="append", default=[], metavar="NODE",
                   help="Bỏ qua node khi chạy --configure (lặp lại hoặc ngăn cách bằng dấu phẩy)")
    p.add_argument("--skip-suspended", action="store_true",
                   help="Tự bỏ qua các node đang ở trạng thái suspend khi chạy --configure")
    p.add_argument("--boot-wait", type=float, default=300,
                   help="Thời gian tối đa chờ IOS boot qua console (giây, mặc định 300)")
    p.add_argument("--retries", type=int, default=2,
                   help="Số lần thử lại tự động cho mỗi node khi chạy --auto (mặc định 2, tức tối đa 3 lượt)")
    p.add_argument("--console-host", help="Địa chỉ truy cập console, mặc định --host")
    p.add_argument("--backup-dir", type=Path, default=Path("backups"), help="Thư mục backup và log")
    for kind in ("router","switch","vpcs"):
        p.add_argument("--"+kind+"-template",help="Tên template chính xác hoặc UUID")
    args = p.parse_args()
    if args.clean and (not args.project_id or args.start or args.stop or args.plan or args.stages or args.inventory
                       or args.configure is not None or args.export_config or args.backup):
        p.error("--clean chỉ dùng khi dựng lại một --project-id cụ thể.")
    if args.config_dir and args.configure is None:
        p.error("--config-dir dùng cùng --configure")
    if args.auto and (args.configure is None or not args.config_dir):
        p.error("--auto dùng cùng --configure và --config-dir")
    if args.skip and args.configure is None:
        p.error("--skip dùng cùng --configure")
    if args.skip_suspended and args.configure is None:
        p.error("--skip-suspended dùng cùng --configure")
    if not math.isfinite(args.boot_wait) or args.boot_wait <= 0:
        p.error("--boot-wait phải > 0")
    if args.ipsec and not (args.export_config or args.export_ipv6_config):
        p.error("--ipsec dùng cùng --export-config hoặc --export-ipv6-config")
    if args.rubric and not (args.export_config or args.export_ipv6_config):
        p.error("--rubric dùng cùng --export-config hoặc --export-ipv6-config")
    nodes,wires = topology(args.access,args.nat)
    groups = stages()
    validate(nodes,wires,groups)
    if args.export_config or args.export_ipv6_config:
        psk = None
        if args.ipsec:
            psk = os.getenv("TVI_IPSEC_PSK") or getpass("Nhập PSK cho IPsec trong lab: ")
            if not re.fullmatch(r"[!-~]{12,64}", psk):
                raise ValueError("PSK của lab cần 12–64 ký tự ASCII in được, không có khoảng trắng.")
        export_configs(args.export_ipv6_config or args.export_config, args.nat, psk,
                       rubric=args.rubric, ipv6=bool(args.export_ipv6_config))
        return
    if args.plan:
        print_plan(nodes,wires)
        return
    if args.stages:
        print_stages(nodes,groups)
        return
    if not args.host:
        p.error("Chọn --host để dùng GNS3, hoặc chạy --plan / --stages offline.")
    if args.budget_mib<0:
        p.error("--budget-mib phải >= 0")
    if args.no_auth and args.api_version=="3":
        p.error("--no-auth dùng cho v2")
    key = args.start or args.stop
    if key and key not in groups:
        p.error("Tên lượt không hợp lệ. Chạy --stages để xem các tên.")
    if not args.no_auth and not args.token and args.api_version!="2":
        args.token = os.getenv("GNS3_TOKEN")
    if args.token or args.no_auth:
        password = None
    elif args.password == "-":
        password = getpass(f"GNS3 Password for {args.user}@{args.host}: ")
    else:
        password = args.password
    api = GNS3Client(args.host, args.port, args.user, password, args.token, scheme=args.scheme,
                     api_version=args.api_version, no_auth=args.no_auth)
    if args.configure is not None:
        configure_queue(api, args)
        return
    if args.backup:
        backup_live(api, args)
        return
    if key:
        run_stage(api,args,key,groups)
        return
    templates = api.req("GET","/templates")
    if args.inventory:
        for c in api.req("GET", "/computes"):
            print("COMPUTE",c["compute_id"],c.get("name",""))
        for t in templates:
            print("TEMPLATE",t["template_id"],t["template_type"],t["name"])
        return
    selected = {k:pick_template(templates,k,getattr(args,k+"_template")) for k in ("router","switch","vpcs")}
    if selected["router"]["template_id"]==selected["switch"]["template_id"]:
        raise ValueError("Cần hai template khác nhau cho IOSv và IOSvL2.")
    compute = select_compute(api, args.compute)
    print(f"API {api.api_prefix}, compute {compute or 'theo template'}, IOSv {selected['router']['name']}, IOSvL2 {selected['switch']['name']}.")
    build(api,args,selected,compute)


if __name__=="__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8" if not stream.isatty() else stream.encoding, errors="backslashreplace")
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nKết thúc phiên. Kiểm tra node đang mở trong GNS3 và lưu trước khi dừng.")
    except (ValueError,RuntimeError,OSError) as exc:
        sys.exit(f"[Lỗi] {exc}")
