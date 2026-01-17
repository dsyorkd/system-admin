---
description: Diagnose network issues (ping, DNS, ports, traceroute, interfaces)
---

# Network Diagnostics Command

Diagnose network issues using the `network_diagnostics.py` tool.

## How This Command Works

This command orchestrates the `system-admin` skill's network diagnostics tool.

**Architecture**:
- The **tool** runs network tests and returns structured results
- You **read the tool's output** to understand network status
- You **DO NOT** run ping/dig/nc directly - let the tool handle it

## Workflow

1. **Parse user request or $ARGUMENTS**:
   - Test type: ping, dns, port-check, traceroute, check-all, interfaces
   - Target host/IP
   - Options: port number, count, timeout

2. **Invoke the network_diagnostics.py tool**:
   ```bash
   python3 ./skills/system-admin/scripts/network_diagnostics.py <test> [target] [OPTIONS]
   ```

3. **Read the output** and report findings

## Examples

**Ping a host**:
```
User: /network-diagnostics ping 8.8.8.8

Run: python3 ./skills/system-admin/scripts/network_diagnostics.py ping 8.8.8.8
Report latency and packet loss
```

**Check DNS resolution**:
```
User: /network-diagnostics dns example.com

Run: python3 ./skills/system-admin/scripts/network_diagnostics.py dns example.com
Report resolved IPs and DNS server used
```

**Test port connectivity**:
```
User: /network-diagnostics port-check example.com 443

Run: python3 ./skills/system-admin/scripts/network_diagnostics.py port-check example.com 443
Report if port is open/closed
```

**Full network report**:
```
User: /network-diagnostics check-all

Run: python3 ./skills/system-admin/scripts/network_diagnostics.py check-all
Report connectivity, DNS, default gateway, interfaces
```

**Show interfaces**:
```
User: /network-diagnostics interfaces

Run: python3 ./skills/system-admin/scripts/network_diagnostics.py interfaces
List network interfaces with IPs and status
```

## Supported Tests

- `ping` - Test ICMP connectivity
- `dns` - Test DNS resolution
- `port-check` - Test TCP port connectivity
- `traceroute` - Trace route to host
- `check-all` - Comprehensive network check
- `interfaces` - List network interfaces

## Important Reminders

- `check-all` is best for initial troubleshooting
- Use `port-check` to verify service reachability
- Some tests may require root for raw sockets
