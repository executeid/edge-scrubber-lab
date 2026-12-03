# Cloud-Native SD-Branch: In-Line Security Gateway (K3s vs. KubeEdge)

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.29%20%7C%20v1.32-326ce5.svg?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![K3s](https://img.shields.io/badge/K3s-v1.29%20%2F%20v1.32-orange.svg?logo=rancher&logoColor=white)](https://k3s.io/)
[![KubeEdge](https://img.shields.io/badge/KubeEdge-v1.18.0-3b82f6.svg)](https://kubeedge.io/)
[![Suricata](https://img.shields.io/badge/Suricata-v8.0.8%20IPS-ef4444.svg)](https://suricata.io/)
[![Debian](https://img.shields.io/badge/Debian-12%20Bookworm%20%2F%20Trixie-d70a53.svg?logo=debian&logoColor=white)](https://www.debian.org/)

An enterprise-grade, empirical comparative study of **Cloud-Native Software-Defined Branch (SD-Branch) / Universal CPE (uCPE)** edge computing. This project implements a **Transparent In-Line Security Gateway** running containerized **Suricata IPS** on Linux Netfilter (`NFQUEUE`) to scrub transit traffic in real time between a branch LAN and the WAN/Internet.

The exact same hardware is evaluated across two edge paradigms:
1. **Phase 1: K3s Worker Node** (Single-binary lightweight Kubernetes).
2. **Phase 2: KubeEdge EdgeCore Node** (Cloud-Edge federation with offline SQLite autonomy and QUIC/WebSocket tunnel).

---

## 1. Network Topology & System Architecture

```
                       =================== CLOUD CONTROL PLANE ===================
                       
                                  [ edge-controller: 10.91.128.38 ]
                                    - K3s Server API (:6443)
                                    - KubeEdge CloudCore (:10000, :10002)
                                    - Central SIEM Dashboard (:5000)
                                                    ▲
                                                    │ Outbound-Only WAN Tunnel
                                                    │ Telemetry & Control Plane
                                                    ▼
                       =================== EDGE GATEWAY (uCPE) ===================
                       
                                      [ edge-node (Debian 12) ]
                                    Runs: k3s-agent OR EdgeCore
                         
                         NIC 1 (ens192 / WAN): 10.91.128.39  ───>  NAT Masquerade to WAN
                         NIC 2 (ens224 / LAN): 10.0.0.1/24   <───  Branch Default Gateway
                         
                         [ Netfilter FORWARD Hook ]
                           iptables -I FORWARD -i ens224 -j NFQUEUE --queue-num 0
                                           │
                                           ▼
                         [ Pod: `edge-security-scrubber` (hostNetwork: true) ]
                           ├── Container 1: Suricata IPS (v8.0.8) on NFQUEUE 0
                           │   - Drops SQLi, Log4j, Traversal, Scanners in-line
                           │   - Passes clean transit packets via NF_ACCEPT
                           │   - Writes alerts to local memory (/var/log/suricata/eve.json)
                           │
                           └── Container 2: Telemetry Forwarder Sidecar
                               - Streams JSON alert payloads upstream to :5000
                                                    ▲
                                                    │ Isolated Branch LAN (vSwitch)
                                                    │ Subnet: 10.0.0.0/24
                                                    ▼
                       =================== BRANCH CLIENT TIER ===================
                       
                                      [ edge-client (Debian 12) ]
                         NIC 1 (ens192 / WAN): 10.91.128.41 (Mgmt SSH)
                         NIC 2 (ens224 / LAN): 10.0.0.100/24 (Default via 10.0.0.1)
                         
                         - Benign Transit Load Generator (wrk: 30 conns, 20s)
                         - Exploit Injection Suite (SQLi, Log4j, Traversal, Scanners)
```

---

## 2. Empirical Benchmark & Comparison Matrix

Tested on identical virtualized compute specifications (2–4 vCPU, 4GB RAM per VM) running Debian 12:

| Metric | Phase 1: K3s (`k3s-agent`) | Phase 2: KubeEdge (`edgecore`) | Key Technical Finding |
| :--- | :--- | :--- | :--- |
| **Edge Agent RAM Footprint** | **205.7 MB** | **87.9 MB** | **KubeEdge (-57.2% RAM)**: `edgecore` strips unneeded kubelet plugins and utilizes a local SQLite store. |
| **Suricata IPS Memory** | **58.3 MB** | **57.6 MB** | **Identical**: Same container (`jasonish/suricata:latest`) and rule tree. |
| **Total Host Memory (Idle/Load)**| **626 MB** | **602 MB** | **KubeEdge**: Leaves more host memory available for applications. |
| **Host iptables Overhead** | Heavy (8+ Flannel / Kube-Router chains) | Clean (Direct NFQUEUE + MASQUERADE) | **KubeEdge**: Host networking table is clean without Flannel VXLAN or kube-router iptables bloat. |
| **Transit Throughput (`wrk` 30 conns)**| **232.3 Req/sec** (0.88 MB/s) | **145.8 Req/sec** (0.56 MB/s) | **K3s (+59.3% Throughput)**: K3s containerd socket proxying achieved higher sustained raw transit throughput. |
| **Transit Latency (p50 / p90 / p99)**| **61.8ms / 77.3ms / 232.4ms** | **160.8ms / 187.8ms / 311.5ms** | **K3s**: More consistent latency under concurrent client load. |
| **Exploit Block Rate** | **100.0% (5/5 attacks dropped)** | **100.0% (5/5 dropped)** | **Tie**: Both dropped SQLi, Log4j RCE, Path Traversal, and Scanners in-line before reaching the target. |
| **Cloud Telemetry Ingestion** | Real-time HTTP push to Cloud Dashboard | Real-time HTTP push to Cloud Dashboard | **Tie**: Telemetry sidecar shipped alerts to `10.91.128.38:5000` with sub-second delivery. |
| **WAN Partition Outage Test** | Node marked `NotReady`; **Traffic Kept Flowing** (0 Restarts) | Node marked `NotReady`; **Traffic Kept Flowing** (0 Restarts) | **Tie**: Netfilter NFQUEUE and NAT persisted across both platforms during complete WAN blackout. |
| **Kubernetes Version Coupling** | Loose (Upgrades smoothly to K8s v1.32) | Strict (Requires exact K8s v1.29 compatibility) | **K3s**: KubeEdge v1.18 requires Kubernetes API v1.29 due to Go struct schema serialization in node leases. |

---

## 3. Exploit Injection Verification (100% Block Rate)

Running the automated attack suite (`./scripts/run_attacks.sh`) from `edge-client`:

```bash
==========================================================
 Running Automated Edge IPS Exploit Injection Suite
 Sending traffic from edge-client -> edge-node (10.0.0.1)
==========================================================
[*] Testing: SQLi: UNION SELECT          >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: SQLi: OR 1=1 Auth Bypass   >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Log4j: JNDI LDAP Injection >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Path Traversal: /etc/passwd >> BLOCKED (In-Line Drop, Exit: 28) <<
[*] Testing: Malicious User-Agent: sqlmap>> BLOCKED (In-Line Drop, Exit: 28) <<
==========================================================
 Results: 5 / 5 Attacks Blocked (100.0% Block Rate)
 Check live dashboard at: http://10.91.128.38:5000
==========================================================
```

### Live Cloud Telemetry Feed (`http://10.91.128.38:5000`)
```json
{
  "total": 32,
  "stats": { "sqli": 14, "rce": 4, "traversal": 4, "scanner": 0, "other": 10 },
  "recent": [
    {
      "timestamp": "2026-11-28T10:44:36+0000",
      "src_ip": "10.0.0.100",
      "dest_ip": "202.9.85.18",
      "proto": "TCP",
      "action": "BLOCKED",
      "signature": "EDGE-IPS: SQL Injection Attempt in Transit (UNION SELECT)"
    }
  ]
}
```

---

## 4. Repository Structure

```
.
├── README.md
├── ansible.cfg                        # Default Ansible configuration
├── ansible/
│   ├── inventory.ini                  # Node inventory & NIC/IP variables
│   ├── 01-base-network.yml            # Dual-NIC network, sysctl, kernel modules & packages
│   └── 02-k3s-siem.yml                # K3s server/agent setup, node labeling & SIEM service
├── helm/
│   └── edge-scrubber/
│       ├── Chart.yaml                 # Helm chart metadata
│       ├── values.yaml                # Configurable NICs, controller IP & Suricata rules
│       └── templates/
│           ├── configmap.yaml         # suricata.yaml & custom.rules ConfigMap
│           └── daemonset.yaml         # In-line NFQUEUE Suricata + Telemetry sidecar
├── docs/
│   ├── 01-study-cases.md              # Architectural rationale & 4 enterprise study cases
│   ├── 02-architecture-plan.md        # Network & dual-NIC implementation specification
│   └── 03-evaluation-benchmark.md     # Detailed raw empirical findings & logs
├── manifests/
│   ├── 01-namespace.yaml              # edge-security namespace (manual deployment)
│   ├── 02-suricata-config.yaml        # suricata.yaml + custom transit drop rules
│   ├── 03-scrubber-daemonset.yaml     # DaemonSet manifest (manual K3s)
│   └── 04-scrubber-pod.yaml           # Pod manifest (optimized for KubeEdge edged)
├── scripts/
│   ├── run_benchmark.sh               # Automated wrk load test + RAM monitoring
│   ├── run_attacks.sh                 # Automated exploit injection suite
│   ├── chaos_wan_test.sh              # Simulates WAN failure & measures recovery
│   └── clean_to_kubeedge.sh           # Zero-reimage node reset script (K3s -> KubeEdge)
└── cloud/
    └── alert_collector.py             # Lightweight Python SIEM server & Web Dashboard
```

---

## 5. Quickstart & Reproduction Guide

### Prerequisites
* 3 Debian 12 (Bookworm / Trixie) nodes (baremetal or VM):
  * `edge-controller`: `<IP_CONTROLLER>` (Control Plane & SIEM)
  * `edge-node`: `<NIC_WAN>` (`<IP_EDGE_NODE>`), `<NIC_LAN>` (`10.0.0.1/24` Branch Gateway)
  * `edge-client`: `<NIC_MGMT>` (`<IP_EDGE_CLIENT>`), `<NIC_LAN>` (`10.0.0.100/24`, Gateway `10.0.0.1`)
* A control node (workstation/admin) with SSH key access to all 3 nodes, **Ansible**, and **Helm v3+**.

### Automated Deployment (Recommended: Ansible + Helm)

1. **Prepare Control Node & SSH Access**:
   ```bash
   sudo apt-get update && sudo apt-get install -y ansible curl git
   curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

   ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
   ssh-copy-id root@<IP_CONTROLLER>
   ssh-copy-id root@<IP_EDGE_NODE>
   ssh-copy-id root@<IP_EDGE_CLIENT>
   ```

2. **Configure Inventory (`ansible/inventory.ini`)**:
   Update `<IP_*>`, `<NIC_WAN>`, `<NIC_LAN>`, and `<NIC_MGMT>` to match your environment, then verify connectivity:
   ```bash
   ansible -i ansible/inventory.ini all -m ping
   ```

3. **Provision Base OS, Kernel Modules & Dual-NIC Networking**:
   ```bash
   ansible-playbook -i ansible/inventory.ini ansible/01-base-network.yml
   ```

4. **Deploy K3s Cluster & Central SIEM Collector**:
   ```bash
   ansible-playbook -i ansible/inventory.ini ansible/02-k3s-siem.yml
   kubectl get nodes -o wide
   ```

5. **Deploy Edge Security Scrubber via Helm**:
   ```bash
   helm upgrade --install edge-scrubber ./helm/edge-scrubber \
     --namespace edge-security \
     --create-namespace \
     --set network.wanInterface=<NIC_WAN> \
     --set network.lanInterface=<NIC_LAN> \
     --set telemetry.controllerIp=<IP_CONTROLLER> \
     --set telemetry.controllerPort=5000

   kubectl -n edge-security rollout status daemonset/edge-security-scrubber --timeout=180s
   kubectl -n edge-security get pods -o wide
   ```
   *(To update Suricata rules later, edit `suricata.customRules` in `helm/edge-scrubber/values.yaml` and re-run `helm upgrade`.)*

6. **Verify & Run Tests**:
   ```bash
   kubectl -n edge-security logs -l app=edge-scrubber -c suricata-ips --tail=20
   ssh root@<IP_EDGE_CLIENT> "curl -I -s --connect-timeout 5 http://kebo.pens.ac.id/ | head -n 3"

   CONTROLLER_IP=<IP_CONTROLLER> ./scripts/run_attacks.sh
   ./scripts/run_benchmark.sh
   CONTROLLER_IP=<IP_CONTROLLER> ./scripts/chaos_wan_test.sh
   curl -s http://<IP_CONTROLLER>:5000/api/alerts
   ```

### Transition to Phase 2: KubeEdge
1. **Reset `edge-node`**:
   ```bash
   ./scripts/clean_to_kubeedge.sh
   ```
2. **On `edge-controller`**:
   ```bash
   keadm init --advertise-address=10.91.128.38 --kubeedge-version=v1.18.0 --kube-config=/etc/rancher/k3s/k3s.yaml
   KE_TOKEN=$(keadm gettoken --kube-config=/etc/rancher/k3s/k3s.yaml)
   ```
3. **On `edge-node`**:
   ```bash
   keadm join --cloudcore-ipport=10.91.128.38:10000 --token="${KE_TOKEN}" --kubeedge-version=v1.18.0 --cgroupdriver=systemd --edgenode-name=edge-node
   ```
4. **Deploy Workload**:
   ```bash
   kubectl apply -f manifests/04-scrubber-pod.yaml
   ```

---

## 6. License & Citation

Licensed under the Apache License, Version 2.0. If you use this methodology or testbed for academic research or production infrastructure evaluation, please cite:

```bibtex
@misc{akmal2026cloudnativeedge,
  author = {Akmal and Antigravity},
  title = {Cloud-Native SD-Branch: In-Line Security Gateway Evaluation (K3s vs. KubeEdge)},
  year = {2026},
  publisher = {GitHub},
  howpublished = {\url{https://github.com/execute-id/edge-scrubber-lab}}
}
```
