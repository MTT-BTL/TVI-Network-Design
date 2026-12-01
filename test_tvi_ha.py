#!/usr/bin/env python3
"""Demo tương tác & kiểm thử tự động GNS3: bật đúng node trên đường thử, chờ hội tụ rồi ping.

Để cùng thư mục với build_tvi_ha.py. Python 3.10+.
    python test_tvi_ha.py --list
    python test_tvi_ha.py --host 10.8.0.1 --project-id UUID
    python test_tvi_ha.py --host 10.8.0.1 --project-id UUID --tests fin,fin-gw,guest-fin,guest-ext,hn-dn --batch

Enter chạy ca kế. Số: chọn và chạy ca. p: bật và thử trước ca kế, giữ node nóng.
r: chạy lại ca hiện tại. w: ping lặp ca hiện tại (Ctrl+C về menu). q: dừng
node do phiên bật rồi thoát. t: trace đường hiện tại. k: thoát và giữ node.
Thêm --batch để chạy tuần tự toàn bộ các ca đã chọn và thoát không cần bấm phím.
Các bài WAN và ACL giả định bạn đã cấu hình startup-config và lưu VPCS.
"""
import argparse
import csv
import ipaddress
import math
import os
import re
import socket
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from getpass import getpass
from pathlib import Path
from uuid import UUID

from build_tvi_ha import (CAMPUS, CORE, DIST, EDGE, LEAF, LEAF2, SPINE, ZONES, GNS3Client, LabPower, home, second, wan_edge)


@dataclass(frozen=True)
class Case:
    key: str
    source: str       # Tên node VPCS trong GNS3
    source_ip: str    # Đối chiếu bằng show ip trước khi thử
    destination: str
    expected: str = "reply"


@dataclass(frozen=True)
class Demo:
    case: Case
    paths: tuple[tuple[str, ...], ...]
    controls: tuple[Case, ...] = ()
    leave_off: tuple[str, ...] = ()
    action: str = ""


FIN = "HCM-FIN-1"
FIN2 = "HCM-FIN-2"
GUEST = "HCM-HOST-GUEST"
MGMT = "HCM-HOST-MGMT"
HN = "HN-HOST-RND"
DN = "DN-HOST-LOG"
FAS = "HCM-ASW-FIN"
GAS = "HCM-ASW-GUEST"
MAS = "HCM-ASW-MGMT"

MAIN_SET = ("fin", "fin-gw", "guest-fin", "guest-ext", "core-failover", "hsrp",
            "office-app", "app-db", "fin-hn", "fin-dn", "hn-dn")


