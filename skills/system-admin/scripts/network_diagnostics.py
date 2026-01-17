#!/usr/bin/env python3
"""
Network Diagnostics Tool - Production-grade network troubleshooting and diagnostics.

This script provides comprehensive network diagnostics including connectivity tests,
DNS resolution, port scanning, traceroute, and network interface analysis.

Features:
- Ping connectivity tests with statistics
- DNS resolution and reverse lookups
- TCP/UDP port connectivity checks
- Traceroute functionality
- Network interface information
- Bandwidth estimation (basic)
- Multiple output formats (text, JSON, CSV)
- Configurable timeouts and retry counts

Example Usage:
    # Basic connectivity test
    $ python3 network_diagnostics.py ping google.com

    # Check if port is open
    $ python3 network_diagnostics.py port-check 192.168.1.1 22 80 443

    # Trace route to destination
    $ python3 network_diagnostics.py traceroute 8.8.8.8

    # DNS lookup
    $ python3 network_diagnostics.py dns example.com --reverse

    # Network interface information
    $ python3 network_diagnostics.py interfaces --format json

    # Full diagnostic suite
    $ python3 network_diagnostics.py diagnose google.com --output report.json

Security Considerations:
- Some operations may require elevated privileges (e.g., raw socket for ping)
- Port scanning should only be performed on authorized systems
- Be mindful of network policies and firewall rules
- This tool does not store or transmit sensitive data

Author: System Administration Toolkit
Version: 1.0.0
License: MIT
"""

import argparse
import csv
import io
import json
import logging
import os
import platform
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

try:
    import psutil
except ImportError:
    print("Error: psutil library is required. Install with: pip install psutil", file=sys.stderr)
    sys.exit(1)


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class DiagnosticStatus(Enum):
    """Status levels for diagnostic results."""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"
    TIMEOUT = "timeout"
    ERROR = "error"


@dataclass
class DiagnosticResult:
    """Result of a diagnostic check."""
    test_name: str
    target: str
    status: DiagnosticStatus
    message: str
    duration_ms: float
    details: dict = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "test_name": self.test_name,
            "target": self.target,
            "status": self.status.value,
            "message": self.message,
            "duration_ms": self.duration_ms,
            "details": self.details,
            "timestamp": self.timestamp
        }


