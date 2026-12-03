#!/bin/bash
# chaos_wan_test.sh: Tests offline survivability during WAN partition
set -euo pipefail

CONTROLLER_IP="${CONTROLLER_IP:-10.91.128.38}"

echo "=========================================================="
echo " Phase 1: WAN Partition Chaos Test"
echo " Blocking traffic to edge-controller (${CONTROLLER_IP})"
echo "=========================================================="

echo "[1] Initial Node status on Controller:"
ssh edge-controller "kubectl get nodes edge-node -o wide"

echo ""
echo "[2] Simulating WAN Link Outage on edge-node..."
ssh edge-node "iptables -I OUTPUT -d ${CONTROLLER_IP} -j DROP"

echo "[3] Waiting 45 seconds for Kubernetes node-monitor-grace-period to trigger NotReady..."
sleep 45

echo "[4] Checking Node status on Controller during partition:"
ssh edge-controller "kubectl get nodes edge-node" || true

echo ""
echo "[5] Testing transit traffic while edge node is offline/partitioned from cloud:"
ssh edge-client "curl -I -s --connect-timeout 3 http://kebo.pens.ac.id/ | head -n 1"

echo "[6] Testing exploit blocking while edge node is offline:"
ssh edge-client "curl --connect-timeout 2 -m 3 -v 'http://kebo.pens.ac.id/?id=1%20UNION%20SELECT%201' 2>&1" | grep -qE "timed out|Operation timed out" && echo "IPS is STILL ACTIVE and dropping attacks offline!"

echo ""
echo "[7] Restoring WAN connection..."
ssh edge-node "iptables -D OUTPUT -d ${CONTROLLER_IP} -j DROP"

echo "[8] Waiting for node to reconcile..."
sleep 10
ssh edge-controller "kubectl get nodes edge-node"
echo "WAN Partition test complete!"