def demo_cases(isp):
    finance = Case("fin", FIN, "10.10.1.70", "10.10.1.71")
    finance_gw = Case("fin-gw", FIN, "10.10.1.70", "10.10.1.65")
    guest_gw = Case("guest-gw", GUEST, "10.10.40.10", "10.10.40.1")
    fin2_gw = Case("fin2-gw", FIN2, "10.10.1.71", "10.10.1.65")
    mgmt_gw = Case("mgmt-gw", MGMT, "10.10.99.10", "10.10.99.1")
    fin_path = (FIN, FAS, DIST)
    hcm_path = (*fin_path, CORE, EDGE["HCM"])
    guest_path = (GUEST, GAS, DIST)
    hn_path = (HN, "HN-ASW-RND", CAMPUS["HN"], wan_edge("HN", isp))
    dn_path = (DN, "DN-ASW-LOG", CAMPUS["DN"], wan_edge("DN", isp))
    app_path = ("HCM-HOST-APP", "HCM-ASW-APP", LEAF)
    db_path = (LEAF2, "HCM-ASW-DB", "HCM-HOST-DB")
    app_db_case = Case("app-db", "HCM-HOST-APP", "10.10.68.10", "10.10.72.10")
    fin_dmz_case = Case("fin-dmz", FIN, "10.10.1.70", "10.10.80.10")
    iot_gw = Case("iot-gw", "DN-HOST-IOT", "10.30.64.10", "10.30.64.1")
    iot_log_path = ("DN-HOST-IOT", "DN-ASW-IOT", CAMPUS["DN"], "DN-ASW-LOG", DN)
    iot_fin_path = ("DN-HOST-IOT", "DN-ASW-IOT", CAMPUS["DN"], wan_edge("DN", isp), isp,
                    wan_edge("HCM", isp), CORE, DIST, FAS, FIN)
    dmz_fin_path = ("HCM-HOST-DMZ", "HCM-ASW-DMZ", EDGE["HCM"], CORE, DIST, FAS, FIN)
    failover = Case("core-failover", FIN, "10.10.1.70", "10.10.252.10")
    hsrp = Case("hsrp", FIN, "10.10.1.70", "10.10.252.10")
    return {
        finance.key: Demo(finance, ((FIN, FAS, FIN2),)),
        finance_gw.key: Demo(finance_gw, (fin_path,)),
        guest_gw.key: Demo(guest_gw, (guest_path,)),
        "fin-mgmt": Demo(Case("fin-mgmt", FIN, "10.10.1.70", "10.10.99.10"), ((*fin_path, MAS, MGMT),)),
        "guest-fin-open": Demo(Case("guest-fin-open", GUEST, "10.10.40.10", "10.10.1.71"), ((*guest_path, FAS, FIN2),)),
        "guest-fin": Demo(Case("guest-fin", GUEST, "10.10.40.10", "10.10.1.71", "no_reply"),
                          ((*guest_path, FAS, FIN2),), (guest_gw, fin2_gw)),
        "guest-mgmt": Demo(Case("guest-mgmt", GUEST, "10.10.40.10", "10.10.99.10", "no_reply"),
                           ((*guest_path, MAS, MGMT),), (guest_gw, mgmt_gw)),
        "guest-ext": Demo(Case("guest-ext", GUEST, "10.10.40.10", "203.0.113.10"),
                          ((*guest_path, CORE, EDGE["HCM"], "ISP-A", "EXT-PC"),)),
        "office-app": Demo(Case("office-app", FIN, "10.10.1.70", "10.10.68.10"),
                           ((*fin_path, CORE, *reversed(app_path)),)),
        "app-db": Demo(app_db_case, ((*app_path, SPINE, *db_path),)),
        "db-app-blocked": Demo(Case("db-app-blocked", "HCM-HOST-DB", "10.10.72.10", "10.10.68.10", "no_reply"),
                               ((*reversed(db_path), SPINE, *reversed(app_path)),), (app_db_case,)),
        "dc-failover": Demo(Case("dc-failover", "HCM-HOST-APP", "10.10.68.10", "10.10.72.10"),
                           ((*app_path, SPINE, *db_path), (*app_path, second(SPINE), *db_path)),
                           action="Tắt Gi0/1 trên Leaf01 hướng Spine01. Kiểm route qua Spine02. Khôi phục bằng no shutdown."),
        "dmz-gw": Demo(Case("dmz-gw", "HCM-HOST-DMZ", "10.10.80.10", "10.10.80.1"),
                        (("HCM-HOST-DMZ", "HCM-ASW-DMZ", EDGE["HCM"]),)),
        "fin-dmz": Demo(fin_dmz_case, ((*hcm_path, "HCM-ASW-DMZ", "HCM-HOST-DMZ"),)),
        "dmz-fin": Demo(Case("dmz-fin", "HCM-HOST-DMZ", "10.10.80.10", "10.10.1.70", "no_reply"),
                        (dmz_fin_path,), (fin_dmz_case,)),
        "iot-log": Demo(Case("iot-log", "DN-HOST-IOT", "10.30.64.10", "10.30.30.10"),
                        (iot_log_path,)),
        "iot-fin": Demo(Case("iot-fin", "DN-HOST-IOT", "10.30.64.10", "10.10.1.70", "no_reply"),
                        (iot_fin_path,), (iot_gw, finance_gw, Case("fin-dn-v40", FIN, "10.10.1.70", "10.30.64.1"))),
        "hn-gw": Demo(Case("hn-gw", HN, "10.20.20.10", "10.20.20.1"), (hn_path[:-1],)),
        "dn-gw": Demo(Case("dn-gw", DN, "10.30.30.10", "10.30.30.1"), (dn_path[:-1],)),
        "fin-hn": Demo(Case("fin-hn", FIN, "10.10.1.70", "10.20.20.10"),
                        ((*hcm_path[:-1], wan_edge("HCM", isp), isp, *reversed(hn_path)),)),
        "fin-dn": Demo(Case("fin-dn", FIN, "10.10.1.70", "10.30.30.10"),
                        ((*hcm_path[:-1], wan_edge("HCM", isp), isp, *reversed(dn_path)),)),
        "hn-dn": Demo(Case("hn-dn", HN, "10.20.20.10", "10.30.30.10"),
                       ((*hn_path, isp, *reversed(dn_path)),), leave_off=(EDGE["HCM"], second(EDGE["HCM"]))),
        "core-failover": Demo(failover, (hcm_path, (*fin_path, second(CORE), EDGE["HCM"])),
                             action="Sau PASS, bấm w. Trên Dist01 shutdown Gi0/0 hướng Core01. Kiểm next hop đổi "
                                    "từ 10.10.252.2 sang 10.10.252.18 rồi no shutdown."),
        "hsrp": Demo(hsrp, (hcm_path, (FIN,FAS,second(DIST),CORE,EDGE["HCM"])),
                     action="Sau PASS, bấm w. Trên Dist01 shutdown interface Vlan11. Kiểm Active trên Dist02, "
                            "sau đó no shutdown SVI trên Dist01."),
        **gateway_cases(),
    }


