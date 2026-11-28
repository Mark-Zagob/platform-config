#!/usr/bin/env python3
"""
Production Dashboard-as-Code Generator for SeaweedFS 4.55 (Grafana 13 Schema)
"""
import json
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
PANEL_ID = 0

def next_id() -> int:
    global PANEL_ID
    PANEL_ID += 1
    return PANEL_ID

def target(expr: str, legend: str, idx: int = 0) -> dict:
    return {
        "datasource": DS,
        "editorMode": "code",
        "expr": expr,
        "legendFormat": legend,
        "range": True,
        "refId": chr(65 + idx),
    }

def row_panel(title: str, y: int) -> dict:
    return {
        "id": next_id(),
        "type": "row",
        "title": title,
        "collapsed": False,
        "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
        "panels": [],
    }

def stat_panel(title: str, expr: str, x: int, y: int, w: int = 4, h: int = 4,
               unit: str = "short", thresholds: list = None, panel_type: str = "stat") -> dict:
    steps = thresholds or [{"color": "green", "value": None}]
    return {
        "id": next_id(),
        "type": panel_type,
        "title": title,
        "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [target(expr, "")],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "thresholds": {"mode": "absolute", "steps": steps},
            },
            "overrides": [],
        },
        "options": {
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "colorMode": "background" if panel_type == "stat" else "value",
            "graphMode": "none",
        },
    }

def timeseries_panel(title: str, queries: list, x: int, y: int, w: int = 8, h: int = 8,
                     unit: str = "short") -> dict:
    return {
        "id": next_id(),
        "type": "timeseries",
        "title": title,
        "datasource": DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [target(q[0], q[1], i) for i, q in enumerate(queries)],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "custom": {
                    "drawStyle": "line",
                    "lineWidth": 2,
                    "fillOpacity": 12,
                    "showPoints": "never",
                },
            },
            "overrides": [],
        },
        "options": {
            "legend": {"calcs": ["mean", "max"], "displayMode": "table", "placement": "bottom"},
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
    }

