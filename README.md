# Cloud-Native SD-Branch: In-Line Security Gateway (K3s vs. KubeEdge)

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.29%20--%20v1.37-326ce5.svg?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![K3s](https://img.shields.io/badge/K3s-v1.37.2%2Bk3s1-orange.svg?logo=rancher&logoColor=white)](https://k3s.io/)
[![KubeEdge](https://img.shields.io/badge/KubeEdge-v1.18.0%20%7C%20v1.23-3b82f6.svg)](https://kubeedge.io/)
[![Elastic%20Stack](https://img.shields.io/badge/Elastic%20Stack-v8.17.4-005571.svg?logo=elastic&logoColor=white)](https://www.elastic.co/)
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
                       
                                  [ edge-controller: <IP_CONTROLLER> ]
                                    - K3s Server API (:6443)
                                    - KubeEdge CloudCore (:10000, :10002)
                                    - EK Stack (No Logstash):
                                      Elasticsearch (:9200 / :30920), Kibana (:5601 / :30561)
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
                           └── Container 2: Filebeat Sidecar (v8.17.4 Suricata Module)
                               - Tails eve.json & ships directly to Elasticsearch (:9200)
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

Baseline K3s vs. KubeEdge comparison tested on virtualized Debian 12 (2–4 vCPU, 4GB RAM per VM; KubeEdge v1.18.0 on K8s v1.29, while KubeEdge v1.23 targets K8s v1.32):

| Metric | Phase 1: K3s (`k3s-agent`) | Phase 2: KubeEdge (`edgecore`) | Key Technical Finding |
| :--- | :--- | :--- | :--- |
| **Edge Agent RAM Footprint** | **205.7 MB** | **87.9 MB** | **KubeEdge (-57.2% RAM)**: `edgecore` strips unneeded kubelet plugins and utilizes a local SQLite store. |
| **Suricata IPS Memory** | **58.3 MB** | **57.6 MB** | **Identical**: Same container (`jasonish/suricata:latest`) and rule tree. |
| **Total Host Memory (Idle/Load)**| **626 MB** | **602 MB** | **KubeEdge**: Leaves more host memory available for applications. |
| **Host iptables Overhead** | Heavy (8+ Flannel / Kube-Router chains) | Clean (Direct NFQUEUE + MASQUERADE) | **KubeEdge**: Host networking table is clean without Flannel VXLAN or kube-router iptables bloat. |
| **Transit Throughput (`wrk` 30 conns)**| **232.3 Req/sec** (0.88 MB/s) | **145.8 Req/sec** (0.56 MB/s) | **K3s (+59.3% Throughput)**: K3s containerd socket proxying achieved higher sustained raw transit throughput. |
| **Transit Latency (p50 / p90 / p99)**| **61.8ms / 77.3ms / 232.4ms** | **160.8ms / 187.8ms / 311.5ms** | **K3s**: More consistent latency under concurrent client load. |
| **Exploit Block Rate** | **100.0% (5/5 attacks dropped)** | **100.0% (5/5 dropped)** | **Tie**: Both dropped SQLi, Log4j RCE, Path Traversal, and Scanners in-line before reaching the target. |
| **Cloud Telemetry Ingestion** | Filebeat Suricata Module → ES (`:9200`) | Filebeat Suricata Module → ES NodePort (`:30920`) | **Tie**: Both ship full `eve.json` (`alert`, `drop`, `http`, `dns`, `tls`) with ECS enrichment to Kibana. |
| **WAN Partition Outage Test** | Node marked `NotReady`; **Traffic Kept Flowing** (0 Restarts) | Node marked `NotReady`; **Traffic Kept Flowing** (0 Restarts) | **Tie**: Netfilter NFQUEUE and NAT persisted across both platforms during complete WAN blackout. |
| **Kubernetes Version Coupling** | Loose (Upgrades smoothly to K8s v1.32) | Strict (Requires exact K8s v1.29 compatibility) | **K3s**: KubeEdge v1.18 requires Kubernetes API v1.29 due to Go struct schema serialization in node leases. |

### Telemetry & SIEM Stack Comparison (Phase 1: K3s vs. Phase 2: KubeEdge with EK Stack)

Measured on virtualized Debian 12 (`edge-controller`: 2 vCPU / 3.5 GiB RAM; `edge-node`: 2 vCPU / 1.5 GiB RAM; `Elastic Stack v8.17.4` without Logstash):

| Metric | Phase 1: K3s (`k3s-agent`) + EK Stack | Phase 2: KubeEdge (`v1.18.0`) + EK Stack | Key Technical Finding |
| :--- | :--- | :--- | :--- |
| **Controller Stack Pods RAM** | **1,712 MiB** (`ES: 1043Mi`, `Kibana: 669Mi`) | **1,712 MiB** (`ES` + `Kibana`) | **Tie**: Direct Filebeat → Elasticsearch Ingest Pipeline avoids Logstash JVM overhead. |
| **Controller Total System RAM** | **2.6 GiB** used / 3.3 GiB (`659 MiB` avail) | **2.6 GiB** used / 3.3 GiB | Fits comfortably within 3.5 GiB controller VM. |
| **Edge Agent RAM** | `k3s-agent`: **311.6 MB** | `edgecore`: **88.8 MB** | **KubeEdge (-71.5% Agent RAM)** leaves more headroom on edge uCPE. |
| **Suricata + Filebeat RAM** | `suricata`: 49.4 MB, `filebeat`: 116.5 MB | `suricata`: 49.5 MB, `filebeat`: 122.1 MB | **Identical**: Same IPS & Filebeat Suricata module sidecar. |
| **Edge Gateway Total System RAM** | **658 MiB** used / 1.3 GiB | **504 MiB** used / 1.3 GiB (`825 MiB` avail) | **KubeEdge**: Lower overall memory footprint on `edge-node`. |
| **Transit Throughput (`wrk` 30 conns)** | **213.01 Req/sec** (`821.48 KB/s`) | **193.45 Req/sec** (`746.04 KB/s`) | **K3s (+10.1% Throughput)** under sustained concurrency. |
| **Transit Latency (p50 / p90 / p99)** | **77.0ms / 87.8ms / 322.9ms** | **82.2ms / 123.4ms / 173.3ms** | Comparable median latency; Filebeat ships asynchronously with zero NFQUEUE blocking. |
| **ECS Enrichment & Kibana Dashboards** | Yes (via Cluster DNS `:9200`) | Yes (via ES NodePort `:30920`) | Full `eve.json` indexed into `.ds-filebeat-*` with GeoIP, ASN & `[Filebeat Suricata]` dashboards. |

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
 Check live dashboard at: http://<IP_CONTROLLER>:5601
==========================================================
```

### Live Cloud Telemetry Feed (Elasticsearch `.ds-filebeat-*` / Kibana `:5601`)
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
│   ├── 02-k3s-siem.yml                # K3s server/agent setup & node labeling
│   ├── 03-ek-stack.yml                # Controller kernel tuning (vm.max_map_count) for Elasticsearch
│   ├── 04-clean-to-kubeedge.yml       # Transition clean: K3s agent & residual CNI/iptables on gateway
│   ├── 05-kubeedge.yml                # Install containerd, CNI, keadm & join EdgeCore to CloudCore
│   ├── clean-k3s.yml                  # Total clean: uninstall K3s server & agent
│   └── clean-kubeedge.yml             # Total clean: reset EdgeCore & CloudCore
├── helm/
│   ├── ek-stack/
│   │   ├── Chart.yaml                 # Single-node EK Stack Helm chart (no Logstash)
│   │   ├── values.yaml                # Tuned JVM/Node heap sizes & NodePorts
│   │   └── templates/
│   │       ├── elasticsearch.yaml     # Elasticsearch 8.17.4 Deployment, PVC & Service
│   │       ├── kibana.yaml            # Kibana 8.17.4 Deployment & Service (:5601 / :30561)
│   │       └── filebeat-setup-job.yaml# Loads Suricata ingest pipelines & Kibana dashboards
│   └── edge-scrubber/
│       ├── Chart.yaml                 # Helm chart metadata
│       ├── values.yaml                # Configurable NICs, controller IP & Suricata rules
│       └── templates/
│           ├── configmap.yaml         # suricata.yaml, custom.rules & filebeat.yml ConfigMaps
│           ├── daemonset.yaml         # In-line NFQUEUE Suricata + Filebeat (K3s mode)
│           └── pod.yaml               # Standalone Pod without subPath (KubeEdge mode)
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

4. **Deploy K3s Cluster**:
   ```bash
   ansible-playbook -i ansible/inventory.ini ansible/02-k3s-siem.yml
   kubectl get nodes -o wide
   ```

5. **Deploy EK Stack (Elasticsearch + Kibana, No Logstash) on `edge-controller`**:
   ```bash
   ansible-playbook -i ansible/inventory.ini ansible/03-ek-stack.yml

   helm upgrade --install ek-stack ./helm/ek-stack \
     --namespace logging \
     --create-namespace

   kubectl -n logging rollout status deployment/elasticsearch --timeout=240s
   kubectl -n logging rollout status deployment/kibana --timeout=240s
   kubectl -n logging wait --for=condition=complete job/filebeat-suricata-setup --timeout=240s
   ```

6. **Deploy Edge Security Scrubber + Filebeat Sidecar via Helm**:
   ```bash
   helm upgrade --install edge-scrubber ./helm/edge-scrubber \
     --namespace edge-security \
     --create-namespace \
     --set network.wanInterface=<NIC_WAN> \
     --set network.lanInterface=<NIC_LAN>

   kubectl -n edge-security rollout status daemonset/edge-security-scrubber --timeout=180s
   kubectl -n edge-security get pods -o wide
   ```
   *(To update Suricata rules later, edit `suricata.customRules` in `helm/edge-scrubber/values.yaml` and re-run `helm upgrade`.)*

7. **Verify & Run Tests**:
   ```bash
   kubectl -n edge-security logs -l app=edge-scrubber -c suricata-ips --tail=20
   ssh root@<IP_EDGE_CLIENT> "curl -I -s --connect-timeout 5 http://kebo.pens.ac.id/ | head -n 3"

   CONTROLLER_IP=<IP_CONTROLLER> ./scripts/run_attacks.sh
   ./scripts/run_benchmark.sh
   CONTROLLER_IP=<IP_CONTROLLER> ./scripts/chaos_wan_test.sh

   # Verify Elasticsearch indices & Kibana UI (http://<IP_CONTROLLER>:5601)
   curl -s "http://<IP_CONTROLLER>:30920/_cat/indices/filebeat-*?v"
   ```

### Transition to Phase 2: KubeEdge
*(Compatibility Note: `KubeEdge v1.18.0` requires K3s/K8s `v1.29`, e.g., `INSTALL_K3S_VERSION=v1.29.15+k3s1` on `edge-controller`; for newer K8s `v1.32+`, use `KubeEdge v1.23+`.)*

1. **Clean K3s Agent & Residual CNI/iptables (`edge-node`)**:
   ```bash
   helm uninstall edge-scrubber -n edge-security || true
   ansible-playbook -i ansible/inventory.ini ansible/04-clean-to-kubeedge.yml
   # Or manually: ./scripts/clean_to_kubeedge.sh
   ```

2. **Setup `containerd`, CNI, CloudCore & EdgeCore**:
   ```bash
   ansible-playbook -i ansible/inventory.ini ansible/05-kubeedge.yml
   kubectl get nodes -o wide
   ```

3. **Deploy Edge Security Scrubber + Filebeat for KubeEdge via Helm**:
   *(Uses `mode=kubeedge` to deploy a standalone Pod without `subPath` and points Filebeat to Elasticsearch NodePort `:30920`.)*
   ```bash
   helm upgrade --install edge-scrubber ./helm/edge-scrubber \
     --namespace edge-security \
     --create-namespace \
     --set mode=kubeedge \
     --set network.wanInterface=<NIC_WAN> \
     --set network.lanInterface=<NIC_LAN> \
     --set filebeat.elasticsearchHost=http://<IP_CONTROLLER>:30920

   kubectl -n edge-security wait --for=condition=Ready pod/edge-security-scrubber-pod --timeout=240s
   kubectl -n edge-security get pods -o wide
   ```

### Full Cleanup (Reset Total)
* **Clean Total KubeEdge (CloudCore + EdgeCore):**
  ```bash
  ansible-playbook -i ansible/inventory.ini ansible/clean-kubeedge.yml
  ```
* **Clean Total K3s (Server + Agent):**
  ```bash
  ansible-playbook -i ansible/inventory.ini ansible/clean-k3s.yml
  ```

---

## 6. License

Licensed under the [Apache License, Version 2.0](LICENSE).