def gateway_cases():
    demos = {}
    for zone in ZONES:
        network = ipaddress.IPv4Network(zone.subnet)
        source, offset = next(iter(zone.hosts.items()))
        key = f"{zone.site.lower()}-gw-{zone.label.lower()}"
        case = Case(key, source, str(network[offset]), str(network[1]))
        demos[key] = Demo(case, ((source, zone.switch, home(zone)),))
    return demos


PROMPT = re.compile(rb"(?:^|[\r\n])[^\r\n\x00-\x1f>]{1,80}>[ \t]*$")
ANSI = re.compile(rb"\x1b\[[0-?]*[ -/]*[@-~]")
OUTCOME = re.compile(
    r"(?:^|[\r\n])\s*(?:\d+(?:\.\d+){3}\s+icmp_seq=\d+\s+timeout|"
    r"\*\d+(?:\.\d+){3}\s+icmp_seq=\d+.+\(ICMP type:3\b)",
    re.IGNORECASE,
)


def read_prompt(connection, timeout=14):
    data = bytearray()
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        connection.settimeout(remaining)
        chunk = connection.recv(4096)
        if not chunk:
            raise ConnectionError("Console đóng kết nối")
        data.extend(chunk)
        # VPCS TCP thường nhận byte trực tiếp. Từ chối các tùy chọn Telnet nếu có.
        while True:
            option = re.search(rb"\xff([\xfb-\xfe])([\x00-\xff])", data)
            if not option:
                break
            verb, number = option.groups()
            if verb in (b"\xfb", b"\xfd"):  # WILL -> DONT, DO -> WONT.
                connection.sendall(b"\xff" + (b"\xfe" if verb == b"\xfb" else b"\xfc") + number)
            del data[option.start():option.end()]
        clean = ANSI.sub(b"", data).replace(b"\x00", b"")
        if PROMPT.search(clean):
            return clean.decode("utf-8", errors="replace")
        if len(data) > 65536:
            break
    raise TimeoutError("Không thấy prompt VPCS")


def _drain_vpcs_idle(connection, quiet_s=0.2, max_s=0.6):
    deadline = time.monotonic() + max_s
    while (remaining := deadline - time.monotonic()) > 0:
        connection.settimeout(min(quiet_s, remaining))
        try:
            chunk = connection.recv(4096)
        except socket.timeout:
            break
        if not chunk:
            break
        while True:
            option = re.search(rb"\xff([\xfb-\xfe])([\x00-\xff])", chunk)
            if not option:
                break
            verb, number = option.groups()
            if verb in (b"\xfb", b"\xfd"):
                connection.sendall(b"\xff" + (b"\xfe" if verb == b"\xfb" else b"\xfc") + number)
            chunk = chunk[:option.start()] + chunk[option.end():]


def vpcs_command(connection, command, timeout=14):
    _drain_vpcs_idle(connection, quiet_s=0.05, max_s=0.15)
    connection.sendall(command.encode("ascii") + b"\r")
    return read_prompt(connection, timeout=timeout)