panels = [
    # === ROW 1: CLUSTER QUORUM & HEALTH ===
    row_panel("1. Cluster Quorum & Storage Health", y=0),
    stat_panel(
        "Active Pods (Master/Vol/Filer)",
        'count(SeaweedFS_build_info{namespace="$namespace"})',
        x=0, y=1,
        thresholds=[{"color": "red", "value": None}, {"color": "yellow", "value": 6}, {"color": "green", "value": 8}],
    ),
    stat_panel(
        "Master Raft Leader",
        'sum(SeaweedFS_master_is_leader{namespace="$namespace"})',
        x=4, y=1,
        thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}, {"color": "red", "value": 2}],
    ),
    stat_panel(
        "Under-Replicated Volumes",
        'sum(SeaweedFS_master_under_replicated_volumes{namespace="$namespace"}) or vector(0)',
        x=8, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}],
    ),
    stat_panel(
        "Read-Only Volumes",
        'sum(SeaweedFS_volumeServer_read_only_volumes{namespace="$namespace"}) or vector(0)',
        x=12, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 1}],
    ),
    stat_panel(
        "Disk / IO Quarantine Errors",
        '(sum(SeaweedFS_volumeServer_disk_error_status{namespace="$namespace"}) or vector(0)) + (sum(SeaweedFS_volumeServer_io_quarantine{namespace="$namespace"}) or vector(0))',
        x=16, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
    ),
    stat_panel(
        "Volume Slot Utilization",
        'sum(SeaweedFS_volumeServer_volumes{namespace="$namespace"}) / clamp_min(sum(SeaweedFS_volumeServer_max_volumes{namespace="$namespace"}), 1) * 100',
        x=20, y=1, unit="percent", panel_type="gauge",
        thresholds=[{"color": "green", "value": None}, {"color": "yellow", "value": 75}, {"color": "red", "value": 90}],
    ),

    # === ROW 2: VOLUME SERVERS ===
    row_panel("2. Volume Servers — Capacity, Throughput & Disk I/O", y=5),
    timeseries_panel(
        "Used Disk Data Size per Volume Pod",
        [('sum by (pod) (SeaweedFS_volumeServer_total_disk_size{namespace="$namespace"})', "{{pod}}")],
        x=0, y=6, w=8, h=8, unit="bytes",
    ),
    timeseries_panel(
        "Allocated Volumes vs Max Slots per Pod",
        [
            ('sum by (pod) (SeaweedFS_volumeServer_volumes{namespace="$namespace"})', "{{pod}} (used)"),
            ('sum by (pod) (SeaweedFS_volumeServer_max_volumes{namespace="$namespace"})', "{{pod}} (max)"),
        ],
        x=8, y=6, w=8, h=8, unit="short",
    ),
    timeseries_panel(
        "Volume Server Request Latency (P95)",
        [('histogram_quantile(0.95, sum by (le, pod) (rate(SeaweedFS_volumeServer_request_seconds_bucket{namespace="$namespace"}[$__rate_interval])))', "{{pod}} P95")],
        x=16, y=6, w=8, h=8, unit="s",
    ),
    timeseries_panel(
        "Volume Server Request Rate (RPS)",
        [('sum by (pod) (rate(SeaweedFS_volumeServer_request_total{namespace="$namespace"}[$__rate_interval]))', "{{pod}}")],
        x=0, y=14, w=12, h=7, unit="reqps",
    ),
    timeseries_panel(
        "Storage I/O & File Read/Write Failures (5m window)",
        [
            ('sum by (pod) (increase(SeaweedFS_volumeServer_storage_io_error_total{namespace="$namespace"}[5m]))', "{{pod}} IO err"),
            ('sum by (pod) (increase(SeaweedFS_volumeServer_file_read_failures{namespace="$namespace"}[5m]) + increase(SeaweedFS_volumeServer_file_write_failures{namespace="$namespace"}[5m]))', "{{pod}} R/W fail"),
        ],
        x=12, y=14, w=12, h=7, unit="short",
    ),

    # === ROW 3: FILER & POSTGRES METADATA STORE ===
    row_panel("3. Filer & Postgres Metadata Store (RED Metrics)", y=21),
    timeseries_panel(
        "Filer Request Rate (RPS)",
        [('sum by (pod) (rate(SeaweedFS_filer_request_total{namespace="$namespace"}[$__rate_interval]))', "{{pod}}")],
        x=0, y=22, w=8, h=8, unit="reqps",
    ),
    timeseries_panel(
        "Filer End-to-End Latency (P95)",
        [('histogram_quantile(0.95, sum by (le, pod) (rate(SeaweedFS_filer_request_seconds_bucket{namespace="$namespace"}[$__rate_interval])))', "{{pod}} P95")],
        x=8, y=22, w=8, h=8, unit="s",
    ),
    timeseries_panel(
        "Postgres FilerStore Metadata Latency (P95)",
        [('histogram_quantile(0.95, sum by (le, pod) (rate(SeaweedFS_filerStore_request_seconds_bucket{namespace="$namespace"}[$__rate_interval])))', "{{pod}} DB P95")],
        x=16, y=22, w=8, h=8, unit="s",
    ),

    # === ROW 4: S3 GATEWAY & MASTER RAFT ===
    row_panel("4. S3 Buckets & Master Raft Diagnostics", y=30),
    timeseries_panel(
        "S3 Bucket Size (Logical vs Physical)",
        [
            ('SeaweedFS_s3_bucket_size_bytes{namespace="$namespace"}', "{{collection}} {{bucket}} (logical)"),
            ('SeaweedFS_s3_bucket_physical_size_bytes{namespace="$namespace"}', "{{collection}} {{bucket}} (physical)"),
        ],
        x=0, y=31, w=8, h=8, unit="bytes",
    ),
    timeseries_panel(
        "S3 Gateway Request Rate & In-Flight Requests",
        [
            ('sum by (pod) (rate(SeaweedFS_s3_request_total{namespace="$namespace"}[$__rate_interval]))', "{{pod}} RPS"),
            ('sum by (pod) (SeaweedFS_s3_in_flight_requests{namespace="$namespace"})', "{{pod}} in-flight"),
        ],
        x=8, y=31, w=8, h=8, unit="short",
    ),
    timeseries_panel(
        "Master Leader Changes & Pick-for-Write Errors (5m)",
        [
            ('sum(increase(SeaweedFS_master_leader_changes{namespace="$namespace"}[5m]))', "Leader Changes"),
            ('sum(increase(SeaweedFS_master_pick_for_write_error{namespace="$namespace"}[5m]))', "Write Pick Errors"),
        ],
        x=16, y=31, w=8, h=8, unit="short",
    ),
]

dashboard = {
    "id": None,
    "uid": "infra-seaweedfs",
    "title": "SeaweedFS 4.55 — Cluster & Storage Overview",
    "tags": ["seaweedfs", "storage", "s3", "dashboard-as-code"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "30s",
    "editable": False,
    "graphTooltip": 1,
    "time": {"from": "now-1h", "to": "now"},
    "templating": {
        "list": [
            {
                "name": "namespace",
                "label": "Namespace",
                "type": "query",
                "datasource": DS,
                "query": {"query": "label_values(SeaweedFS_build_info, namespace)", "refId": "StandardVariableQuery"},
                "refresh": 1,
                "sort": 1,
                "includeAll": False,
                "multi": False,
            }
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "01-infra-compute-storage" / "json" / "seaweedfs.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated SeaweedFS dashboard -> {out_path} ({out_path.stat().st_size} bytes)")