class NetworkDiagnostics:
    """
    Network diagnostics toolkit with comprehensive testing capabilities.

    Provides ping, DNS, port checking, traceroute, and interface analysis.
    """

    def __init__(self, timeout: float = 5.0, retries: int = 3):
        """
        Initialize the network diagnostics tool.

        Args:
            timeout: Default timeout in seconds for network operations
            retries: Default number of retries for failed operations
        """
        self.timeout = timeout
        self.retries = retries
        self.system = platform.system().lower()

    def ping(self, host: str, count: int = 4, timeout: Optional[float] = None) -> DiagnosticResult:
        """
        Perform ping test to a host.

        Args:
            host: Hostname or IP address to ping
            count: Number of ping packets to send
            timeout: Timeout in seconds (uses default if None)

        Returns:
            DiagnosticResult with ping statistics
        """
        timeout = timeout or self.timeout
        start_time = time.time()

        try:
            # Validate host input
            host = self._sanitize_host(host)

            # Build ping command based on OS
            if self.system == "windows":
                cmd = ["ping", "-n", str(count), "-w", str(int(timeout * 1000)), host]
            else:
                cmd = ["ping", "-c", str(count), "-W", str(int(timeout)), host]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout * count + 5
            )

            duration_ms = (time.time() - start_time) * 1000
            output = result.stdout

            # Parse ping statistics
            stats = self._parse_ping_output(output)

            if result.returncode == 0:
                status = DiagnosticStatus.SUCCESS
                message = f"Ping to {host} successful: {stats.get('received', 0)}/{count} packets received"
            elif stats.get('received', 0) > 0:
                status = DiagnosticStatus.PARTIAL
                message = f"Ping to {host} partial: {stats.get('received', 0)}/{count} packets received"
            else:
                status = DiagnosticStatus.FAILURE
                message = f"Ping to {host} failed: No response"

            return DiagnosticResult(
                test_name="ping",
                target=host,
                status=status,
                message=message,
                duration_ms=duration_ms,
                details=stats
            )

        except subprocess.TimeoutExpired:
            duration_ms = (time.time() - start_time) * 1000
            return DiagnosticResult(
                test_name="ping",
                target=host,
                status=DiagnosticStatus.TIMEOUT,
                message=f"Ping to {host} timed out after {timeout}s",
                duration_ms=duration_ms,
                details={"error": "timeout"}
            )
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"Ping error: {e}")
            return DiagnosticResult(
                test_name="ping",
                target=host,
                status=DiagnosticStatus.ERROR,
                message=f"Ping error: {str(e)}",
                duration_ms=duration_ms,
                details={"error": str(e)}
            )

    def _parse_ping_output(self, output: str) -> dict:
        """Parse ping command output to extract statistics."""
        stats = {
            "transmitted": 0,
            "received": 0,
            "packet_loss_percent": 100.0,
            "min_ms": None,
            "avg_ms": None,
            "max_ms": None
        }

        try:
            lines = output.lower().split('\n')

            for line in lines:
                # Parse packet statistics
                if 'packets transmitted' in line or 'packets:' in line:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if 'transmitted' in parts[i:i+2] if i < len(parts)-1 else False:
                            stats['transmitted'] = int(parts[i-1]) if parts[i-1].isdigit() else 0
                        if 'received' in parts[i:i+2] if i < len(parts)-1 else False:
                            stats['received'] = int(parts[i-1]) if parts[i-1].isdigit() else 0
                        if '%' in part:
                            try:
                                loss = float(part.replace('%', '').replace(',', ''))
                                stats['packet_loss_percent'] = loss
                            except ValueError:
                                pass

                # Parse RTT statistics
                if 'min/avg/max' in line or 'minimum' in line:
                    parts = line.split('=')
                    if len(parts) > 1:
                        time_parts = parts[-1].strip().split('/')
                        if len(time_parts) >= 3:
                            try:
                                stats['min_ms'] = float(time_parts[0].strip().split()[0])
                                stats['avg_ms'] = float(time_parts[1].strip().split()[0])
                                stats['max_ms'] = float(time_parts[2].strip().split()[0])
                            except (ValueError, IndexError):
                                pass

        except Exception as e:
            logger.debug(f"Error parsing ping output: {e}")

        return stats

    def dns_lookup(self, hostname: str, reverse: bool = False) -> DiagnosticResult:
        """
        Perform DNS resolution.

        Args:
            hostname: Hostname to resolve (or IP for reverse lookup)
            reverse: If True, perform reverse DNS lookup

        Returns:
            DiagnosticResult with DNS resolution information
        """
        start_time = time.time()

        try:
            hostname = self._sanitize_host(hostname)

            if reverse:
                # Reverse DNS lookup
                try:
                    result = socket.gethostbyaddr(hostname)
                    duration_ms = (time.time() - start_time) * 1000

                    return DiagnosticResult(
                        test_name="dns_reverse",
                        target=hostname,
                        status=DiagnosticStatus.SUCCESS,
                        message=f"Reverse DNS: {hostname} -> {result[0]}",
                        duration_ms=duration_ms,
                        details={
                            "hostname": result[0],
                            "aliases": list(result[1]),
                            "addresses": list(result[2])
                        }
                    )
                except socket.herror as e:
                    duration_ms = (time.time() - start_time) * 1000
                    return DiagnosticResult(
                        test_name="dns_reverse",
                        target=hostname,
                        status=DiagnosticStatus.FAILURE,
                        message=f"Reverse DNS failed: {str(e)}",
                        duration_ms=duration_ms,
                        details={"error": str(e)}
                    )
            else:
                # Forward DNS lookup
                # Get all address info
                try:
                    socket.setdefaulttimeout(self.timeout)
                    addr_info = socket.getaddrinfo(hostname, None)
                    duration_ms = (time.time() - start_time) * 1000

                    ipv4_addresses = list(set(
                        info[4][0] for info in addr_info if info[0] == socket.AF_INET
                    ))
                    ipv6_addresses = list(set(
                        info[4][0] for info in addr_info if info[0] == socket.AF_INET6
                    ))

                    return DiagnosticResult(
                        test_name="dns_forward",
                        target=hostname,
                        status=DiagnosticStatus.SUCCESS,
                        message=f"DNS resolved: {hostname} -> {', '.join(ipv4_addresses[:3])}",
                        duration_ms=duration_ms,
                        details={
                            "ipv4_addresses": ipv4_addresses,
                            "ipv6_addresses": ipv6_addresses,
                            "total_records": len(ipv4_addresses) + len(ipv6_addresses)
                        }
                    )
                except socket.gaierror as e:
                    duration_ms = (time.time() - start_time) * 1000
                    return DiagnosticResult(
                        test_name="dns_forward",
                        target=hostname,
                        status=DiagnosticStatus.FAILURE,
                        message=f"DNS resolution failed: {str(e)}",
                        duration_ms=duration_ms,
                        details={"error": str(e)}
                    )

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"DNS lookup error: {e}")
            return DiagnosticResult(
                test_name="dns",
                target=hostname,
                status=DiagnosticStatus.ERROR,
                message=f"DNS lookup error: {str(e)}",
                duration_ms=duration_ms,
                details={"error": str(e)}
            )

    def port_check(
        self,
        host: str,
        ports: list,
        protocol: str = "tcp",
        concurrent: bool = True
    ) -> list:
        """
        Check if ports are open on a host.

        Args:
            host: Hostname or IP address
            ports: List of port numbers to check
            protocol: Protocol to use (tcp or udp)
            concurrent: If True, check ports concurrently

        Returns:
            List of DiagnosticResult for each port
        """
        host = self._sanitize_host(host)
        results = []

        def check_single_port(port: int) -> DiagnosticResult:
            start_time = time.time()

            try:
                if protocol == "tcp":
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                else:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

                sock.settimeout(self.timeout)

                try:
                    result = sock.connect_ex((host, port))
                    duration_ms = (time.time() - start_time) * 1000

                    if result == 0:
                        # Try to get service name
                        try:
                            service = socket.getservbyport(port, protocol)
                        except OSError:
                            service = "unknown"

                        return DiagnosticResult(
                            test_name="port_check",
                            target=f"{host}:{port}",
                            status=DiagnosticStatus.SUCCESS,
                            message=f"Port {port}/{protocol} is OPEN ({service})",
                            duration_ms=duration_ms,
                            details={
                                "port": port,
                                "protocol": protocol,
                                "state": "open",
                                "service": service
                            }
                        )
                    else:
                        return DiagnosticResult(
                            test_name="port_check",
                            target=f"{host}:{port}",
                            status=DiagnosticStatus.FAILURE,
                            message=f"Port {port}/{protocol} is CLOSED",
                            duration_ms=duration_ms,
                            details={
                                "port": port,
                                "protocol": protocol,
                                "state": "closed",
                                "error_code": result
                            }
                        )
                finally:
                    sock.close()

            except socket.timeout:
                duration_ms = (time.time() - start_time) * 1000
                return DiagnosticResult(
                    test_name="port_check",
                    target=f"{host}:{port}",
                    status=DiagnosticStatus.TIMEOUT,
                    message=f"Port {port}/{protocol} check timed out (filtered?)",
                    duration_ms=duration_ms,
                    details={
                        "port": port,
                        "protocol": protocol,
                        "state": "filtered"
                    }
                )
            except Exception as e:
                duration_ms = (time.time() - start_time) * 1000
                return DiagnosticResult(
                    test_name="port_check",
                    target=f"{host}:{port}",
                    status=DiagnosticStatus.ERROR,
                    message=f"Port {port}/{protocol} check error: {str(e)}",
                    duration_ms=duration_ms,
                    details={
                        "port": port,
                        "protocol": protocol,
                        "error": str(e)
                    }
                )

        if concurrent and len(ports) > 1:
            with ThreadPoolExecutor(max_workers=min(10, len(ports))) as executor:
                futures = {executor.submit(check_single_port, port): port for port in ports}
                for future in as_completed(futures):
                    results.append(future.result())
        else:
            for port in ports:
                results.append(check_single_port(port))

        # Sort by port number
        results.sort(key=lambda r: r.details.get('port', 0))
        return results

    def traceroute(self, host: str, max_hops: int = 30, timeout: Optional[float] = None) -> DiagnosticResult:
        """
        Perform traceroute to a destination.

        Args:
            host: Destination hostname or IP
            max_hops: Maximum number of hops
            timeout: Timeout per hop in seconds

        Returns:
            DiagnosticResult with traceroute information
        """
        timeout = timeout or self.timeout
        start_time = time.time()

        try:
            host = self._sanitize_host(host)

            # Build traceroute command based on OS
            if self.system == "windows":
                cmd = ["tracert", "-d", "-h", str(max_hops), "-w", str(int(timeout * 1000)), host]
            elif self.system == "darwin":
                cmd = ["traceroute", "-n", "-m", str(max_hops), "-w", str(int(timeout)), host]
            else:
                cmd = ["traceroute", "-n", "-m", str(max_hops), "-w", str(int(timeout)), host]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout * max_hops + 10
            )

            duration_ms = (time.time() - start_time) * 1000
            output = result.stdout

            # Parse traceroute output
            hops = self._parse_traceroute_output(output)

            if hops:
                status = DiagnosticStatus.SUCCESS
                message = f"Traceroute to {host}: {len(hops)} hops"
            else:
                status = DiagnosticStatus.PARTIAL
                message = f"Traceroute to {host}: Completed with incomplete data"

            return DiagnosticResult(
                test_name="traceroute",
                target=host,
                status=status,
                message=message,
                duration_ms=duration_ms,
                details={
                    "hops": hops,
                    "max_hops": max_hops,
                    "total_hops": len(hops)
                }
            )

        except subprocess.TimeoutExpired:
            duration_ms = (time.time() - start_time) * 1000
            return DiagnosticResult(
                test_name="traceroute",
                target=host,
                status=DiagnosticStatus.TIMEOUT,
                message=f"Traceroute to {host} timed out",
                duration_ms=duration_ms,
                details={"error": "timeout"}
            )
        except FileNotFoundError:
            duration_ms = (time.time() - start_time) * 1000
            return DiagnosticResult(
                test_name="traceroute",
                target=host,
                status=DiagnosticStatus.ERROR,
                message="Traceroute command not found. Please install traceroute.",
                duration_ms=duration_ms,
                details={"error": "command_not_found"}
            )
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"Traceroute error: {e}")
            return DiagnosticResult(
                test_name="traceroute",
                target=host,
                status=DiagnosticStatus.ERROR,
                message=f"Traceroute error: {str(e)}",
                duration_ms=duration_ms,
                details={"error": str(e)}
            )

    def _parse_traceroute_output(self, output: str) -> list:
        """Parse traceroute output to extract hop information."""
        hops = []

        try:
            lines = output.strip().split('\n')

            for line in lines[1:]:  # Skip header line
                line = line.strip()
                if not line:
                    continue

                # Parse hop number and info
                parts = line.split()
                if not parts or not parts[0].isdigit():
                    continue

                hop_num = int(parts[0])
                hop_info = {
                    "hop": hop_num,
                    "ip": None,
                    "hostname": None,
                    "times_ms": []
                }

                # Extract IP addresses and times
                for part in parts[1:]:
                    if part == '*':
                        hop_info["times_ms"].append(None)
                    elif part.replace('.', '').isdigit() or ':' in part:
                        # Could be IP or time
                        if '.' in part and part.count('.') == 3:
                            hop_info["ip"] = part
                        else:
                            try:
                                time_val = float(part)
                                hop_info["times_ms"].append(time_val)
                            except ValueError:
                                pass
                    elif part == 'ms':
                        continue
                    elif not part.startswith('(') and not part.endswith(')'):
                        # Might be a time value
                        try:
                            time_val = float(part)
                            hop_info["times_ms"].append(time_val)
                        except ValueError:
                            pass

                hops.append(hop_info)

        except Exception as e:
            logger.debug(f"Error parsing traceroute output: {e}")

        return hops

    def get_interfaces(self) -> DiagnosticResult:
        """
        Get network interface information.

        Returns:
            DiagnosticResult with interface details
        """
        start_time = time.time()

        try:
            interfaces = []

            # Get interface addresses
            addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
            io_counters = psutil.net_io_counters(pernic=True)

            for iface_name, iface_addrs in addrs.items():
                iface_info = {
                    "name": iface_name,
                    "addresses": [],
                    "is_up": False,
                    "speed_mbps": 0,
                    "mtu": 0,
                    "bytes_sent": 0,
                    "bytes_recv": 0,
                    "packets_sent": 0,
                    "packets_recv": 0,
                    "errors_in": 0,
                    "errors_out": 0
                }

                # Get addresses
                for addr in iface_addrs:
                    addr_info = {
                        "family": str(addr.family.name) if hasattr(addr.family, 'name') else str(addr.family),
                        "address": addr.address,
                        "netmask": addr.netmask,
                        "broadcast": addr.broadcast
                    }
                    iface_info["addresses"].append(addr_info)

                # Get stats
                if iface_name in stats:
                    stat = stats[iface_name]
                    iface_info["is_up"] = stat.isup
                    iface_info["speed_mbps"] = stat.speed
                    iface_info["mtu"] = stat.mtu

                # Get I/O counters
                if iface_name in io_counters:
                    counters = io_counters[iface_name]
                    iface_info["bytes_sent"] = counters.bytes_sent
                    iface_info["bytes_recv"] = counters.bytes_recv
                    iface_info["packets_sent"] = counters.packets_sent
                    iface_info["packets_recv"] = counters.packets_recv
                    iface_info["errors_in"] = counters.errin
                    iface_info["errors_out"] = counters.errout

                interfaces.append(iface_info)

            duration_ms = (time.time() - start_time) * 1000

            # Count active interfaces
            active_count = sum(1 for i in interfaces if i["is_up"])

            return DiagnosticResult(
                test_name="interfaces",
                target="localhost",
                status=DiagnosticStatus.SUCCESS,
                message=f"Found {len(interfaces)} interfaces ({active_count} active)",
                duration_ms=duration_ms,
                details={
                    "interfaces": interfaces,
                    "total_count": len(interfaces),
                    "active_count": active_count
                }
            )

        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"Interface enumeration error: {e}")
            return DiagnosticResult(
                test_name="interfaces",
                target="localhost",
                status=DiagnosticStatus.ERROR,
                message=f"Interface enumeration error: {str(e)}",
                duration_ms=duration_ms,
                details={"error": str(e)}
            )

    def get_connections(self, kind: str = "inet") -> DiagnosticResult:
        """
        Get active network connections.

        Args:
            kind: Type of connections (inet, inet4, inet6, tcp, udp, all)

        Returns:
            DiagnosticResult with connection information
        """
        start_time = time.time()

        try:
            connections = []
            raw_conns = psutil.net_connections(kind=kind)

            for conn in raw_conns:
                conn_info = {
                    "family": str(conn.family.name) if hasattr(conn.family, 'name') else str(conn.family),
                    "type": str(conn.type.name) if hasattr(conn.type, 'name') else str(conn.type),
                    "local_address": f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else None,
                    "remote_address": f"{conn.raddr.ip}:{conn.raddr.port}" if conn.raddr else None,
                    "status": conn.status,
                    "pid": conn.pid
                }
                connections.append(conn_info)

            duration_ms = (time.time() - start_time) * 1000

            # Count by status
            status_counts = {}
            for conn in connections:
                status = conn["status"]
                status_counts[status] = status_counts.get(status, 0) + 1

            return DiagnosticResult(
                test_name="connections",
                target="localhost",
                status=DiagnosticStatus.SUCCESS,
                message=f"Found {len(connections)} active connections",
                duration_ms=duration_ms,
                details={
                    "connections": connections[:100],  # Limit to first 100
                    "total_count": len(connections),
                    "status_counts": status_counts,
                    "truncated": len(connections) > 100
                }
            )

        except psutil.AccessDenied:
            duration_ms = (time.time() - start_time) * 1000
            return DiagnosticResult(
                test_name="connections",
                target="localhost",
                status=DiagnosticStatus.ERROR,
                message="Access denied. Run with elevated privileges to see all connections.",
                duration_ms=duration_ms,
                details={"error": "access_denied"}
            )
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(f"Connection enumeration error: {e}")
            return DiagnosticResult(
                test_name="connections",
                target="localhost",
                status=DiagnosticStatus.ERROR,
                message=f"Connection enumeration error: {str(e)}",
                duration_ms=duration_ms,
                details={"error": str(e)}
            )

    def full_diagnostic(self, host: str) -> list:
        """
        Run a full diagnostic suite for a target host.

        Args:
            host: Target hostname or IP

        Returns:
            List of DiagnosticResult from all tests
        """
        results = []

        # DNS lookup
        logger.info(f"Running DNS lookup for {host}...")
        results.append(self.dns_lookup(host))

        # Ping test
        logger.info(f"Running ping test to {host}...")
        results.append(self.ping(host))

        # Common port check
        logger.info(f"Checking common ports on {host}...")
        common_ports = [22, 80, 443, 21, 25, 53, 110, 143, 3306, 5432, 8080]
        port_results = self.port_check(host, common_ports)
        results.extend(port_results)

        # Local interface info
        logger.info("Getting interface information...")
        results.append(self.get_interfaces())

        return results

    def _sanitize_host(self, host: str) -> str:
        """
        Sanitize and validate host input.

        Args:
            host: Hostname or IP address

        Returns:
            Sanitized host string

        Raises:
            ValueError: If host is invalid
        """
        if not host:
            raise ValueError("Host cannot be empty")

        # Remove any shell special characters
        host = host.strip()

        # Basic validation - alphanumeric, dots, hyphens, and colons (for IPv6)
        allowed_chars = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-:')
        if not all(c in allowed_chars for c in host):
            raise ValueError(f"Invalid characters in host: {host}")

        if len(host) > 255:
            raise ValueError("Host name too long")

        return host


