# Edge Computing Research & Project Proposals (K3s vs. KubeEdge)

## 1. Executive Summary & Philosophy

Edge computing is often mistakenly reduced to basic IoT scenarios (e.g., microcontrollers polling temperature sensors over MQTT). In enterprise, industrial, and carrier architectures, **Edge Compute** solves distinct systems and networking challenges:

1. **Bandwidth Reduction & Compute Offloading**: Processing high-throughput raw ingestion streams locally so WAN links and cloud egress budgets are not saturated.
2. **Latency SLAs**: Executing compute-intensive workloads within millisecond latency constraints where cloud round-trip times (RTT) are unacceptable.
3. **Data Sovereignty & Privacy**: Restricting raw, sensitive data (PII, video streams, proprietary telemetry) to the local perimeter while only emitting sanitized, aggregate metadata upstream.
4. **Autonomous Survivability (Partition Tolerance)**: Ensuring critical local compute services continue operating indefinitely during WAN outages, routing failures, or upstream control-plane partitions.

This document details four production-grade Edge Compute study cases and a rigorous comparative benchmarking methodology between **K3s** and **KubeEdge**.

---

## 2. Platform Architectural Comparison

| Dimension | K3s (Lightweight Kubernetes) | KubeEdge (Cloud-Edge Federation) |
| :--- | :--- | :--- |
| **Architectural Model** | Unified single-binary cluster (Control-plane + Workers) or distributed worker agents. | Cloud-edge split architecture (`CloudCore` in cloud, `EdgeCore` on edge nodes). |
| **Control Plane Communication** | Standard Kubernetes API over HTTPS/gRPC. Requires direct bi-directional L3 routing (VPN/WireGuard mesh) for worker nodes. | Single multiplexed outbound TLS tunnel (WebSocket/QUIC) from `EdgeCore` to `CloudCore`. No inbound firewall ports required. |
| **Offline Autonomy** | Worker nodes default to Kubernetes behavior: heartbeats time out $\to$ `NotReady` $\to$ pod eviction after timeout. Standalone single-node clusters remain autonomous. | Native autonomy via local SQLite (`metaManager`). Suppresses pod eviction during WAN partitions; workloads continue uninterrupted. |
| **Tunneling / Multiplexing** | Requires external overlays (Tailscale, flannel-wireguard backend, Kilo, Cilium Mesh). | Built-in `EdgeStream` for proxying `kubectl exec`, `logs`, and metrics scraping through the outbound tunnel. |
| **Edge Agent Footprint** | `k3s agent`: ~150–250 MB RAM, standard containerd/CRI runtime. | `EdgeCore`: ~50–80 MB RAM, lightweight agent replacing kubelet/kube-proxy. |

---

## 3. Selected Study Cases

```
                        +---------------------------------------------+
                        |                 CLOUD TIER                  |
                        |   - Central API / CloudCore / GitOps        |
                        |   - Global Dashboards, Log Aggregation      |
                        |   - Model / Rule Feeds Distribution         |
                        +---------------------------------------------+
                                       ▲               ▲
                                       │ (Metadata     │ (Outbound
                                       │  & Alerts)    │  Tunnel)
                      ================= WAN / CELLULAR =================
                                       │ (Restricted, Intermittent)
                                       ▼               ▼
                        +---------------------------------------------+
                        |              EDGE COMPUTE TIER              |
                        |   - In-Line Ingress & Packet Processing     |
                        |   - Local Hardware Acceleration (CPU/GPU)   |
                        |   - Zero-Cloud Local Autonomous Failover    |
                        +---------------------------------------------+
                                       ▲               ▲
                                       │ (Raw Gbps)    │ (Raw Streams)
                        +--------------+---------------+--------------+
                        |          LOCAL PERIMETER INGESTION          |
                        |  Cameras, Local Network Traffic, Endpoints  |
                        +---------------------------------------------+
```

---

### Case 1: In-Line Traffic Scrubbing & Threat Analysis (Edge IDS / WAF)
*Focus: Network Security, Ingress Traffic Offloading, eBPF / DPI*

#### Problem Statement
Routing all branch or perimeter network traffic back to a centralized cloud WAF or IDS introduces unacceptable latency, costs enormous WAN bandwidth, and centralizes DDoS exposure. The edge node must inspect and filter traffic directly at the boundary.

