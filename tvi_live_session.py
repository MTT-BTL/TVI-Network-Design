#!/usr/bin/env python3
"""Console utilities for scoped, evidence-producing GNS3 lab maintenance.

The caller supplies a project UUID. This module never creates/deletes nodes or
links. Nodes started by a session are stopped when that session is closed.
"""
import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import re
import time
import sys
import socket
from uuid import UUID

sys.dont_write_bytecode = True

import build_tvi_ha as b


class LiveSession:
    def __init__(self, args):
        self.args = args
        self.host = args.console_host or args.host
        password = args.password or os.getenv("GNS3_PASSWORD") or getpass("GNS3 password: ")
        self.api = b.GNS3Client(args.host, args.port, args.user, password,
                               os.getenv("GNS3_TOKEN"), api_version="auto")
        self.path = "/projects/" + args.project_id
        self.project = self.api.req("GET", self.path)
        if self.project["project_id"] != args.project_id:
            raise RuntimeError("Project UUID mismatch")
        self.auto_close_before = self.project.get("auto_close", False)
        self.manage_auto_close = args.auto_close is None
        desired_auto_close = args.auto_close == "on" if args.auto_close is not None else False
        if self.auto_close_before != desired_auto_close:
            self.project = self.api.req("PUT", self.path, {"auto_close": desired_auto_close})
        if self.project.get("status") != "opened":
            if self.project.get("auto_start"):
                raise RuntimeError("Disable project auto_start before scoped maintenance")
            self.api.req("POST", self.path + "/open")
            self.project = self.api.req("GET", self.path)
            if self.project.get("status") != "opened":
                raise RuntimeError("The selected project could not be opened")
        self.power = b.LabPower(self.api, self.path)
        self.nodes = self.power.snapshot()
        self.out = Path(args.evidence_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.evidence = {"project_id": args.project_id, "project": self.project["name"],
                         "started_at_utc": datetime.now(timezone.utc).isoformat(), "commands": []}

    def validate_topology(self):
        specs, wires = b.topology("ios", False, self.nodes)
        planned = {frozenset(((w.left, *b.port_pair(specs[w.left], w.lp)),
                              (w.right, *b.port_pair(specs[w.right], w.rp)))) for w in wires}
        by_id = {n["node_id"]: name for name, n in self.nodes.items()}
        actual = {frozenset((by_id[e["node_id"]], e["adapter_number"], e["port_number"])
                            for e in link["nodes"]) for link in self.api.req("GET", self.path + "/links")}
        if planned != actual:
            raise RuntimeError(f"Live wiring differs from the configuration plan: missing={len(planned - actual)}, extra={len(actual - planned)}")
        print("TOPOLOGY PASS", len(self.nodes), "nodes", len(actual), "links", flush=True)

    def select(self, names, wait=True):
        self.nodes = self.power.select(tuple(names), self.args.budget_mib, pause=1)
        if not wait:
            return self.nodes
        for name in names:
            node = self.nodes[name]
            if node.get("node_type") == "qemu":
                print("WAIT", name, flush=True)
                for attempt in range(1, 4):
                    try:
                        b.wait_ios_console(self.host, node["console"], timeout=self.args.boot_wait)
                        break
                    except (OSError, RuntimeError):
                        if attempt == 3:
                            raise
                        print("BOOT RETRY", name, attempt, flush=True)
                        time.sleep(2)
        return self.nodes

    @contextmanager
    def console(self, name, timeout=120):
        node = self.nodes[name]
        if node.get("status") != "started":
            raise RuntimeError(name + " is not running")
        deadline = time.monotonic() + timeout
        with b._connect_telnet(self.host, node["console"], deadline) as conn:
            raw = bytearray()
            if node["node_type"] == "qemu":
                b._enter_ios_enable(conn, raw, deadline)
                b._drain_idle(conn, raw)
                b._ios_exec(conn, raw, "terminal length 0", b._IOS_EXEC_PROMPT_RE, deadline, expect_echo=True)
                b._drain_idle(conn, raw)
                # Long IPv6 commands otherwise wrap/truncate at 80 columns,
                # making command-echo validation wait for text IOS removed.
                b._ios_exec(conn, raw, "terminal width 511", b._IOS_EXEC_PROMPT_RE, deadline, expect_echo=True)
                b._drain_idle(conn, raw)
            else:
                conn.sendall(b"\r")
                b._vpcs_exec(conn, raw, None, deadline)
                b._drain_idle(conn, raw)
            yield conn, raw, deadline

    def command(self, name, command, timeout=120):
        print("CLI", name, command, flush=True)
        for attempt in range(1, 4):
            try:
                with self.console(name, timeout) as (conn, raw, deadline):
                    if self.nodes[name]["node_type"] == "qemu":
                        output = b._ios_exec(conn, raw, command, b._IOS_EXEC_PROMPT_RE,
                                             deadline, handle_more=True, expect_echo=True)
                    else:
                        output = b._vpcs_exec(conn, raw, command, deadline)
                        if command not in output:
                            output = b._vpcs_exec(conn, raw, command, deadline)
                break
            except OSError as exc:
                self.evidence["commands"].append({"node": name, "command": command,
                                                 "attempt": attempt, "error": str(exc)})
                if attempt == 3:
                    raise
                print("CONSOLE RETRY", name, attempt, flush=True)
                time.sleep(2)
        self.evidence["commands"].append({"node": name, "command": command, "output": output})
        return output

    def configure(self, name, lines, save=False):
        print("CONFIGURE", name, len(lines), "lines", flush=True)
        with self.console(name, max(180, len(lines) * 3)) as (conn, raw, deadline):
            b._ios_exec(conn, raw, "configure terminal", b._IOS_CFG_PROMPT_RE, deadline, expect_echo=True)
            b._ios_exec(conn, raw, "no logging console", b._IOS_CFG_PROMPT_RE, deadline, expect_echo=True)
            try:
                for line in lines:
                    line = line.strip()
                    if not line or line.startswith("!"):
                        continue
                    output = b._ios_exec(conn, raw, line, b._IOS_CFG_PROMPT_RE, deadline, expect_echo=True)
                    b._check_ios_line_output(line, output)
            finally:
                b._ios_exec(conn, raw, "end", b._IOS_EXEC_PROMPT_RE, deadline, expect_echo=True)
            if save:
                b._ios_exec(conn, raw, "write memory", b._IOS_EXEC_PROMPT_RE, deadline,
                            confirm_prompts=True, expect_echo=True)
        self.evidence.setdefault("configuration_changes", []).append(
            {"node": name, "commands": list(lines), "saved": save})

    def backup(self, name):
        output = self.command(name, "show running-config")
        if not re.search(r"(?m)^hostname\s+" + re.escape(name) + r"\s*$", output):
            raise RuntimeError(name + ": refusing to deploy without a valid running-config backup")
        lines = output.replace("\r", "").splitlines()
        start = next(i for i, line in enumerate(lines) if line.startswith(("version ", "hostname ")))
        lines = [line for line in lines[start:] if not b._IOS_EXEC_PROMPT_RE.search("\n" + line)]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (self.out / f"{name}-{stamp}-before.cfg").write_text("\n".join(lines).strip() + "\n")
        return output

    def save_evidence(self, label, **extra):
        self.evidence.update(extra)
        self.evidence["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.out / f"{label}-{stamp}.json"
        path.write_text(json.dumps(self.evidence, ensure_ascii=False, indent=2))
        print("EVIDENCE", path.resolve(), flush=True)
        return path

    def close(self):
        self.power.stop_except(())
        if self.manage_auto_close and self.auto_close_before:
            self.api.req("PUT", self.path, {"auto_close": True})


def arguments(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--host", default="10.8.0.1")
    p.add_argument("--port", type=int, default=3080)
    p.add_argument("--project-id", required=True, type=lambda value: str(UUID(value)))
    p.add_argument("--user", default="admin")
    p.add_argument("--password")
    p.add_argument("--console-host")
    p.add_argument("--budget-mib", type=int, default=4096)
    p.add_argument("--boot-wait", type=float, default=300)
    p.add_argument("--evidence-dir", default="verification/ipv6-qos")
    p.add_argument("--auto-close", choices=("on", "off"), help="Explicit project auto-close setting; otherwise held off for this session")
    return p


def main():
    p = arguments(__doc__)
    p.add_argument("--nodes", nargs="*", default=[])
    p.add_argument("--command", action="append", default=[])
    p.add_argument("--api-get", action="append", default=[])
    p.add_argument("--console-tail")
    p.add_argument("--auth-lifetime", action="store_true")
    p.add_argument("--status", action="store_true", help="Save a compact project/node power-state snapshot")
    p.add_argument("--interactive", action="store_true", help="Read JSON console requests from stdin; quit or EOF stops owned nodes")
    args = p.parse_args()
    session = LiveSession(args)
    try:
        if args.status:
            snapshot = {"project_id": args.project_id,
                        "auto_close": session.project.get("auto_close"),
                        "node_count": len(session.nodes),
                        "running_nodes": [name for name, node in session.nodes.items()
                                          if node.get("status") != "stopped"]}
            session.save_evidence("power-state", power_state=snapshot)
            print(json.dumps(snapshot), flush=True)
            return
        if args.auth_lifetime:
            header = session.api.headers.get("Authorization", "")
            if header.startswith("Bearer "):
                payload = header.split()[1].split(".")[1]
                data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
                print("TOKEN_SECONDS_REMAINING", round(data["exp"] - time.time()), flush=True)
            else:
                print("BASIC_AUTH", flush=True)
            return
        if args.auto_close is not None and not args.nodes and not args.api_get and not args.console_tail:
            print("PROJECT auto_close", args.auto_close, flush=True)
            return
        if args.console_tail:
            node = session.nodes[args.console_tail]
            with socket.create_connection((session.host, node["console"]), timeout=5) as conn:
                conn.sendall(b"\r")
                conn.settimeout(1)
                chunks = []
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    try:
                        data = conn.recv(8192)
                        if not data:
                            break
                        chunks.append(data)
                    except socket.timeout:
                        pass
                output = b"".join(chunks).decode("utf-8", errors="replace")
                session.evidence["commands"].append({"node": args.console_tail, "command": "console boot tail", "output": output})
                session.save_evidence("boot")
                print(output[-4000:], flush=True)
            return
        for route in args.api_get:
            try:
                print(route, json.dumps(session.api.req("GET", route), ensure_ascii=False), flush=True)
            except b.APIError as exc:
                print(route, "HTTP", exc.status, flush=True)
        if args.api_get and not args.nodes:
            return
        if not args.nodes:
            print(json.dumps({"project": session.project, "nodes": session.nodes}, indent=2))
            return
        session.select(args.nodes)
        if args.interactive:
            print("READY JSON requests: node/command, node/config/save, or quit=true", flush=True)
            for line in sys.stdin:
                try:
                    request = json.loads(line)
                    if request.get("quit"):
                        break
                    name = request["node"]
                    if name not in args.nodes:
                        raise ValueError("Node is outside the selected diagnostic group")
                    if "config" in request:
                        session.configure(name, request["config"], save=request.get("save", False))
                    else:
                        print(session.command(name, request["command"], timeout=request.get("timeout", 120)), flush=True)
                    session.save_evidence("diagnostic")
                except (ValueError, KeyError, OSError, RuntimeError) as exc:
                    print("REQUEST ERROR", str(exc), flush=True)
            session.save_evidence("diagnostic")
            return
        for name in args.nodes:
            commands = args.command or (["show version", "show ipv6 interface brief", "show ipv6 route",
                                         "show policy-map interface"]
                                        if session.nodes[name]["node_type"] == "qemu" else ["show ip", "show ipv6", "help ping"])
            for command in commands:
                print(session.command(name, command), flush=True)
        session.save_evidence("inspect")
    finally:
        session.close()


if __name__ == "__main__":
    main()
