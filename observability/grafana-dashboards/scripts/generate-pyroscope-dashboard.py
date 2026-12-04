#!/usr/bin/env python3
"""
Production Dashboard-as-Code: Continuous Profiling CPU Flamegraph Explorer (Pyroscope)
"""
import json
from pathlib import Path

PROM_DS = {"type": "prometheus", "uid": "prometheus"}
PYRO_DS = {"type": "grafana-pyroscope-datasource", "uid": "pyroscope"}

panels = [
    {
        "id": 1,
        "type": "timeseries",
        "title": "CPU Profile Intensity Over Time (Select spike window to narrow Flamegraph below)",
        "datasource": PYRO_DS,
        "gridPos": {"h": 7, "w": 24, "x": 0, "y": 0},
        "targets": [{
            "datasource": PYRO_DS,
            "labelSelector": '{namespace="$namespace", pod=~"$pod", container=~"$container"}',
            "profileTypeId": "process_cpu:cpu:nanoseconds:cpu:nanoseconds",
            "queryType": "metrics",
            "groupBy": ["pod"],
            "refId": "A",
        }],
        "fieldConfig": {
            "defaults": {
                "unit": "ns",
                "custom": {"drawStyle": "bars", "fillOpacity": 75, "lineWidth": 1, "stacking": {"group": "A", "mode": "normal"}},
            },
            "overrides": [],
        },
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}},
    },
    {
        "id": 2,
        "type": "flamegraph",
        "title": "Interactive eBPF CPU Flamegraph — Call Stack Hotspots",
        "datasource": PYRO_DS,
        "gridPos": {"h": 21, "w": 24, "x": 0, "y": 7},
        "targets": [{
            "datasource": PYRO_DS,
            "labelSelector": '{namespace="$namespace", pod=~"$pod", container=~"$container"}',
            "profileTypeId": "process_cpu:cpu:nanoseconds:cpu:nanoseconds",
            "queryType": "profile",
            "refId": "A",
        }],
    },
]

dashboard = {
    "id": None,
    "uid": "app-ebpf-flamegraph-explorer",
    "title": "Continuous Profiling — eBPF CPU Flamegraph Explorer",
    "tags": ["profiling", "pyroscope", "ebpf", "flamegraph", "dashboard-as-code"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "30s",
    "editable": False,
    "time": {"from": "now-15m", "to": "now"},
    "templating": {
        "list": [
            {
                "name": "namespace",
                "label": "Namespace",
                "type": "query",
                "datasource": PROM_DS,
                "query": {"query": 'label_values(kube_pod_info{namespace=~"iro-lab.*|rmq|observability"}, namespace)', "refId": "StandardVariableQuery"},
                "refresh": 2,
                "sort": 1,
                "includeAll": False,
                "multi": False,
            },
            {
                "name": "pod",
                "label": "Pod",
                "type": "query",
                "datasource": PROM_DS,
                "query": {"query": 'label_values(kube_pod_info{namespace="$namespace"}, pod)', "refId": "StandardVariableQuery"},
                "refresh": 2,
                "sort": 1,
                "includeAll": True,
                "allValue": ".+",
                "multi": True,
            },
            {
                "name": "container",
                "label": "Container",
                "type": "query",
                "datasource": PROM_DS,
                "query": {"query": 'label_values(kube_pod_container_info{namespace="$namespace", pod=~"$pod"}, container)', "refId": "StandardVariableQuery"},
                "refresh": 2,
                "sort": 1,
                "includeAll": True,
                "allValue": ".+",
                "multi": True,
            },
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "04-logs-traces-profiles" / "json" / "ebpf-flamegraph-explorer.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated Flamegraph Explorer -> {out_path} ({out_path.stat().st_size} bytes)")