def parse_ping(output, target):
    sender = re.escape(target)
    if re.search(rf"\bbytes from\s+{sender}(?=\s|:|$)", output, re.IGNORECASE):
        return "reply"
    if OUTCOME.search(output):
        return "no_reply"
    # Lỗi cú pháp, thiếu gateway hoặc ARP gateway thất bại cần được điều tra riêng.
    return "error"


def run_from_vpcs(case, nodes, host, command, *, options="", timeout=14):
    node = nodes.get(case.source)
    if not node or node.get("node_type") != "vpcs":
        raise ValueError(f"Không tìm được VPCS {case.source}")
    if node.get("status") != "started":
        raise ValueError(f"{case.source} chưa chạy")
    if node.get("console_type") != "telnet" or not node.get("console"):
        raise ValueError(f"{case.source} cần console Telnet trong GNS3")
    with socket.create_connection((host, node["console"]), timeout=4) as connection:
        connection.sendall(b"\r")
        read_prompt(connection)
        _drain_vpcs_idle(connection, quiet_s=0.2, max_s=0.6)
        ip_output = ""
        for _ in range(2):
            ip_output = vpcs_command(connection, "show ip")
            if re.search(rf"(?m)^[ \t]*IP/MASK[ \t]*:[ \t]*{re.escape(case.source_ip)}(?:/|\s|$)", ip_output):
                break
        else:
            raise ValueError(f"{case.source} cần IP {case.source_ip}; kiểm tra show ip")
        ipaddress.IPv4Address(case.destination)
        return vpcs_command(connection, f"{command} {case.destination}{options}", timeout)


def probe(case, nodes, host):
    output = run_from_vpcs(case, nodes, host, "ping", options=" -c 2")
    return parse_ping(output, case.destination), output


def node_path(api, path, demo, nodes):
    """Kiểm tra danh sách thiết bị trên các đoạn dây của đường thử đã định."""
    names = {n["node_id"]: name for name, n in nodes.items()}
    edges = {
        frozenset(names.get(end["node_id"]) for end in link["nodes"])
        for link in api.req("GET", path + "/links")
        if not link.get("suspend", False)
    }
    selected = []
    for hops in demo.paths:
        hops = list(hops)
        if missing := set(hops) - nodes.keys():
            raise ValueError("Đường thử thiếu node: " + ", ".join(sorted(missing)))
        for left, right in zip(hops, hops[1:]):
            if frozenset((left, right)) not in edges:
                raise ValueError(f"Thiếu dây đang hoạt động giữa {left} và {right} trên sơ đồ.")
        print("  " + " → ".join(hops), flush=True)
        selected.extend(hops)
    # Ra lệnh boot thiết bị mạng trước VPCS. Giữ thứ tự trong từng nhóm.
    return tuple(sorted(dict.fromkeys(selected), key=lambda name: nodes[name]["node_type"] == "vpcs"))


def observe(case, nodes, host):
    try:
        return probe(case, nodes, host)
    except (ValueError, OSError) as exc:
        return "error", str(exc)


def attempt(demo, nodes, host):
    for control in demo.controls:
        value, info = observe(control, nodes, host)
        if value != "reply":
            return "invalid", f"Đối chứng {control.source} → {control.destination}: {value}\n{info}"
    return observe(demo.case, nodes, host)


def log_result(writer, demo, actual, detail, elapsed, preflight=False):
    case = demo.case
    verdict = "PASS" if actual == case.expected else ("INVALID" if actual in ("invalid","error") else "FAIL")
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    event = "PREVIEW" if preflight else "TEST"
    print(f"{timestamp} {event} {verdict}  {case.source} → {case.destination}  "
          f"[{case.expected}/{actual}, {elapsed:.1f} s]", flush=True)
    if verdict != "PASS":
        print(detail.strip(), flush=True)
    writer.writerow([timestamp,event,case.key,case.source,case.destination,case.expected,actual,verdict,
                     f"{elapsed:.2f}",detail])
    return verdict


