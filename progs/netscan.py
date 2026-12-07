#!/usr/bin/env python3
"""
Heimnetz-Scanner (schnelle Version): IP, Name (mDNS/DNS) und MAC aller Geräte.

Aufruf:
  python netscan3.py
  python netscan3.py --json
  python netscan3.py --subnet 192.168.2
  python netscan3.py --zeroconf     # zusätzlich zeroconf-Suche (dauert ca. 7 s länger)
"""

import argparse
import concurrent.futures as cf
import json
import platform
import re
import socket
import struct
import subprocess
import time

SUBNET_DEFAULT = "192.168.2"


# --------------------------------------------------------------------------
# Ping-Sweep + ARP
# --------------------------------------------------------------------------
def ping(ip: str) -> bool:
    if platform.system().lower() == "windows":
        cmd = ["ping", "-n", "1", "-w", "700", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    try:
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except OSError:
        return False


def read_arp(subnet: str) -> dict:
    try:
        out = subprocess.run(["arp", "-a"], capture_output=True, text=True,
                             errors="ignore").stdout
    except OSError:
        return {}
    result = {}
    mac_re = re.compile(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}")
    ip_re = re.compile(r"(%s\.\d{1,3})" % re.escape(subnet))
    for line in out.splitlines():
        ip_m, mac_m = ip_re.search(line), mac_re.search(line)
        if not ip_m or not mac_m:
            continue
        mac = mac_m.group(0).lower().replace("-", ":")
        if mac == "ff:ff:ff:ff:ff:ff" or ip_m.group(1).endswith(".255"):
            continue
        result[ip_m.group(1)] = mac
    return result


def find_hosts(subnet: str) -> dict:
    ips = [f"{subnet}.{i}" for i in range(1, 255)]
    with cf.ThreadPoolExecutor(max_workers=254) as ex:      # alle gleichzeitig
        alive = {ip for ip, ok in zip(ips, ex.map(ping, ips)) if ok}
    arp = read_arp(subnet)
    hosts = {ip: arp.get(ip, "") for ip in alive}
    for ip, mac in arp.items():          # Geräte, die nicht auf Ping antworten
        hosts.setdefault(ip, mac)
    return hosts


def local_ip(subnet: str):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((f"{subnet}.1", 9))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


# --------------------------------------------------------------------------
# Namen: Reverse-mDNS und Reverse-DNS
# --------------------------------------------------------------------------
def _read_name(data: bytes, pos: int):
    labels, jumped, end = [], False, pos
    while True:
        length = data[pos]
        if length == 0:
            pos += 1
            break
        if length & 0xC0 == 0xC0:
            ptr = ((length & 0x3F) << 8) | data[pos + 1]
            if not jumped:
                end = pos + 2
            pos, jumped = ptr, True
            continue
        pos += 1
        labels.append(data[pos:pos + length].decode("utf-8", "ignore"))
        pos += length
    if not jumped:
        end = pos
    return ".".join(labels), end


def reverse_mdns(ip: str, timeout: float = 0.8):
    rev = ".".join(reversed(ip.split("."))) + ".in-addr.arpa"
    q = b"".join(bytes([len(p)]) + p.encode() for p in rev.split(".")) + b"\x00"
    packet = struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0) + q + struct.pack(">HH", 12, 0x8001)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(packet, (ip, 5353))
        data, _ = s.recvfrom(4096)
        _, _, qd, an, _, _ = struct.unpack(">HHHHHH", data[:12])
        pos = 12
        for _ in range(qd):
            _, pos = _read_name(data, pos)
            pos += 4
        for _ in range(an):
            _, pos = _read_name(data, pos)
            rtype, _, _, rdlen = struct.unpack(">HHIH", data[pos:pos + 10])
            pos += 10
            if rtype == 12:
                name, _ = _read_name(data, pos)
                return name
            pos += rdlen
    except (OSError, IndexError, struct.error):
        pass
    finally:
        s.close()
    return None


def reverse_dns(ip: str):
    try:
        return socket.gethostbyaddr(ip)[0]
    except (OSError, socket.herror):
        return None


def resolve(ip: str):
    """Gibt (mdns, dns) zurück."""
    return reverse_mdns(ip), reverse_dns(ip)


# --------------------------------------------------------------------------
# Optional: zeroconf (langsamer, findet aber mehr Namen)
# --------------------------------------------------------------------------
def zeroconf_names(wait: float = 4.0) -> dict:
    try:
        from zeroconf import (ServiceBrowser, ServiceStateChange, Zeroconf,
                              ZeroconfServiceTypes)
    except ImportError:
        print("Hinweis: zeroconf ist nicht installiert (pip install zeroconf)")
        return {}

    names = {}
    zc = Zeroconf()

    def on_change(zeroconf, service_type, name, state_change):
        if state_change is ServiceStateChange.Removed:
            return
        info = zeroconf.get_service_info(service_type, name, timeout=1500)
        if info and info.server:
            host = info.server.rstrip(".")
            for addr in info.parsed_addresses():
                names.setdefault(addr, host)

    try:
        types = ZeroconfServiceTypes.find(zc=zc, timeout=3)
        browsers = []
        for t in types:
            if "_sub." in t:
                continue
            try:
                browsers.append(ServiceBrowser(zc, t, handlers=[on_change]))
            except Exception:
                continue
        time.sleep(wait)
        for b in browsers:
            b.cancel()
    except Exception:
        pass
    finally:
        zc.close()
    return names


# --------------------------------------------------------------------------
# Hauptfunktion
# --------------------------------------------------------------------------
def scan(subnet: str = SUBNET_DEFAULT, use_zeroconf: bool = False) -> list:
    """Liste von Dicts: [{'ip', 'name', 'mdns', 'dns', 'mac'}]"""
    lip = local_ip(subnet)
    hosts = find_hosts(subnet)
    if lip:
        hosts.setdefault(lip, "")

    ips = list(hosts)
    with cf.ThreadPoolExecutor(max_workers=max(1, len(ips))) as ex:
        names = dict(zip(ips, ex.map(resolve, ips)))

    zc_names = zeroconf_names() if use_zeroconf else {}

    devices = []
    for ip in sorted(hosts, key=lambda x: int(x.split(".")[-1])):
        mdns, dns = names[ip]
        mdns = mdns or zc_names.get(ip)
        devices.append({
            "ip": ip,
            "name": mdns or dns,
            "mdns": mdns,
            "dns": dns,
            "mac": hosts[ip] or None,
        })
    return devices


def main():
    ap = argparse.ArgumentParser(description="Heimnetz-Scanner (schnell)")
    ap.add_argument("--subnet", default=SUBNET_DEFAULT, help="z.B. 192.168.2")
    ap.add_argument("--json", action="store_true", help="Ausgabe als JSON")
    ap.add_argument("--zeroconf", action="store_true",
                    help="zusätzliche zeroconf-Suche (dauert länger)")
    args = ap.parse_args()

    t0 = time.time()
    devices = scan(args.subnet, use_zeroconf=args.zeroconf)
    if args.json:
        print(json.dumps(devices, indent=2, ensure_ascii=False))
        return

    print(f"{'IP':<15} {'Name':<35} MAC")
    print("-" * 70)
    for d in devices:
        print(f"{d['ip']:<15} {(d['name'] or '-'):<35} {d['mac'] or '-'}")
    print(f"\n{len(devices)} Geräte gefunden in {time.time() - t0:.1f} s.")


if __name__ == "__main__":
    main()