#### Architecture & Workloads
* **Edge Workload (KubeEdge EdgeCore / K3s)**:
  * Ingress Gateway: Envoy or Nginx terminating TLS at the edge with WAF modules (Coraza / ModSecurity).
  * Deep Packet Inspection: Containerized Suricata or Zeek utilizing `AF_PACKET` or eBPF capturing local wire traffic.
  * Local Cache / Storage: Fast in-memory caching (Redis/Valkey) for local rate-limiting and IP reputation lookups.
  * Local Action: Instant drop/reject of malicious payloads directly at the edge network interface.
* **Cloud Workload**:
  * Central Elastic/ClickHouse/Wazuh indexing security events.
  * Upstream distribution of updated threat intelligence rules (Emerging Threats, OWASP CRS, Sigma rules) via Kubernetes ConfigMaps or GitOps.

#### Edge Compute Metrics
* **Bandwidth Reduction**: Gigabits of wire traffic processed locally $\to$ Kilobytes of lightweight JSON alerts emitted upstream.
* **Latency Overhead**: In-line packet inspection latency added to legitimate local transactions (target: $< 2\text{ ms}$).
* **Survibility**: Continuous firewall/WAF enforcement during WAN disconnection.

---

### Case 2: Edge Media & Stream Processing: Low-Latency Transcoding & Local Breakout
*Focus: High-Throughput Compute, Hardware Acceleration, Micro-CDN*

#### Problem Statement
Transmitting dozens of raw high-bitrate video feeds (1080p60 / 4K H.264/H.265 or WebSockets) from physical facilities to the cloud consumes continuous gigabits of bandwidth. Local viewers experience latency and buffering when consuming streams that traveled to the cloud and back.

#### Architecture & Workloads
* **Edge Workload (KubeEdge EdgeCore / K3s)**:
  * Ingestion & Transcoding: Containerized FFmpeg / GStreamer / Mediasoup workers consuming local RTSP/SRT/WebRTC streams.
  * Hardware Acceleration: GPU/VA-API/NVENC utilization managed through Kubernetes container resource limits.
  * Local Edge CDN: Nginx / Varnish caching HLS/DASH video chunks locally.
  * Local Breakout: Users on the local LAN stream video directly from the edge cache without hitting the WAN backhaul.
* **Cloud Workload**:
  * Stream session orchestration, authorization tokens, and long-term recording archive storage (MinIO/S3).

#### Edge Compute Metrics
* **Egress Bandwidth Savings**: Percentage reduction of WAN uplink utilization (target: $> 90\%$ bandwidth saved for local viewers).
* **End-to-End Latency**: Local live stream latency ($< 500\text{ ms}$) vs Cloud round-trip stream latency ($> 3000\text{ ms}$).
* **Compute Utilization**: Transcoding CPU/GPU throughput per edge node.

---

### Case 3: Distributed Edge AI / Computer Vision Pipeline
*Focus: Inference Optimization, Model Lifecycle Management, Stream Analytics*

#### Problem Statement
Edge AI is a high-throughput systems problem. Ingesting multiple camera feeds over the internet is technically unfeasible. Video must be decoded, batched, and analyzed on-premises, with only extracted structured metadata sent upstream.

#### Architecture & Workloads
* **Edge Workload (KubeEdge EdgeCore / K3s)**:
  * Video Ingestion & Decoding: High-performance frame grabber passing tensors into shared memory.
  * Inference Engine: TensorRT / ONNX Runtime running lightweight detection models (e.g., YOLOv8-nano, ByteTrack).
  * Feature Aggregation: Event filtering logic (detecting specific zones, dwell time, object transitions). Redundant frames are dropped immediately.
  * Upstream Dispatcher: Queued local publisher emitting structured JSON events.
* **Cloud Workload**:
  * Central analytics dashboarding and metric time-series aggregation.
  * Model Registry: Rolling updates of `.onnx` or `.engine` weights deployed to edge nodes via K8s volume mounts.

#### Edge Compute Metrics
* **Ingestion vs Egress Data Ratio**: Raw video stream volume ($\text{GB/hr}$) vs Event metadata volume ($\text{MB/hr}$).
* **Inference Latency & FPS**: Sustained frames-per-second processed under constrained edge resources.
* **Deployment Downtime**: Rolling model swap latency without dropping active stream frames.

---

### Case 4: Data Sovereignty & Heavy Local Preprocessing (Audit / Healthcare / Financial)
*Focus: Compliance, Local Storage Persistence, Data Redaction*