def wait_for_test(power, demo, args, writer, out, preflight=False):
    started = time.monotonic()
    host = args.console_host or args.host
    try:
        ordered = node_path(power.api, power.path, demo, power.snapshot())
        nodes = power.select(ordered, args.budget_mib, demo.leave_off, args.start_gap)
    except (ValueError, RuntimeError, OSError) as exc:
        log_result(writer, demo, "invalid", str(exc), time.monotonic()-started, preflight)
        out.flush()
        return False
    boot_commands = time.monotonic() - started
    print(f"Đã gửi lệnh bật/dừng trong {boot_commands:.1f} s. Chờ console và đường đi sẵn sàng…", flush=True)
    deadline = time.monotonic() + args.wait
    previous = None
    while True:
        actual, detail = attempt(demo, nodes, host)
        # Với ACL, chỉ xét kết quả sau hai ping đối chứng. Có reply bất ngờ là FAIL ngay.
        if actual == demo.case.expected or (demo.case.expected == "no_reply" and actual == "reply"):
            break
        if time.monotonic() >= deadline:
            break
        if actual != previous:
            print(f"  Kết quả tạm thời: {actual}. Thử lại khi đường đi hội tụ.", flush=True)
            previous = actual
        time.sleep(min(3, max(0, deadline - time.monotonic())))
        nodes = power.snapshot()
    result = log_result(writer, demo, actual, detail, time.monotonic()-started, preflight)
    out.flush()
    if result == "PASS" and demo.action:
        print(demo.action, flush=True)
    return result == "PASS"


def show_menu(demos, keys, cursor):
    print()
    for index, key in enumerate(keys):
        demo = demos[key]
        arrow = ">" if index == cursor else " "
        print(f"{arrow} {index+1:2}. {key:<18} {demo.case.source} → {demo.case.destination} [{demo.case.expected}]")


def menu(power, demos, keys, args, writer, out):
    cursor = 0
    last = None
    keep = False
    show_menu(demos, keys, cursor)
    try:
        while True:
            next_key = keys[cursor] if cursor < len(keys) else "hết lượt"
            choice = input(f"\nEnter chạy {next_key} | số chọn | p thử trước | r lặp | w theo dõi | t trace | l menu | q thoát | k giữ node: ").strip().lower()
            if choice in ("q","k"):
                keep = choice == "k"
                return
            if choice == "l":
                show_menu(demos, keys, cursor)
                continue
            if choice == "t" and last is not None:
                case = demos[last].case
                try:
                    trace = run_from_vpcs(case, power.snapshot(), args.console_host or args.host, "trace", timeout=40)
                    print(trace)
                    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
                    writer.writerow([timestamp,"TRACE",case.key,case.source,case.destination,"","","","",trace])
                    out.flush()
                except (ValueError, OSError) as exc:
                    print(f"Trace gặp lỗi: {exc}")
                continue
            if choice == "w" and last is not None:
                demo = demos[last]
                print("Theo dõi đường hiện tại. Ctrl+C để về menu. Có thể shutdown một cổng từ UI.")
                try:
                    while True:
                        started = time.monotonic()
                        actual, detail = attempt(demo, power.snapshot(), args.console_host or args.host)
                        log_result(writer, demo, actual, detail, time.monotonic()-started)
                        out.flush()
                        time.sleep(args.watch_gap)
                except KeyboardInterrupt:
                    print("\nVề menu, giữ các node đang chạy.")
                continue
            if choice == "r" and last is not None:
                key = last
            elif choice.isdigit() and 1 <= int(choice) <= len(keys):
                cursor = int(choice)-1
                key = keys[cursor]
            elif choice in ("","p") and cursor < len(keys):
                key = keys[cursor]
            else:
                print("Chọn số của ca hoặc dùng l để xem menu.")
                continue
            wait_for_test(power, demos[key], args, writer, out, preflight=choice=="p")
            last = key
            if choice not in ("p","r"):
                cursor += 1
    except (KeyboardInterrupt, EOFError):
        print("\nKết thúc demo.")
    finally:
        if not keep and power.owned:
            try:
                power.stop_except(())
            except (RuntimeError, OSError) as exc:
                print(f"Kiểm tra các node đã bật trong UI. Dừng tự động gặp lỗi: {exc}", file=sys.stderr)


