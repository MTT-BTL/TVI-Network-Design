#!/usr/bin/env python3
"""Prepare one GNS3 demo at a time. The presenter owns all ping/config commands.

python demo_tvi_manual.py
python demo_tvi_manual.py --profile all
python demo_tvi_manual.py --preview guest-failover
"""
import argparse
from dataclasses import dataclass
import ipaddress
from pathlib import Path
import sys
import time
from uuid import UUID

sys.dont_write_bytecode = True
import build_tvi_ha as b
from tvi_live_session import LiveSession

PROJECT = "29e8ca61-13ca-4f96-80c2-d24665aadadb"


@dataclass(frozen=True)
class Probe:
    source: str
    source_ip: str
    target: str
    expected: str = "REPLY"
    count: int = 3

    @property
    def command(self):
        return f"ping {self.target} -c {self.count} -w 3000"


@dataclass(frozen=True)
class Demo:
    key: str
    title: str
    why: str
    nodes: tuple
    probes: tuple
    checks: tuple = ()  # (node, command, explanation), printed only
    action: tuple = ()  # (node, tuple of manual CLI lines)
    undo: tuple = ()
    say: str = ""


def unique(items):
    return tuple(dict.fromkeys(items))


def zone(site, label):
    return next(z for z in b.ZONES if z.site == site and z.label == label)


def address(z, host=None, v6=False):
    host = host or next(iter(z.hosts))
    net = b.ipv6_zone_prefix(z) if v6 else ipaddress.ip_network(z.subnet)
    return str(net.network_address + z.hosts[host])


def gateway(z, v6=False):
    net = b.ipv6_zone_prefix(z) if v6 else ipaddress.ip_network(z.subnet)
    return str(net.network_address + 1)


def between(src, dst, expected="REPLY", count=3):
    host = next(iter(src.hosts))
    return tuple(Probe(host, address(src, host, v6), address(dst, v6=v6), expected, count)
                 for v6 in (False, True))


def controls(z):
    host = next(iter(z.hosts))
    return tuple(Probe(host, address(z, host, v6), gateway(z, v6)) for v6 in (False, True))


def catalog():
    fin, guest = zone("HCM", "FIN"), zone("HCM", "GUEST")
    f1, f2 = tuple(fin.hosts)
    pool = (b.DIST, b.second(b.DIST), fin.switch, guest.switch, f1, f2, *guest.hosts)
    state = tuple((n, "show standby", "Dist01 Active, Dist02 Standby trước lỗi; đổi vai khi shutdown")
                  for n in (b.DIST, b.second(b.DIST)))
    peer = tuple(Probe(f1, address(fin, f1, v6), address(fin, f2, v6)) for v6 in (False, True))
    gp = (*controls(guest), *controls(fin), *between(guest, fin, "BLOCK"))
    action = ((b.DIST, ("configure terminal", f"interface Vlan{guest.vlan}", "shutdown", "end")),)
    undo = ((b.DIST, ("configure terminal", f"interface Vlan{guest.vlan}", "no shutdown", "end")),)
    result = [
        Demo("finance-l2", "Hai máy Finance cùng VLAN", "Cụm chung 4 QEMU cho 6 bài nhanh; boot một lần, giữ nóng khi đổi bài.", pool, peer,
             say="Hai host cùng subnet trao đổi qua access switch. Gateway phục vụ lưu lượng ra ngoài subnet."),
        Demo("finance-gateway", "Gateway Finance IPv4/IPv6", "Đối chiếu host Finance với gateway ảo.", pool, controls(fin), state),
        Demo("guest-gateway", "Gateway Guest IPv4/IPv6", "Xác nhận Guest vẫn có mạng trước khi thử đường bị chặn.", pool, controls(guest)),
        Demo("guest-policy", "Guest bị chặn tới Finance", "Hai ping gateway là đối chứng; Guest tới Finance phải bị chặn.", pool, gp, state,
             say="Gateway trả lời nhưng đích nội bộ bị chặn. Điều này phù hợp với rule phân vùng Guest."),
        Demo("guest-failover", "Tắt SVI Guest, chuyển gateway", "So sánh cùng bộ ping trước và sau lỗi.", pool, gp, state, action, undo,
             "Dist02 Active. Guest vẫn tới gateway và vẫn bị chặn tới Finance. Khôi phục SVI trước bài 6."),
        Demo("restore-check", "Kiểm tra sau khôi phục", "Tự no shutdown theo hướng dẫn bài 5, rồi xem lại Active/Standby và ping.",
             pool, (*controls(fin), *controls(guest)), state, undo=undo),
    ]
    app, db = zone("HCM", "APP"), zone("HCM", "DB")
    result.append(Demo("dc-spine", "DC và đường spine dự phòng (tùy chọn)",
        "Cần boot cụm DC riêng. Không cần chạy trong bài chính nếu thiếu thời gian.",
        (b.LEAF, b.LEAF2, b.SPINE, b.second(b.SPINE), app.switch, db.switch, *app.hosts, *db.hosts),
        (*controls(app), *controls(db), *between(app, db), *between(db, app, "BLOCK")),
        ((b.LEAF, "show ipv6 route " + address(db, v6=True), "Xem next hop trước/sau lỗi"),),
        ((b.LEAF, ("configure terminal", "interface GigabitEthernet0/1", "shutdown", "end")),),
        ((b.LEAF, ("configure terminal", "interface GigabitEthernet0/1", "no shutdown", "end")),),
        "Chứng minh dự phòng uplink qua Spine02. Server hiện vẫn gắn một leaf."))
    hn = zone("HN", "RND")
    result.append(Demo("wan-hcm-hn-a", "TP.HCM tới Hà Nội qua ISP-A (tùy chọn)",
        "Cần boot cụm WAN và chờ route hội tụ; dùng kết quả đã lưu nếu thời gian ngắn.",
        unique(("ISP-A", b.EDGE["HCM"], b.CORE, b.DIST, fin.switch, f1,
                b.EDGE["HN"], b.CAMPUS["HN"], hn.switch, *hn.hosts)),
        (*between(fin, hn), *between(hn, fin)),
        ((b.DIST, "show ipv6 route " + address(hn, v6=True), "Chờ summary HN qua OSPF trước khi ping"),
         (b.EDGE["HCM"], "show bgp ipv6 unicast summary", "Peer cần dùng đã Established"),
         (b.EDGE["HCM"], "show crypto ipsec sa", "encaps/decaps tăng sau ping"))))
    voice = zone("HCM", "VOICE")
    result.append(Demo("qos-a", "Voice marking EF qua ISP-A (tùy chọn)",
        "Lấy counter trước/sau khi tự ping. Không dùng ping để kết luận độ trễ VoIP khi nghẽn.",
        (b.EDGE["HCM"], b.CORE, b.DIST, voice.switch, *voice.hosts, "ISP-A", b.EXT),
        tuple(Probe(next(iter(voice.hosts)), address(voice, v6=v6), target, count=8)
              for v6,target in ((False,"203.0.113.10"),(True,"2001:db8:ffff:1::a"))),
        ((b.EDGE["HCM"], "show policy-map interface GigabitEthernet0/2", "IPv4/IPv6 source class tăng ít nhất 8 mỗi class"),
         (b.EDGE["HCM"], "show policy-map interface GigabitEthernet0/0", "EF tăng ít nhất 16; Priority 20%; chờ 10–20 giây nếu cần"))))
    return result