def format_text_output(results: list) -> str:
    """Format results as human-readable text."""
    lines = [
        "=" * 70,
        "NETWORK DIAGNOSTICS REPORT",
        "=" * 70,
        f"Timestamp: {datetime.now().isoformat()}",
        "-" * 70,
    ]

    for result in results:
        status_icon = {
            DiagnosticStatus.SUCCESS: "[OK]  ",
            DiagnosticStatus.FAILURE: "[FAIL]",
            DiagnosticStatus.PARTIAL: "[PART]",
            DiagnosticStatus.TIMEOUT: "[TIME]",
            DiagnosticStatus.ERROR: "[ERR] "
        }.get(result.status, "[????]")

        lines.append(f"{status_icon} {result.message} ({result.duration_ms:.1f}ms)")

        # Add details for certain tests
        if result.test_name == "traceroute" and result.details.get("hops"):
            for hop in result.details["hops"][:10]:  # Limit output
                hop_ip = hop.get("ip", "*")
                times = hop.get("times_ms", [])
                times_str = " ".join(f"{t:.1f}ms" if t else "*" for t in times[:3])
                lines.append(f"       {hop['hop']:2d}. {hop_ip:15} {times_str}")

    lines.append("=" * 70)
    return "\n".join(lines)


def format_json_output(results: list) -> str:
    """Format results as JSON."""
    return json.dumps({
        "timestamp": datetime.now().isoformat(),
        "results": [r.to_dict() for r in results]
    }, indent=2)


