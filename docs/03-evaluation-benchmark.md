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
* `scripts/run_benchmark.sh` (wrk load generator + RAM monitor)
* `scripts/run_attacks.sh` (Exploit injection suite)
* `scripts/chaos_wan_test.sh` (WAN partition chaos injector)
* `scripts/clean_to_kubeedge.sh` (Zero-reimage node reset script)
* `cloud/alert_collector.py` (Cloud telemetry aggregator & web UI)
* `manifests/` (01-namespace, 02-suricata-config, 04-scrubber-pod)


---

## 5. Telemetry & SIEM Stack Evaluation (Python SIEM vs. Full ELK vs. EK Stack on K3s & KubeEdge)

Evaluated on virtualized Debian 12 (`edge-controller`: 2 vCPU / 3.5 GiB RAM; `edge-node`: 2 vCPU / 1.5 GiB RAM; `Elastic Stack v8.17.4`):

| Metric | K3s + Python SIEM | K3s + Full ELK (with Logstash) | K3s + EK Stack (No Logstash) | KubeEdge (`v1.18.0`) + EK Stack |
| :--- | :--- | :--- | :--- | :--- |
| **Controller Stack Pods RAM** | **~14 MB** | **2,037 MiB** (`ES: 987Mi`, `LS: 569Mi`, `Kibana: 481Mi`) | **1,712 MiB** (`ES: 1043Mi`, `Kibana: 669Mi`) | **1,712 MiB** (`ES` + `Kibana`) |
| **Controller Total System RAM** | **990 MB** / 1.5 GiB | **3.0 GiB** / 3.3 GiB (`265 MiB` avail) | **2.6 GiB** / 3.3 GiB (`659 MiB` avail) | **2.6 GiB** / 3.3 GiB |
| **Edge Agent + Suricata + Shipper** | `k3s`: 200.6 MB, `suricata`: 51.2 MB, `curl`: ~5 MB | `k3s`: 184.6 MB, `suricata`: 52.8 MB, `filebeat`: 142.4 MB | `k3s`: 311.6 MB, `suricata`: 49.4 MB, `filebeat`: 116.5 MB | **`edgecore`: 88.8 MB**, `suricata`: 49.5 MB, `filebeat`: 122.1 MB |
| **Edge Gateway System RAM** | **472 MiB** / 1.3 GiB | **539 MiB** / 1.3 GiB | **658 MiB** / 1.3 GiB | **504 MiB** / 1.3 GiB (`825 MiB` avail) |
| **Transit Throughput (`wrk` 30 conns)** | **162.05 Req/sec** | **212.85 Req/sec** | **213.01 Req/sec** (`821.48 KB/s`) | **193.45 Req/sec** (`746.04 KB/s`) |
| **Transit Latency (p50 / p90 / p99)** | **115.4ms / 204.2ms / 286.2ms** | **76.4ms / 86.0ms / 198.4ms** | **77.0ms / 87.8ms / 322.9ms** | **82.2ms / 123.4ms / 173.3ms** |
| **Exploit Block Rate** | **100.0% (5/5)** | **100.0% (5/5)** | **100.0% (5/5)** | **100.0% (5/5)** |
| **WAN Partition Outage Test** | Survived | Survived | Survived | **Survived** (`NotReady`, traffic & IPS active) |

### Key Takeaways from EK Stack & KubeEdge Phase 2 Testing
1. **Removing Logstash Saves ~569 MiB on Controller:** Pointing Filebeat (`suricata` module) directly to Elasticsearch preserves full **ECS enrichment** (GeoIP, ASN, `network.community_id`) via Elasticsearch Ingest Pipelines while keeping `edge-controller` under 2.6 GiB used.
2. **KubeEdge + EK Stack Compatibility:** Because `edgecore` runs with `hostNetwork: true` and does not use K3s Cluster DNS, Filebeat targets Elasticsearch via NodePort (`http://<IP_CONTROLLER>:30920`) and mounts ConfigMaps as directories without `subPath`.
3. **KubeEdge Control-Plane Coupling:** `KubeEdge v1.18.0` requires K3s/K8s `v1.29` (verified on `v1.29.15+k3s1`), whereas `KubeEdge v1.23.1` targets `v1.32` and hits `LeaseResp` serialization errors against newer `v1.37` K3s API servers.