def choose(command, current, cases):
    command = command.strip().lower()
    if not command:
        return current + 1 if current + 1 < len(cases) else "end"
    if command in ("q", "m", "r", "u"):
        return command
    if command.isdigit() and 1 <= int(command) <= len(cases):
        return int(command) - 1
    return next((i for i, case in enumerate(cases) if case.key == command), "invalid")


def menu(cases):
    print("\nCHỌN BÀI DEMO")
    for i, case in enumerate(cases, 1):
        print(f" {i:2}. {case.key:24} {case.title}")
    print("Enter: bài kế | số hoặc key: chọn bài | r: in lại | u: lệnh khôi phục | m: menu | q: dừng và thoát")


def recovery(case):
    if case.undo:
        print("\nKHÔI PHỤC THỦ CÔNG TRƯỚC KHI ĐỔI BÀI (nếu bạn đã shutdown):")
        for node, lines in case.undo:
            print(node + ":\n  " + "\n  ".join(lines))
        print("Không write memory/copy run start trong lúc đang giả lập lỗi.")


def card(case, nodes=None, host="10.8.0.1"):
    print("\n" + "=" * 80 + f"\n{case.key}: {case.title}\n" + "=" * 80)
    print("MỤC TIÊU: " + case.why)
    print("NODE CẦN BẬT (bao gồm cả node cho ping đối chứng/kiểm tra dự phòng):")
    for name in case.nodes:
        node = (nodes or {}).get(name)
        print("  " + name + (f"  -> telnet {host} {node['console']}" if node and node.get('console') else ""))
    print("\nBẠN TỰ MỞ TELNET VÀ GÕ:")
    for i, p in enumerate(case.probes, 1):
        print(f" {i}. {p.source} [{p.source_ip}] -> {p.target}\n    {p.command}\n    Mong đợi: {p.expected}")
    for node, command, explanation in case.checks:
        print(f" IOS {node}: {command}\n    {explanation}")
    if case.action:
        print("\nTRƯỚC TIÊN chạy ping/đọc trạng thái baseline. Sau đó TỰ GÕ giả lập lỗi:")
        for node, lines in case.action:
            print(node + ":\n  " + "\n  ".join(lines))
        print("Lặp lại cùng bộ ping sau khi gateway/route hội tụ. Đối chiếu kết quả mong đợi như trước.")
        recovery(case)
    if case.say:
        print("\nLỜI DẪN: " + case.say)
    print("\nREPLY = đủ gói trả lời sau hội tụ. BLOCK = timeout/admin prohibited, trong khi ping đối chứng vẫn REPLY.")
    print("Nếu mới boot: kiểm tra show ip/show ipv6, route/BGP, thử tối đa 3 lượt. Console sẵn sàng chưa chứng minh route đã hội tụ.")
    print("Script chỉ chuẩn bị node, KHÔNG tự ping, KHÔNG tự config và KHÔNG tự kết luận PASS.", flush=True)


