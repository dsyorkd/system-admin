#!/usr/bin/env python3
"""
System Health Monitor - Production-grade system monitoring and health reporting.

This script monitors CPU, memory, disk usage, and generates comprehensive
system health reports. It supports multiple output formats, configurable
thresholds, and alerting capabilities.

Features:
- Real-time CPU, memory, and disk monitoring
- Configurable warning and critical thresholds
- Multiple output formats (text, JSON, CSV)
- Health score calculation
- Alert generation for threshold violations
- Continuous monitoring mode with configurable intervals

Example Usage:
    # Basic system health check
    $ python3 monitor_system.py

    # JSON output with custom thresholds
    $ python3 monitor_system.py --format json --cpu-warning 70 --cpu-critical 90

    # Continuous monitoring every 30 seconds
    $ python3 monitor_system.py --continuous --interval 30

    # Generate detailed report to file
    $ python3 monitor_system.py --format json --output /var/log/health_report.json

    # Monitor specific resources only
    $ python3 monitor_system.py --check cpu memory

Security Considerations:
- This script reads system metrics and does not require elevated privileges
- Log files should be written to appropriate directories with proper permissions
- Avoid exposing sensitive system information in shared environments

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
import signal
import sys
import time
from dataclasses import dataclass, field, asdict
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


class HealthStatus(Enum):
    """Health status levels for system components."""
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class Thresholds:
    """Configurable thresholds for system metrics."""
    cpu_warning: float = 70.0
    cpu_critical: float = 90.0
    memory_warning: float = 70.0
    memory_critical: float = 90.0
    disk_warning: float = 80.0
    disk_critical: float = 95.0
    load_warning: float = 1.0  # Per CPU core
    load_critical: float = 2.0  # Per CPU core


@dataclass
class MetricResult:
    """Result of a metric check."""
    name: str
    value: float
    unit: str
    status: HealthStatus
    message: str
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "status": self.status.value,
            "message": self.message,
            "details": self.details
        }


@dataclass
class HealthReport:
    """Complete system health report."""
    timestamp: str
    hostname: str
    metrics: list
    overall_status: HealthStatus
    health_score: float
    alerts: list

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "timestamp": self.timestamp,
            "hostname": self.hostname,
            "metrics": [m.to_dict() if isinstance(m, MetricResult) else m for m in self.metrics],
            "overall_status": self.overall_status.value,
            "health_score": self.health_score,
            "alerts": self.alerts
        }


class SystemMonitor:
    """
    System health monitor with configurable thresholds and alerting.

    This class provides comprehensive system monitoring including CPU,
    memory, disk, and system load metrics with configurable thresholds.
    """

    def __init__(self, thresholds: Optional[Thresholds] = None):
        """
        Initialize the system monitor.

        Args:
            thresholds: Custom thresholds for alerting. Uses defaults if None.
        """
        self.thresholds = thresholds or Thresholds()
        self._running = True

    def _get_status(self, value: float, warning: float, critical: float) -> HealthStatus:
        """
        Determine health status based on value and thresholds.

        Args:
            value: Current metric value
            warning: Warning threshold
            critical: Critical threshold

        Returns:
            HealthStatus indicating the health level
        """
        if value >= critical:
            return HealthStatus.CRITICAL
        elif value >= warning:
            return HealthStatus.WARNING
        return HealthStatus.HEALTHY

    def check_cpu(self) -> MetricResult:
        """
        Check CPU usage and return metric result.

        Returns:
            MetricResult with CPU usage information
        """
        try:
            # Get CPU percentage with a short interval for accuracy
            cpu_percent = psutil.cpu_percent(interval=1)
            cpu_count = psutil.cpu_count()
            cpu_freq = psutil.cpu_freq()

            status = self._get_status(
                cpu_percent,
                self.thresholds.cpu_warning,
                self.thresholds.cpu_critical
            )

            # Get per-CPU usage for details
            per_cpu = psutil.cpu_percent(interval=0.1, percpu=True)

            details = {
                "cpu_count": cpu_count,
                "cpu_count_logical": psutil.cpu_count(logical=True),
                "per_cpu_percent": per_cpu,
            }

            if cpu_freq:
                details["frequency_mhz"] = {
                    "current": round(cpu_freq.current, 2),
                    "min": round(cpu_freq.min, 2) if cpu_freq.min else None,
                    "max": round(cpu_freq.max, 2) if cpu_freq.max else None
                }

            message = f"CPU usage at {cpu_percent}%"
            if status == HealthStatus.CRITICAL:
                message += " - CRITICAL: Immediate attention required"
            elif status == HealthStatus.WARNING:
                message += " - WARNING: Usage elevated"

            return MetricResult(
                name="cpu",
                value=cpu_percent,
                unit="percent",
                status=status,
                message=message,
                details=details
            )
        except Exception as e:
            logger.error(f"Error checking CPU: {e}")
            return MetricResult(
                name="cpu",
                value=-1,
                unit="percent",
                status=HealthStatus.UNKNOWN,
                message=f"Error checking CPU: {e}",
                details={}
            )

    def check_memory(self) -> MetricResult:
        """
        Check memory usage and return metric result.

        Returns:
            MetricResult with memory usage information
        """
        try:
            mem = psutil.virtual_memory()
            swap = psutil.swap_memory()

            status = self._get_status(
                mem.percent,
                self.thresholds.memory_warning,
                self.thresholds.memory_critical
            )

            details = {
                "total_gb": round(mem.total / (1024**3), 2),
                "available_gb": round(mem.available / (1024**3), 2),
                "used_gb": round(mem.used / (1024**3), 2),
                "cached_gb": round(getattr(mem, 'cached', 0) / (1024**3), 2),
                "buffers_gb": round(getattr(mem, 'buffers', 0) / (1024**3), 2),
                "swap": {
                    "total_gb": round(swap.total / (1024**3), 2),
                    "used_gb": round(swap.used / (1024**3), 2),
                    "percent": swap.percent
                }
            }

            message = f"Memory usage at {mem.percent}% ({details['used_gb']:.1f}GB / {details['total_gb']:.1f}GB)"
            if status == HealthStatus.CRITICAL:
                message += " - CRITICAL: Memory exhaustion risk"
            elif status == HealthStatus.WARNING:
                message += " - WARNING: Memory pressure detected"

            return MetricResult(
                name="memory",
                value=mem.percent,
                unit="percent",
                status=status,
                message=message,
                details=details
            )
        except Exception as e:
            logger.error(f"Error checking memory: {e}")
            return MetricResult(
                name="memory",
                value=-1,
                unit="percent",
                status=HealthStatus.UNKNOWN,
                message=f"Error checking memory: {e}",
                details={}
            )

    def check_disk(self, paths: Optional[list] = None) -> list:
        """
        Check disk usage for specified paths or all mounted partitions.

        Args:
            paths: List of paths to check. If None, checks all partitions.

        Returns:
            List of MetricResult objects for each disk/partition
        """
        results = []

        try:
            if paths:
                partitions_to_check = [(p, p) for p in paths]
            else:
                # Get all mounted partitions, excluding special filesystems
                partitions = psutil.disk_partitions(all=False)
                partitions_to_check = [(p.mountpoint, p.device) for p in partitions]

            for mountpoint, device in partitions_to_check:
                try:
                    usage = psutil.disk_usage(mountpoint)

                    status = self._get_status(
                        usage.percent,
                        self.thresholds.disk_warning,
                        self.thresholds.disk_critical
                    )

                    details = {
                        "device": device,
                        "mountpoint": mountpoint,
                        "total_gb": round(usage.total / (1024**3), 2),
                        "used_gb": round(usage.used / (1024**3), 2),
                        "free_gb": round(usage.free / (1024**3), 2),
                    }

                    message = f"Disk {mountpoint}: {usage.percent}% used ({details['free_gb']:.1f}GB free)"
                    if status == HealthStatus.CRITICAL:
                        message += " - CRITICAL: Disk space critically low"
                    elif status == HealthStatus.WARNING:
                        message += " - WARNING: Disk space running low"

                    results.append(MetricResult(
                        name=f"disk:{mountpoint}",
                        value=usage.percent,
                        unit="percent",
                        status=status,
                        message=message,
                        details=details
                    ))
                except PermissionError:
                    logger.warning(f"Permission denied accessing {mountpoint}")
                except Exception as e:
                    logger.warning(f"Error checking disk {mountpoint}: {e}")

        except Exception as e:
            logger.error(f"Error enumerating disks: {e}")
            results.append(MetricResult(
                name="disk",
                value=-1,
                unit="percent",
                status=HealthStatus.UNKNOWN,
                message=f"Error checking disks: {e}",
                details={}
            ))

        return results

    def check_load(self) -> MetricResult:
        """
        Check system load average.

        Returns:
            MetricResult with load average information
        """
        try:
            load1, load5, load15 = psutil.getloadavg()
            cpu_count = psutil.cpu_count()

            # Normalize load by CPU count
            load_per_cpu = load1 / cpu_count if cpu_count else load1

            status = self._get_status(
                load_per_cpu,
                self.thresholds.load_warning,
                self.thresholds.load_critical
            )

            details = {
                "load_1min": round(load1, 2),
                "load_5min": round(load5, 2),
                "load_15min": round(load15, 2),
                "cpu_count": cpu_count,
                "load_per_cpu": round(load_per_cpu, 2)
            }

            message = f"Load average: {load1:.2f}, {load5:.2f}, {load15:.2f} ({load_per_cpu:.2f} per CPU)"
            if status == HealthStatus.CRITICAL:
                message += " - CRITICAL: System overloaded"
            elif status == HealthStatus.WARNING:
                message += " - WARNING: High system load"

            return MetricResult(
                name="load",
                value=load_per_cpu,
                unit="load_per_cpu",
                status=status,
                message=message,
                details=details
            )
        except Exception as e:
            logger.error(f"Error checking load: {e}")
            return MetricResult(
                name="load",
                value=-1,
                unit="load_per_cpu",
                status=HealthStatus.UNKNOWN,
                message=f"Error checking load: {e}",
                details={}
            )

    def check_uptime(self) -> MetricResult:
        """
        Check system uptime.

        Returns:
            MetricResult with uptime information
        """
        try:
            boot_time = psutil.boot_time()
            uptime_seconds = time.time() - boot_time

            days = int(uptime_seconds // 86400)
            hours = int((uptime_seconds % 86400) // 3600)
            minutes = int((uptime_seconds % 3600) // 60)

            details = {
                "boot_time": datetime.fromtimestamp(boot_time).isoformat(),
                "uptime_seconds": int(uptime_seconds),
                "uptime_days": days,
                "uptime_hours": hours,
                "uptime_minutes": minutes
            }

            message = f"System uptime: {days}d {hours}h {minutes}m"

            return MetricResult(
                name="uptime",
                value=uptime_seconds,
                unit="seconds",
                status=HealthStatus.HEALTHY,
                message=message,
                details=details
            )
        except Exception as e:
            logger.error(f"Error checking uptime: {e}")
            return MetricResult(
                name="uptime",
                value=-1,
                unit="seconds",
                status=HealthStatus.UNKNOWN,
                message=f"Error checking uptime: {e}",
                details={}
            )

    def calculate_health_score(self, metrics: list) -> float:
        """
        Calculate overall health score from 0-100.

        Args:
            metrics: List of MetricResult objects

        Returns:
            Health score as a float from 0-100
        """
        if not metrics:
            return 0.0

        scores = []
        weights = {
            "cpu": 2.0,
            "memory": 2.0,
            "disk": 1.5,
            "load": 1.5,
            "uptime": 0.5
        }

        for metric in metrics:
            # Determine base metric type
            metric_type = metric.name.split(":")[0]
            weight = weights.get(metric_type, 1.0)

            if metric.status == HealthStatus.HEALTHY:
                score = 100
            elif metric.status == HealthStatus.WARNING:
                score = 60
            elif metric.status == HealthStatus.CRITICAL:
                score = 20
            else:
                score = 50  # Unknown status

            scores.append((score, weight))

        total_weight = sum(w for _, w in scores)
        if total_weight == 0:
            return 0.0

        weighted_sum = sum(s * w for s, w in scores)
        return round(weighted_sum / total_weight, 1)

    def generate_alerts(self, metrics: list) -> list:
        """
        Generate alert messages for metrics exceeding thresholds.

        Args:
            metrics: List of MetricResult objects

        Returns:
            List of alert message strings
        """
        alerts = []

        for metric in metrics:
            if metric.status == HealthStatus.CRITICAL:
                alerts.append({
                    "level": "CRITICAL",
                    "metric": metric.name,
                    "message": metric.message,
                    "value": metric.value,
                    "timestamp": datetime.now().isoformat()
                })
            elif metric.status == HealthStatus.WARNING:
                alerts.append({
                    "level": "WARNING",
                    "metric": metric.name,
                    "message": metric.message,
                    "value": metric.value,
                    "timestamp": datetime.now().isoformat()
                })

        return alerts

    def generate_report(self, checks: Optional[list] = None) -> HealthReport:
        """
        Generate a comprehensive health report.

        Args:
            checks: List of checks to run. Options: cpu, memory, disk, load, uptime.
                   If None, runs all checks.

        Returns:
            HealthReport with all metrics and overall status
        """
        import socket

        available_checks = {
            "cpu": self.check_cpu,
            "memory": self.check_memory,
            "disk": self.check_disk,
            "load": self.check_load,
            "uptime": self.check_uptime
        }

        if checks is None:
            checks = list(available_checks.keys())

        metrics = []

        for check_name in checks:
            if check_name in available_checks:
                result = available_checks[check_name]()
                if isinstance(result, list):
                    metrics.extend(result)
                else:
                    metrics.append(result)

        # Determine overall status
        statuses = [m.status for m in metrics]
        if HealthStatus.CRITICAL in statuses:
            overall_status = HealthStatus.CRITICAL
        elif HealthStatus.WARNING in statuses:
            overall_status = HealthStatus.WARNING
        elif HealthStatus.UNKNOWN in statuses and len(set(statuses)) == 1:
            overall_status = HealthStatus.UNKNOWN
        else:
            overall_status = HealthStatus.HEALTHY

        health_score = self.calculate_health_score(metrics)
        alerts = self.generate_alerts(metrics)

        return HealthReport(
            timestamp=datetime.now().isoformat(),
            hostname=socket.gethostname(),
            metrics=metrics,
            overall_status=overall_status,
            health_score=health_score,
            alerts=alerts
        )

    def stop(self):
        """Signal the monitor to stop continuous monitoring."""
        self._running = False


def format_text_report(report: HealthReport) -> str:
    """
    Format health report as human-readable text.

    Args:
        report: HealthReport to format

    Returns:
        Formatted text string
    """
    lines = [
        "=" * 60,
        "SYSTEM HEALTH REPORT",
        "=" * 60,
        f"Timestamp: {report.timestamp}",
        f"Hostname:  {report.hostname}",
        f"Status:    {report.overall_status.value.upper()}",
        f"Health Score: {report.health_score}/100",
        "-" * 60,
        "METRICS:",
        "-" * 60,
    ]

    for metric in report.metrics:
        status_icon = {
            HealthStatus.HEALTHY: "[OK]",
            HealthStatus.WARNING: "[WARN]",
            HealthStatus.CRITICAL: "[CRIT]",
            HealthStatus.UNKNOWN: "[????]"
        }.get(metric.status, "[????]")

        lines.append(f"  {status_icon} {metric.message}")

    if report.alerts:
        lines.extend([
            "-" * 60,
            "ALERTS:",
            "-" * 60,
        ])
        for alert in report.alerts:
            lines.append(f"  [{alert['level']}] {alert['message']}")

    lines.append("=" * 60)

    return "\n".join(lines)


def format_json_report(report: HealthReport) -> str:
    """
    Format health report as JSON.

    Args:
        report: HealthReport to format

    Returns:
        JSON string
    """
    return json.dumps(report.to_dict(), indent=2)


def format_csv_report(report: HealthReport) -> str:
    """
    Format health report as CSV.

    Args:
        report: HealthReport to format

    Returns:
        CSV string
    """
    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow([
        "timestamp", "hostname", "metric_name", "value", "unit",
        "status", "message"
    ])

    # Data rows
    for metric in report.metrics:
        writer.writerow([
            report.timestamp,
            report.hostname,
            metric.name,
            metric.value,
            metric.unit,
            metric.status.value,
            metric.message
        ])

    return output.getvalue()


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="System Health Monitor - Monitor CPU, memory, disk usage and generate health reports",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                    # Basic health check
  %(prog)s --format json                      # Output as JSON
  %(prog)s --format csv --output report.csv   # Save CSV report
  %(prog)s --continuous --interval 60         # Monitor every 60 seconds
  %(prog)s --check cpu memory                 # Check only CPU and memory
  %(prog)s --cpu-warning 80 --cpu-critical 95 # Custom CPU thresholds

Exit Codes:
  0 - All checks passed (healthy)
  1 - Warning threshold exceeded
  2 - Critical threshold exceeded
  3 - Error occurred
        """
    )

    # Output options
    parser.add_argument(
        "-f", "--format",
        choices=["text", "json", "csv"],
        default="text",
        help="Output format (default: text)"
    )
    parser.add_argument(
        "-o", "--output",
        type=str,
        help="Output file path (default: stdout)"
    )

    # Check selection
    parser.add_argument(
        "-c", "--check",
        nargs="+",
        choices=["cpu", "memory", "disk", "load", "uptime"],
        help="Specific checks to run (default: all)"
    )

    # Threshold options
    threshold_group = parser.add_argument_group("Threshold Options")
    threshold_group.add_argument(
        "--cpu-warning",
        type=float,
        default=70.0,
        help="CPU warning threshold %% (default: 70)"
    )
    threshold_group.add_argument(
        "--cpu-critical",
        type=float,
        default=90.0,
        help="CPU critical threshold %% (default: 90)"
    )
    threshold_group.add_argument(
        "--memory-warning",
        type=float,
        default=70.0,
        help="Memory warning threshold %% (default: 70)"
    )
    threshold_group.add_argument(
        "--memory-critical",
        type=float,
        default=90.0,
        help="Memory critical threshold %% (default: 90)"
    )
    threshold_group.add_argument(
        "--disk-warning",
        type=float,
        default=80.0,
        help="Disk warning threshold %% (default: 80)"
    )
    threshold_group.add_argument(
        "--disk-critical",
        type=float,
        default=95.0,
        help="Disk critical threshold %% (default: 95)"
    )

    # Monitoring options
    monitor_group = parser.add_argument_group("Monitoring Options")
    monitor_group.add_argument(
        "--continuous",
        action="store_true",
        help="Run continuous monitoring"
    )
    monitor_group.add_argument(
        "-i", "--interval",
        type=int,
        default=60,
        help="Monitoring interval in seconds (default: 60)"
    )
    monitor_group.add_argument(
        "-n", "--count",
        type=int,
        help="Number of iterations for continuous mode (default: unlimited)"
    )

    # Logging options
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    parser.add_argument(
        "-q", "--quiet",
        action="store_true",
        help="Suppress non-essential output"
    )

    return parser.parse_args()


