"""Non-intrusive automatic robot discovery (mDNS, interface inspection, ARP, scoped subnet).

Never scans unrelated subnets and NEVER executes motor commands during discovery.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from typing import Any, Optional

from deployment.ssh.ssh_client import RobotSSHClient


@dataclass
class DiscoveredCandidate:
    ip: str
    source: str  # "mdns" | "arp" | "subnet_scan" | "profile_default"
    ssh_open: bool
    hostname: str = ""
    interface: str = ""
    verified_studica_robot: bool = False
    architecture: str = ""
    notes: str = ""


def inspect_local_interfaces() -> list[dict[str, Any]]:
    """Inspect local network interfaces and IPv4 addresses."""
    interfaces: list[dict[str, Any]] = []
    try:
        res = subprocess.run(["ip", "-j", "addr"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0 and res.stdout.strip():
            raw = json.loads(res.stdout)
            for item in raw:
                ipv4s = [
                    f"{a['local']}/{a['prefixlen']}"
                    for a in item.get("addr_info", [])
                    if a.get("family") == "inet"
                ]
                interfaces.append(
                    {
                        "name": item.get("ifname", ""),
                        "state": item.get("operstate", "UNKNOWN"),
                        "ipv4": ipv4s,
                        "mac": item.get("address", ""),
                    }
                )
            return interfaces
    except Exception:
        pass
    return interfaces


def inspect_arp_neighbors(allowed_subnets: Optional[list[str]] = None) -> list[dict[str, str]]:
    """Read kernel ARP/neighbor cache, filtered to configured robot subnets when specified."""
    networks = [ipaddress.ip_network(s, strict=False) for s in (allowed_subnets or [])]
    neighbors: list[dict[str, str]] = []
    try:
        res = subprocess.run(["ip", "-j", "neigh"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0 and res.stdout.strip():
            for entry in json.loads(res.stdout):
                dst = entry.get("dst", "")
                if not dst or ":" in dst:
                    continue
                try:
                    ip_obj = ipaddress.ip_address(dst)
                except ValueError:
                    continue
                if networks and not any(ip_obj in net for net in networks):
                    continue
                neighbors.append(
                    {
                        "ip": dst,
                        "interface": entry.get("dev", ""),
                        "mac": entry.get("lladdr", ""),
                        "state": ",".join(entry.get("state", [])),
                    }
                )
    except Exception:
        pass
    return neighbors


def resolve_mdns(hostname: str = "vmx.local") -> Optional[str]:
    """Resolve robot mDNS hostname (e.g. vmx.local) without scanning external networks."""
    try:
        info = socket.getaddrinfo(hostname, 22, socket.AF_INET)
        if info:
            return str(info[0][4][0])
    except OSError:
        pass
    try:
        res = subprocess.run(
            ["avahi-resolve", "-4", "-n", hostname],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode == 0 and res.stdout.strip():
            parts = res.stdout.strip().split()
            if len(parts) >= 2:
                return parts[1]
    except Exception:
        pass
    return None


def check_tcp_port(ip: str, port: int = 22, timeout: float = 0.6) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def discover_robots(
    allowed_subnets: list[str],
    default_ips: Optional[list[str]] = None,
    mdns_hostname: str = "vmx.local",
    ssh_username: str = "vmx",
    ssh_password: Optional[str] = None,
    verify_identity: bool = True,
    scan_subnet: bool = False,
) -> list[dict[str, Any]]:
    """Discover Studica AMR candidates strictly within configured subnets.

    Order: mDNS -> profile defaults -> ARP neighbors -> optional scoped subnet TCP:22 scan.
    """
    candidates_map: dict[str, DiscoveredCandidate] = {}

    # 1. mDNS resolution
    mdns_ip = resolve_mdns(mdns_hostname)
    if mdns_ip:
        candidates_map[mdns_ip] = DiscoveredCandidate(
            ip=mdns_ip,
            source="mdns",
            ssh_open=check_tcp_port(mdns_ip),
            hostname=mdns_hostname,
        )

    # 2. Profile default IPs (e.g. 172.22.11.2, 10.12.34.2)
    for ip in default_ips or []:
        if ip and ip not in candidates_map:
            if check_tcp_port(ip, timeout=0.8):
                candidates_map[ip] = DiscoveredCandidate(
                    ip=ip, source="profile_default", ssh_open=True
                )

    # 3. ARP neighbors scoped to allowed_subnets
    for n in inspect_arp_neighbors(allowed_subnets):
        ip = n["ip"]
        if ip not in candidates_map:
            if check_tcp_port(ip, timeout=0.6):
                candidates_map[ip] = DiscoveredCandidate(
                    ip=ip,
                    source="arp",
                    ssh_open=True,
                    interface=n.get("interface", ""),
                )

    # 4. Optional scoped subnet scan (ONLY over allowed_subnets <= /24)
    if scan_subnet:
        probe_ips: list[str] = []
        for cidr in allowed_subnets:
            net = ipaddress.ip_network(cidr, strict=False)
            if net.prefixlen < 24:
                continue  # Safety guard: never scan broad networks larger than /24
            for host in net.hosts():
                s = str(host)
                if s not in candidates_map:
                    probe_ips.append(s)

        with ThreadPoolExecutor(max_workers=32) as pool:
            futs = {pool.submit(check_tcp_port, ip, 22, 0.35): ip for ip in probe_ips}
            for fut in as_completed(futs):
                ip = futs[fut]
                if fut.result():
                    candidates_map[ip] = DiscoveredCandidate(
                        ip=ip, source="subnet_scan", ssh_open=True
                    )

    # 5. Optional read-only SSH identity verification
    if verify_identity:
        for cand in candidates_map.values():
            if not cand.ssh_open:
                continue
            client = RobotSSHClient(
                host=cand.ip,
                username=ssh_username,
                password=ssh_password,
                timeout_sec=3.0,
            )
            res = client.run(
                "hostname && uname -m && test -d /usr/local/lib/vmxpi -o -d ~/studica_ws && echo STUDICA_VERIFIED",
                timeout=6.0,
            )
            if res.exit_code == 0 and "STUDICA_VERIFIED" in res.stdout:
                lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
                cand.hostname = lines[0] if len(lines) > 0 else cand.hostname
                cand.architecture = lines[1] if len(lines) > 1 else ""
                cand.verified_studica_robot = True
                cand.notes = "Verified Studica VMX/ROS2 host"
            else:
                cand.notes = "SSH reachable; credentials or Studica identity unverified"

    return [asdict(c) for c in candidates_map.values()]