def format_csv_output(results: list) -> str:
    """Format results as CSV."""
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "timestamp", "test_name", "target", "status",
        "message", "duration_ms"
    ])

    for result in results:
        writer.writerow([
            result.timestamp,
            result.test_name,
            result.target,
            result.status.value,
            result.message,
            result.duration_ms
        ])

    return output.getvalue()


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Network Diagnostics Tool - Diagnose and troubleshoot network issues",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s ping google.com                    # Ping a host
  %(prog)s dns example.com                    # DNS lookup
  %(prog)s dns 8.8.8.8 --reverse              # Reverse DNS
  %(prog)s port-check host.com 22 80 443      # Check specific ports
  %(prog)s traceroute 8.8.8.8                 # Trace route
  %(prog)s interfaces                         # Show network interfaces
  %(prog)s connections                        # Show active connections
  %(prog)s diagnose google.com --format json  # Full diagnostic

Exit Codes:
  0 - All tests passed
  1 - Some tests failed
  2 - Critical error occurred
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Diagnostic command")

    # Ping command
    ping_parser = subparsers.add_parser("ping", help="Ping a host")
    ping_parser.add_argument("host", help="Hostname or IP to ping")
    ping_parser.add_argument("-c", "--count", type=int, default=4,
                             help="Number of ping packets (default: 4)")

    # DNS command
    dns_parser = subparsers.add_parser("dns", help="DNS lookup")
    dns_parser.add_argument("hostname", help="Hostname or IP to lookup")
    dns_parser.add_argument("-r", "--reverse", action="store_true",
                            help="Perform reverse DNS lookup")

    # Port check command
    port_parser = subparsers.add_parser("port-check", help="Check if ports are open")
    port_parser.add_argument("host", help="Hostname or IP to check")
    port_parser.add_argument("ports", type=int, nargs="+",
                             help="Port numbers to check")
    port_parser.add_argument("-p", "--protocol", choices=["tcp", "udp"],
                             default="tcp", help="Protocol (default: tcp)")

    # Traceroute command
    trace_parser = subparsers.add_parser("traceroute", help="Trace route to destination")
    trace_parser.add_argument("host", help="Destination hostname or IP")
    trace_parser.add_argument("-m", "--max-hops", type=int, default=30,
                              help="Maximum number of hops (default: 30)")

    # Interfaces command
    subparsers.add_parser("interfaces", help="Show network interfaces")

    # Connections command
    conn_parser = subparsers.add_parser("connections", help="Show active connections")
    conn_parser.add_argument("-k", "--kind", default="inet",
                             choices=["inet", "inet4", "inet6", "tcp", "udp", "all"],
                             help="Connection type (default: inet)")

    # Full diagnostic command
    diag_parser = subparsers.add_parser("diagnose", help="Run full diagnostic suite")
    diag_parser.add_argument("host", help="Target hostname or IP")

    # Global options
    parser.add_argument("-f", "--format", choices=["text", "json", "csv"],
                        default="text", help="Output format (default: text)")
    parser.add_argument("-o", "--output", type=str,
                        help="Output file (default: stdout)")
    parser.add_argument("-t", "--timeout", type=float, default=5.0,
                        help="Timeout in seconds (default: 5)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable verbose logging")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Suppress non-essential output")

    return parser.parse_args()