def prepare(session, case):
    before = session.power.snapshot()
    foreign = [n for n, v in before.items() if v.get("status") != "stopped" and n not in session.power.owned]
    if foreign:
        raise RuntimeError("Có node đang chạy ngoài phiên demo; dừng chúng để cô lập testcase: " + ", ".join(foreign))
    print("\nĐang chuẩn bị " + case.key + ": " + case.title, flush=True)
    print("Giữ nóng: " + (", ".join(n for n in case.nodes if before[n].get("status") == "started") or "không có"))
    print("Sẽ bật: " + (", ".join(n for n in case.nodes if before[n].get("status") != "started") or "không có"))
    print("Sẽ dừng: " + (", ".join(n for n in session.power.owned if n not in case.nodes) or "không có"), flush=True)
    session.select(case.nodes, wait=False)
    # Do not reconnect to a hot node's console: the presenter may be using it.
    for name in case.nodes:
        if session.nodes[name]["node_type"] != "qemu" or before[name].get("status") == "started":
            continue
        for attempt in range(1, 4):
            print(f"BOOT {name}: chờ prompt, lượt {attempt}/3", flush=True)
            try:
                b.wait_ios_console(session.host, session.nodes[name]["console"], timeout=session.args.boot_wait)
                break
            except (OSError, RuntimeError):
                if attempt == 3:
                    raise
                time.sleep(2)
    print("\nREADY: script đã nhả các kết nối console. Bây giờ mở Telnet ở terminal khác.", flush=True)
    card(case, session.nodes, session.host)
    session.evidence.setdefault("prepared_cases", []).append({"key": case.key, "nodes": list(case.nodes),
        "status": "PREPARED_MANUAL", "network_test_automatically_executed": False})
    session.save_evidence("manual-demo", result="PREPARED_MANUAL")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="10.8.0.1")
    p.add_argument("--port", type=int, default=3080)
    p.add_argument("--user", default="admin")
    p.add_argument("--password")
    p.add_argument("--project-id", type=lambda x: str(UUID(x)), default=PROJECT)
    p.add_argument("--console-host")
    p.add_argument("--budget-mib", type=int, default=10240)
    p.add_argument("--boot-wait", type=float, default=600)
    p.add_argument("--evidence-dir", default="verification/manual-demo")
    p.add_argument("--profile", choices=("present", "all"), default="present")
    p.add_argument("--list", action="store_true")
    p.add_argument("--preview", metavar="KEY")
    p.add_argument("--export-cards", type=Path, help="Write an offline UTF-8 testcase catalog")
    args = p.parse_args()
    args.auto_close = None
    if args.budget_mib <= 0 or args.boot_wait <= 0:
        p.error("RAM và boot-wait phải > 0")
    all_cases = catalog()
    lookup = {c.key: c for c in all_cases}
    if args.preview:
        key = args.preview
        if key not in lookup:
            p.error("Không có testcase " + key)
    if args.export_cards:
        from contextlib import redirect_stdout
        args.export_cards.parent.mkdir(parents=True, exist_ok=True)
        with args.export_cards.open("w", encoding="utf-8") as out, redirect_stdout(out):
            menu(all_cases)
            for case in all_cases:
                card(case)
        print(args.export_cards.resolve())
        return
    if args.preview:
        card(lookup[args.preview])
        return
    cases = all_cases[:6] if args.profile == 'present' else all_cases
    if args.list:
        menu(cases)
        return
    print(f"Đang kết nối GNS3 {args.host}:{args.port}, project {args.project_id}...", flush=True)
    session = LiveSession(args)
    try:
        session.validate_topology()
        print(f"Project: {session.project['name']} ({args.project_id})\nRAM cap: {args.budget_mib} MiB", flush=True)
        print("Đóng console cũ trước khi chuẩn bị node mới. Chỉ mở lại khi thấy READY.", flush=True)
        print("Profile present: 6 bài chung 4 QEMU, không boot lại khi chuyển bài. Bài 7–9 cần --profile all.", flush=True)
        menu(cases)
        current = 0
        prepare(session, cases[current])
        while True:
            command = input("\nDemo [Enter/số/key/r/u/m/q]> ")
            selection = choose(command, current, cases)
            if selection == "q":
                recovery(cases[current])
                break
            if selection == "m":
                menu(cases)
            elif selection == "r":
                card(cases[current], session.nodes, session.host)
            elif selection == "u":
                recovery(cases[current])
            elif selection in ("end", "invalid"):
                print("Đã hết danh sách." if selection == "end" else "Lựa chọn không hợp lệ.")
                menu(cases)
            else:
                recovery(cases[current])
                prepare(session, cases[selection])
                current = selection
    except (KeyboardInterrupt, EOFError):
        print("\nĐang dừng các node do phiên demo bật...", flush=True)
    finally:
        session.close()
        print("Đã dừng node do phiên này bật và khôi phục auto-close ban đầu.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as exc:
        print("Không chuẩn bị được demo: " + str(exc), file=sys.stderr)
        sys.exit(1)
