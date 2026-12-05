#!/bin/bash
# clean_to_kubeedge.sh: Removes K3s agent on edge-node & cleans node object on controller
set -euo pipefail

echo "=========================================================="
echo " Cleaning K3s Agent on edge-node (Prep for KubeEdge)"
echo "=========================================================="

echo "[1] Deleting edge-node from K3s control plane..."
ssh edge-controller "kubectl delete node edge-node --ignore-not-found=true" || true

echo "[2] Uninstalling K3s agent on edge-node..."
ssh edge-node "
  /usr/local/bin/k3s-agent-uninstall.sh || systemctl stop k3s-agent || true
  rm -f /etc/systemd/system/k3s-agent.service
  systemctl daemon-reload
"

echo "[3] Flushing residual CNI / Netfilter rules..."
ssh edge-node "
  iptables -F
  iptables -t nat -F
  iptables -t mangle -F
  iptables -X 2>/dev/null || true
  rm -rf /etc/cni/net.d/* /var/lib/cni/* 2>/dev/null || true
"

echo "[+] edge-node is clean! Run ansible/05-kubeedge.yml or keadm join next."