def main():
    """Main entry point for network diagnostics."""
    args = parse_arguments()

    # Configure logging
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.ERROR)

    if not args.command:
        print("Error: No command specified. Use --help for usage.", file=sys.stderr)
        sys.exit(2)

    diag = NetworkDiagnostics(timeout=args.timeout)
    results = []

    try:
        if args.command == "ping":
            results.append(diag.ping(args.host, count=args.count))

        elif args.command == "dns":
            results.append(diag.dns_lookup(args.hostname, reverse=args.reverse))

        elif args.command == "port-check":
            results.extend(diag.port_check(args.host, args.ports, protocol=args.protocol))

        elif args.command == "traceroute":
            results.append(diag.traceroute(args.host, max_hops=args.max_hops))

        elif args.command == "interfaces":
            results.append(diag.get_interfaces())

        elif args.command == "connections":
            results.append(diag.get_connections(kind=args.kind))

        elif args.command == "diagnose":
            results.extend(diag.full_diagnostic(args.host))

    except ValueError as e:
        logger.error(f"Invalid input: {e}")
        sys.exit(2)
    except Exception as e:
        logger.error(f"Diagnostic error: {e}")
        sys.exit(2)

    # Format output
    formatters = {
        "text": format_text_output,
        "json": format_json_output,
        "csv": format_csv_output
    }
    output = formatters[args.format](results)

    # Write output
    if args.output:
        try:
            with open(args.output, 'w') as f:
                f.write(output)
            if not args.quiet:
                logger.info(f"Results written to {args.output}")
        except IOError as e:
            logger.error(f"Error writing output file: {e}")
            sys.exit(2)
    else:
        print(output)

    # Determine exit code
    has_failures = any(r.status in (DiagnosticStatus.FAILURE, DiagnosticStatus.ERROR)
                       for r in results)
    sys.exit(1 if has_failures else 0)


if __name__ == "__main__":
    main()