def run_batch(power, demos, keys, args, writer, out):
    """Chạy tự động tuần tự các ca kiểm thử không cần tương tác và trả về số ca đạt."""
    passed = 0
    try:
        for index, key in enumerate(keys, 1):
            print(f"\n[{index}/{len(keys)}] Running test `{key}` ({demos[key].case.source} → {demos[key].case.destination})...", flush=True)
            if wait_for_test(power, demos[key], args, writer, out):
                passed += 1
        print(f"\nBATCH SUMMARY: {passed}/{len(keys)} PASS", flush=True)
    finally:
        if not args.keep and power.owned:
            try:
                power.stop_except(())
            except (RuntimeError, OSError) as exc:
                print(f"Kiểm tra các node đã bật trong UI. Dừng tự động gặp lỗi: {exc}", file=sys.stderr)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="In tất cả ca có sẵn")
    parser.add_argument("--tests", help="Danh sách ca theo thứ tự, cách nhau bằng dấu phẩy")
    parser.add_argument("--host", help="IP controller GNS3")
    parser.add_argument("--project-id", type=UUID)
    parser.add_argument("--port", type=int, default=3080)
    parser.add_argument("--scheme", choices=("http","https"), default="http")
    parser.add_argument("--user", default="admin")
    parser.add_argument("--password", default=os.getenv("GNS3_PASSWORD", "admin"),
                        help="Mật khẩu GNS3 (mặc định admin, hoặc đặt GNS3_PASSWORD; truyền - để nhập tay)")
    parser.add_argument("--api-version", choices=("auto","2","3"), default="auto")
    parser.add_argument("--no-auth", action="store_true", help="GNS3 v2 với xác thực đã tắt")
    parser.add_argument("--console-host", help="Địa chỉ máy truy cập được console VPCS, mặc định là --host")
    parser.add_argument("--isp", choices=("ISP-A","ISP-B"), default="ISP-A", help="ISP cho tuyến liên site")
    parser.add_argument("--budget-mib", type=int, default=4096, help="Ngân sách QEMU trong project, 0 bỏ trần")
    parser.add_argument("--start-gap", type=float, default=2, help="Số giây giữa hai lần bật QEMU")
    parser.add_argument("--wait", type=float, default=240, help="Cửa sổ chờ ping sau khi gửi lệnh bật, giây (mặc định 240)")
    parser.add_argument("--watch-gap", type=float, default=1, help="Số giây giữa hai lượt khi theo dõi")
    parser.add_argument("--batch", action="store_true", help="Chạy tuần tự các ca không cần menu tương tác")
    parser.add_argument("--keep", action="store_true", help="Khi chạy --batch, giữ nguyên các node vừa bật để kiểm CLI")
    parser.add_argument("--csv", type=Path, default=Path("demo-ping.csv"))
    args = parser.parse_args()
    demos = demo_cases(args.isp)
    if args.list:
        show_menu(demos, list(demos), 0)
        return
    if not args.host or not args.project_id:
        parser.error("Cần --host và --project-id")
    if args.budget_mib < 0 or any(not math.isfinite(n) or n < 0 for n in (args.start_gap,args.wait,args.watch_gap)):
        parser.error("Giá trị RAM và thời gian phải >= 0")
    if args.no_auth and args.api_version == "3":
        parser.error("--no-auth dùng cho v2")
    keys = [key.strip() for key in args.tests.split(",")] if args.tests else MAIN_SET
    unknown = [key for key in keys if key not in demos]
    if unknown:
        parser.error("Ca chưa có: " + ", ".join(unknown) + ". Dùng --list")
    token = os.getenv("GNS3_TOKEN") if args.api_version != "2" and not args.no_auth else None
    if token or args.no_auth:
        password = None
    elif args.password == "-":
        password = getpass(f"GNS3 password ({args.user}@{args.host}): ")
    else:
        password = args.password
    api = GNS3Client(args.host,args.port,args.user,password,token,scheme=args.scheme,
                     api_version=args.api_version,no_auth=args.no_auth)
    path = f"/projects/{args.project_id}"
    project = api.req("GET",path)
    if project.get("status") != "opened":
        raise ValueError("Mở đúng project trong UI trước khi chạy demo.")
    print(f"Project {project['name']} ({args.project_id}). Đóng console VPCS đã mở để script dùng console.")
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("a", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        if out.tell() == 0:
            writer.writerow(["timestamp","event","case","source","destination","expected",
                             "actual","verdict","elapsed_s","console_output"])
        if args.batch:
            passed = run_batch(LabPower(api, path), demos, keys, args, writer, out)
            if passed != len(keys):
                sys.exit(1)
        else:
            menu(LabPower(api, path), demos, keys, args, writer, out)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as exc:
        sys.exit(f"[Lỗi] {exc}")
