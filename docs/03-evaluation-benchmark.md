# Comparative Evaluation Report: K3s vs. KubeEdge
## Transparent In-Line Security Gateway / SD-Branch Lab on Debian 12

---

## 1. Executive Summary

This study conducted a head-to-head empirical evaluation of **K3s** and **KubeEdge** on identical Debian 12 virtualized hardware in a 3-VM dual-NIC network topology:
* **Cloud Plane (`edge-controller`, 10.91.128.38)**: Hosting central Kubernetes API, KubeEdge CloudCore, and Security Telemetry SIEM (`:5000`).
* **Edge Node (`edge-node`, WAN: 10.91.128.39, LAN: 10.0.0.1)**: Dual-NIC gateway executing in-line packet inspection (Suricata IPS via Netfilter `NFQUEUE`) and NAT masquerade.
* **Branch Client (`edge-client`, WAN: 10.91.128.41, LAN: 10.0.0.100)**: Generating benign transit web traffic (`wrk`) and automated exploit attacks (SQLi, Log4j RCE, Path Traversal, Scanners) routed through the edge gateway.

Both platforms successfully executed in-line deep packet inspection, achieved a **100% exploit block rate**, streamed real-time JSON alert telemetry to the central cloud, and survived a complete WAN partition outage without interrupting local transit traffic.

---

## 2. Head-to-Head Benchmark Results

| Metric | Phase 1: K3s Worker (`k3s-agent`) | Phase 2: KubeEdge (`edgecore`) | Winner / Technical Analysis |
| :--- | :--- | :--- | :--- |
| **Agent Memory Footprint (RAM)** | **205.7 MB** | **87.9 MB** | **KubeEdge (-57.2% RAM)**: `edgecore` strips unneeded kubelet plugins and runs a lightweight SQLite-backed metaManager. |
| **Suricata IPS Memory** | **58.3 MB** | **57.6 MB** | **Tie**: Identical container image (`jasonish/suricata:latest`) and rule tree. |
| **Total Host Memory (Idle/Load)**| **626 MB** | **602 MB** | **KubeEdge**: Lower background OS footprint. |
| **Netfilter / iptables Overhead**| Heavy (8+ Flannel / Kube-Router chains) | Minimal (Direct NFQUEUE + MASQUERADE) | **KubeEdge**: KubeEdge leaves host networking clean without Flannel VXLAN or Kube-Router iptables bloat. |
| **Transit Throughput (`wrk` 30 conns)**| **232.3 Req/sec** (0.88 MB/s) | **145.8 Req/sec** (0.56 MB/s) | **K3s (+59.3% Throughput)**: K3s containerd socket proxying and network handling offered higher sustained raw transit throughput. |
| **Latency Distribution (p50 / p90 / p99)**| **61.8ms / 77.3ms / 232.4ms** | **160.8ms / 187.8ms / 311.5ms**| **K3s**: More consistent latency under concurrency. |
| **Exploit Block Rate** | **100.0% (5/5 attacks dropped)** | **100.0% (5/5 attacks dropped)** | **Tie**: Both dropped SQLi, Log4j RCE, Path Traversal, and Scanner tools in-line before reaching the destination. |
| **Telemetry Shipping** | Real-time HTTP push to Cloud Dashboard | Real-time HTTP push to Cloud Dashboard | **Tie**: Telemetry sidecar shipped alerts to `10.91.128.38:5000` with sub-second delivery. |
| **WAN Partition Behavior (45s Outage)**| Node flagged `NotReady`; **Traffic Kept Flowing** (0 Pod Restarts) | Node flagged `NotReady`; **Traffic Kept Flowing** (0 Pod Restarts) | **Tie**: In-line NFQUEUE and NAT persisted across both platforms during full WAN blackout. |
| **Control-Plane Coupling** | Loose (Upgraded smoothly to K8s v1.32) | Strict (Requires exact K8s v1.29 compatibility) | **K3s**: KubeEdge has tight Go struct serialization coupling with Kubernetes API lease schemas. |

---

## 3. Key Architectural Findings

### 1. Memory Efficiency vs. API Coupling Trade-off
* **KubeEdge Advantage:** `edgecore` consumed only **87.9 MB RAM** compared to **205.7 MB RAM** for `k3s-agent`. On memory-constrained edge hardware (e.g. Raspberry Pi or 1GB IoT gateways), KubeEdge preserves significantly more RAM for actual compute workloads.
* **KubeEdge Challenge:** KubeEdge replaces standard kubelet with `edged` and uses custom message serialization over WebSockets. In our tests, pairing KubeEdge v1.18 with K3s v1.37 (Kubernetes 1.32) caused `LeaseResp` unmarshaling failures due to upstream schema changes. Downgrading K3s to v1.29 resolved all issues. K3s, by contrast, upgrades effortlessly because it adheres strictly to standard upstream Kubernetes binaries.

### 2. Networking Cleanliness
* **K3s:** Injects substantial CNI and kube-router iptables chains into the host's `FORWARD`, `INPUT`, and `POSTROUTING` tables. While this enables cluster-internal overlay networking (Flannel), it adds packet traversal overhead for transparent gateway workloads.
* **KubeEdge:** Does not enforce overlay routing by default. The host iptables table remains completely clean, allowing the user's custom `NFQUEUE` rules to sit directly at the top of the chain without interference.

### 3. Volume SubPath Support
* K3s supports standard Kubernetes `volumeMounts[].subPath` on ConfigMaps.
* KubeEdge's `edged` requires mounting ConfigMaps as entire directories (`mountPath: /etc/suricata`) rather than individual file subpaths. Once adjusted, ConfigMap distribution functioned seamlessly.

---

## 4. Test Verification Summary

```
==========================================================
 Running Automated Edge IPS Exploit Injection Suite
 Sending traffic from edge-client -> edge-node (10.0.0.1)
==========================================================
[*] Testing: SQLi: UNION SELECT ... >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: SQLi: OR 1=1 Auth Bypass ... >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Log4j: JNDI LDAP Injection ... >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Path Traversal: /etc/passwd ... >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Malicious User-Agent: sqlmap ... >> BLOCKED (In-Line Drop, Exit: 28) <<

==========================================================
 Results: 5 / 5 Attacks Blocked
 Block Rate: 100.0%
 Live Cloud Dashboard: http://10.91.128.38:5000 (Active)
==========================================================
```

### Script Artifacts Created:
* `/home/execute/edge-scrubber-lab/scripts/run_benchmark.sh` (wrk load generator + RAM monitor)
* `/home/execute/edge-scrubber-lab/scripts/run_attacks.sh` (Exploit injection suite)
* `/home/execute/edge-scrubber-lab/scripts/chaos_wan_test.sh` (WAN partition chaos injector)
* `/home/execute/edge-scrubber-lab/scripts/clean_to_kubeedge.sh` (Zero-reimage node reset script)
* `/home/execute/edge-scrubber-lab/cloud/alert_collector.py` (Cloud telemetry aggregator & web UI)
* `/home/execute/edge-scrubber-lab/manifests/` (01-namespace, 02-suricata-config, 04-scrubber-pod)