def main():
    """Main entry point for the system monitor."""
    args = parse_arguments()

    # Configure logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.ERROR)

    # Build thresholds
    thresholds = Thresholds(
        cpu_warning=args.cpu_warning,
        cpu_critical=args.cpu_critical,
        memory_warning=args.memory_warning,
        memory_critical=args.memory_critical,
        disk_warning=args.disk_warning,
        disk_critical=args.disk_critical
    )

    monitor = SystemMonitor(thresholds=thresholds)

    # Set up signal handler for graceful shutdown
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal, stopping...")
        monitor.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Select formatter
    formatters = {
        "text": format_text_report,
        "json": format_json_report,
        "csv": format_csv_report
    }
    formatter = formatters[args.format]

    iteration = 0
    exit_code = 0

    try:
        while True:
            report = monitor.generate_report(checks=args.check)
            output = formatter(report)

            # Write output
            if args.output:
                mode = 'a' if args.continuous and iteration > 0 else 'w'
                with open(args.output, mode) as f:
                    f.write(output)
                    if args.continuous:
                        f.write("\n")
                if not args.quiet:
                    logger.info(f"Report written to {args.output}")
            else:
                print(output)

            # Determine exit code based on status
            if report.overall_status == HealthStatus.CRITICAL:
                exit_code = 2
            elif report.overall_status == HealthStatus.WARNING:
                exit_code = max(exit_code, 1)

            iteration += 1

            # Check if we should continue
            if not args.continuous:
                break
            if args.count and iteration >= args.count:
                break

            time.sleep(args.interval)

    except Exception as e:
        logger.error(f"Error during monitoring: {e}")
        exit_code = 3

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
