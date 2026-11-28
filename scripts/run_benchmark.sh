#!/bin/bash
# run_benchmark.sh: Executes benign load and records metrics
set -euo pipefail

TARGET_URL="http://kebo.pens.ac.id/"
DURATION="20s"
THREADS="4"
CONNECTIONS="30"

echo "=========================================================="
echo " Starting In-Line Transit Load Benchmark (wrk)"
echo " Target: ${TARGET_URL} via Edge Gateway (10.0.0.1)"
echo " Duration: ${DURATION}, Connections: ${CONNECTIONS}"
echo "=========================================================="

# Run wrk from edge-client
ssh edge-client "wrk -t${THREADS} -c${CONNECTIONS} -d${DURATION} --latency ${TARGET_URL}"

echo ""
echo "=== Edge Node Resource Footprint during / post benchmark ==="
ssh edge-node "
  echo -n 'Active Edge Agent RAM: '
  ps aux | grep -E '[k]3s agent|[e]dgecore' | awk '{print \$6/1024 \" MB (\" \$11 \")\"}' || echo 'N/A'
  echo -n 'Suricata RAM: '
  ps aux | grep '[s]uricata -q' | awk '{print \$6/1024 \" MB\"}' || echo 'N/A'
  echo -n 'System Memory: '
  free -h | grep Mem | awk '{print \$3 \" used / \" \$2 \" total\"}'
"
