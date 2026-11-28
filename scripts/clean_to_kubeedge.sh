#!/bin/bash
# clean_to_kubeedge.sh: Prepares edge-node for KubeEdge Phase 2
set -euo pipefail

echo "=========================================================="
echo " Transitioning edge-node from K3s to KubeEdge"
echo "=========================================================="

echo "[1] Uninstalling K3s agent on edge-node..."
ssh edge-node "
  /usr/local/bin/k3s-agent-uninstall.sh || systemctl stop k3s-agent || true
  rm -f /etc/systemd/system/k3s-agent.service
  systemctl daemon-reload
"

echo "[2] Flushing residual CNI / Netfilter rules..."
ssh edge-node "
  iptables -F
  iptables -t nat -F
  iptables -t mangle -F
  iptables -X 2>/dev/null || true
  rm -rf /etc/cni/net.d/* /var/lib/cni/* 2>/dev/null || true
"

echo "[3] Restarting containerd..."
ssh edge-node "
  systemctl restart containerd
  systemctl is-active containerd
"

echo "[+] edge-node is clean and ready for KubeEdge 'keadm join'!"