#### Problem Statement
Strict regulatory standards (HIPAA, GDPR, financial PCI) mandate that raw personal identifiers, health records, or sensitive audit logs cannot leave the local network boundary unredacted. Upstream analytics still require derived aggregates.

#### Architecture & Workloads
* **Edge Workload (KubeEdge EdgeCore / K3s)**:
  * Data Ingestion: Local endpoint logs, transactional records, or binary medical imaging (DICOM).
  * Preprocessing Workers: Python / Go / DuckDB containers performing anonymization, tokenization, and regex-based PII scrubbing.
  * Local Persistence: Local Persistent Volumes (HostPath / Longhorn / OpenEBS) retaining raw data within the on-premises boundary.
  * Aggregation Pipeline: Aggregates metrics into time-series buckets before upstream dispatch.
* **Cloud Workload**:
  * Central fleet analytics receiving sanitized datasets only.

#### Edge Compute Metrics
* **Data Privacy Guarantee**: Verification that zero unredacted PII egresses the edge gateway.
* **Local Volume I/O Throughput**: Read/write IOPS and storage latency under continuous local logging.
* **Reconciliation Accuracy**: Integrity of historical rollups synced to cloud after an offline recovery.

---

## 4. Head-to-Head Benchmarking Methodology (K3s vs. KubeEdge)

To turn the chosen study case into an academic or engineering evaluation, set up identical hardware or VM specifications:

```
[ Central Cloud VM ]  <--- (Simulated WAN via tc/netem) --->  [ Edge Node VM ]
  - 4 vCPU, 8 GB RAM                                            - 2 vCPU, 2-4 GB RAM
  - Public IP / CloudCore                                       - Inbound Blocked Firewall
```

### Experiment 1: Control-Plane Overhead & Idle WAN Traffic
* **Measurement**: Monitor network interface traffic on the WAN link when no application workloads are active.
* **Metrics**:
  * Background traffic (KB/s and packet count over 24 hours).
  * Memory footprint of `k3s agent` vs `edgecore`.
  * Open listening ports on the edge host (security surface comparison).

### Experiment 2: Chaos Engineering & Network Partitioning (The Eviction Test)
* **Execution**:
  1. Start the edge compute workload (e.g. WAF, video transcoder, or inference engine).
  2. Inject simulated network degradation using Linux `tc` and `iptables`:
     * Latency: `tc qdisc add dev eth0 root netem delay 250ms 50ms`
     * Packet Drop: `tc qdisc add dev eth0 root netem loss 10%`
     * Complete Blackout: `iptables -A OUTPUT -p tcp --dport 6443 -j DROP` (and KubeEdge CloudCore ports).
  3. Keep the link severed for 30–60 minutes.
* **Metrics**:
  * **Workload Survival**: Did pods continue serving local traffic or did the control plane flag them as `Terminating` / `Evicted`?
  * **Resource Leaks**: SQLite / memory growth on the edge node while storing offline states.
  * **Recovery Storm**: Measure peak CPU and network burst (packets/sec) when the network is restored and state reconciles.

### Experiment 3: Firewall Egress-Only Ingress Traversal
* **Execution**: Block 100% of inbound connections to the edge node (`iptables -P INPUT DROP`).
* **Metrics**:
  * Ability to execute `kubectl logs`, `kubectl exec`, and Prometheus metrics scraping.
  * KubeEdge `EdgeStream` performance vs K3s requiring external VPN/WireGuard overlays.

---

## 5. Recommended Implementation Plan

1. **Phase 1: Environment Provisioning (Automated via Ansible)**
   * Deploy Cloud Control Plane VM (K3s server or KubeEdge CloudCore).
   * Deploy Edge Node VM (K3s agent or KubeEdge EdgeCore).
   * Configure edge host firewall (Inbound DENY, Outbound ALLOW).

2. **Phase 2: Workload Deployment**
   * Package the edge compute workload as standard OCI container images.
   * Write Kubernetes deployment manifests with CPU/Memory requests, node selectors, and local host volume mounts.

3. **Phase 3: Chaos & Telemetry Automation**
   * Script automated test runs (`ad-ctl` / `pytest` style automation) driving load into the edge ingress.
   * Collect node telemetry (Prometheus Node Exporter, cAdvisor) and link bandwidth stats into Grafana.
   * Generate comparative report and performance charts.
