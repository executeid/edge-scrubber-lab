#!/usr/bin/env python3
import json
import time
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

ALERTS_FILE = "/var/log/edge-alerts.jsonl"
recent_alerts = []
MAX_ALERTS = 200

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cloud-Native SD-Branch: Edge Threat Dashboard</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        body { background: #0f172a; color: #f8fafc; padding: 24px; }
        .container { max-width: 1200px; margin: 0 auto; }
        header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; padding-bottom: 16px; border-bottom: 1px solid #1e293b; }
        h1 { font-size: 24px; font-weight: 700; color: #38bdf8; }
        .badge { background: #0284c7; color: white; padding: 4px 12px; border-radius: 9999px; font-size: 13px; font-weight: 600; }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }
        .card { background: #1e293b; border-radius: 8px; padding: 18px; border: 1px solid #334155; }
        .card-title { font-size: 13px; color: #94a3b8; text-transform: uppercase; font-weight: 600; margin-bottom: 8px; }
        .card-value { font-size: 28px; font-weight: 700; color: #f8fafc; }
        .card-value.danger { color: #f43f5e; }
        .card-value.success { color: #10b981; }
        table { width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 8px; overflow: hidden; border: 1px solid #334155; }
        th, td { padding: 12px 16px; text-align: left; font-size: 14px; }
        th { background: #0f172a; color: #94a3b8; font-weight: 600; border-bottom: 1px solid #334155; }
        tr:not(:last-child) td { border-bottom: 1px solid #293548; }
        .tag-drop { background: #be123c; color: white; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 11px; }
        .tag-alert { background: #d97706; color: white; padding: 3px 8px; border-radius: 4px; font-weight: 700; font-size: 11px; }
        .mono { font-family: monospace; font-size: 13px; }
        .refresh-notice { font-size: 12px; color: #64748b; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>SD-Branch Edge Security Telemetry</h1>
                <p style="color: #64748b; font-size: 14px; margin-top: 4px;">Real-time Transit Threat Scrubbing on edge-node</p>
            </div>
            <div>
                <span class="badge" id="node-status">Edge Gateway: Active</span>
            </div>
        </header>

        <div class="stats-grid">
            <div class="card">
                <div class="card-title">Total Intercepted Attacks</div>
                <div class="card-value danger" id="total-attacks">0</div>
            </div>
            <div class="card">
                <div class="card-title">SQL Injection Drops</div>
                <div class="card-value" id="sqli-count">0</div>
            </div>
            <div class="card">
                <div class="card-title">Log4j / RCE Drops</div>
                <div class="card-value" id="rce-count">0</div>
            </div>
            <div class="card">
                <div class="card-title">Traversal / Scanner Drops</div>
                <div class="card-value" id="other-count">0</div>
            </div>
        </div>

        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <h2 style="font-size: 18px;">Live In-Line Interception Feed</h2>
            <span class="refresh-notice">Auto-refreshes every 2s</span>
        </div>

        <table>
            <thead>
                <tr>
                    <th>Timestamp</th>
                    <th>Source (Branch Client)</th>
                    <th>Destination</th>
                    <th>Protocol</th>
                    <th>Action</th>
                    <th>Detected Threat Message</th>
                </tr>
            </thead>
            <tbody id="alerts-table">
                <tr><td colspan="6" style="text-align: center; color: #64748b; padding: 24px;">Waiting for edge security telemetry...</td></tr>
            </tbody>
        </table>
    </div>

    <script>
        async function fetchAlerts() {
            try {
                const res = await fetch('/api/alerts');
                const data = await res.json();
                
                document.getElementById('total-attacks').textContent = data.total;
                document.getElementById('sqli-count').textContent = data.stats.sqli || 0;
                document.getElementById('rce-count').textContent = data.stats.rce || 0;
                document.getElementById('other-count').textContent = (data.stats.traversal || 0) + (data.stats.scanner || 0) + (data.stats.other || 0);

                const tbody = document.getElementById('alerts-table');
                if (data.alerts.length === 0) {
                    tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: #64748b; padding: 24px;">No alerts recorded yet.</td></tr>';
                    return;
                }

                tbody.innerHTML = data.alerts.slice(-30).reverse().map(a => `
                    <tr>
                        <td class="mono" style="color: #94a3b8;">${a.timestamp || '-'}</td>
                        <td class="mono" style="color: #38bdf8;">${a.src_ip}:${a.src_port || ''}</td>
                        <td class="mono">${a.dest_ip}:${a.dest_port || ''}</td>
                        <td class="mono">${a.proto || 'TCP'}</td>
                        <td><span class="${a.action === 'BLOCKED' ? 'tag-drop' : 'tag-alert'}">${a.action || 'BLOCKED'}</span></td>
                        <td style="font-weight: 500;">${a.signature || 'Threat Detected'}</td>
                    </tr>
                `).join('');
            } catch (err) {
                console.error("Failed to fetch alerts:", err);
            }
        }

        setInterval(fetchAlerts, 2000);
        fetchAlerts();
    </script>
</body>
</html>
"""

class AlertHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/" or parsed.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_TEMPLATE.encode())
        elif parsed.path == "/api/alerts":
            stats = {"sqli": 0, "rce": 0, "traversal": 0, "scanner": 0, "other": 0}
            for a in recent_alerts:
                sig = a.get("signature", "").lower()
                if "sql" in sig:
                    stats["sqli"] += 1
                elif "log4j" in sig or "rce" in sig:
                    stats["rce"] += 1
                elif "traversal" in sig or "passwd" in sig:
                    stats["traversal"] += 1
                elif "scanner" in sig or "sqlmap" in sig:
                    stats["scanner"] += 1
                else:
                    stats["other"] += 1

            data = {
                "total": len(recent_alerts),
                "stats": stats,
                "alerts": recent_alerts
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/alert":
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            try:
                raw_event = json.loads(body.decode('utf-8'))
                alert_info = raw_event.get("alert", {})
                
                clean_alert = {
                    "timestamp": raw_event.get("timestamp", time.strftime("%Y-%m-%dT%H:%M:%S")),
                    "src_ip": raw_event.get("src_ip", "unknown"),
                    "src_port": raw_event.get("src_port", ""),
                    "dest_ip": raw_event.get("dest_ip", "unknown"),
                    "dest_port": raw_event.get("dest_port", ""),
                    "proto": raw_event.get("proto", "TCP"),
                    "action": "BLOCKED" if alert_info.get("action") == "blocked" or "drop" in alert_info.get("action", "").lower() else "ALERT",
                    "signature": alert_info.get("signature", "Threat Signature Triggered")
                }
                
                recent_alerts.append(clean_alert)
                if len(recent_alerts) > MAX_ALERTS:
                    recent_alerts.pop(0)

                with open(ALERTS_FILE, "a") as f:
                    f.write(json.dumps(clean_alert) + "\n")

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            except Exception as e:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(f'{{"error":"{str(e)}"}}'.encode())
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Suppress noisy HTTP request logging
        return

def run():
    os.makedirs(os.path.dirname(ALERTS_FILE), exist_ok=True)
    server_address = ('0.0.0.0', 5000)
    httpd = HTTPServer(server_address, AlertHandler)
    print("Alert Collector listening on http://0.0.0.0:5000 ...")
    httpd.serve_forever()

if __name__ == "__main__":
    run()
