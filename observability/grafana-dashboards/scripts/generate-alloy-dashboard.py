#!/usr/bin/env python3
"""
Production Dashboard-as-Code Generator for Grafana Alloy v1.22 (Grafana 13 Schema)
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
               unit: str = "short", thresholds: list = None) -> dict:
    steps = thresholds or [{"color": "green", "value": None}]
    return {
        "id": next_id(),
        "type": "stat",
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
            "colorMode": "background",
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
    # === ROW 1: DAEMONSET & CONFIG HEALTH ===
    row_panel("1. DaemonSet Fleet & Hot-Reload Health", y=0),
    stat_panel(
        "Active Alloy Agents",
        'count(alloy_build_info{namespace="$namespace", job="alloy"})',
        x=0, y=1,
        thresholds=[{"color": "red", "value": None}, {"color": "yellow", "value": 3}, {"color": "green", "value": 4}],
    ),
    stat_panel(
        "Config Reload Status (1=OK)",
        'min(alloy_config_last_load_successful{namespace="$namespace", job="alloy"})',
        x=4, y=1,
        thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}],
    ),
    stat_panel(
        "Active Tailed Log Files",
        'sum(loki_source_file_files_active_total{namespace="$namespace", job="alloy"})',
        x=8, y=1,
        thresholds=[{"color": "blue", "value": None}],
    ),
    stat_panel(
        "Cluster Log Send Rate",
        'sum(rate(loki_write_sent_bytes_total{namespace="$namespace", job="alloy"}[$__rate_interval]))',
        x=12, y=1, unit="Bps",
        thresholds=[{"color": "green", "value": None}],
    ),
    stat_panel(
        "Dropped Log Entries (5m)",
        'sum(increase(loki_write_dropped_entries_total{namespace="$namespace", job="alloy"}[5m])) or vector(0)',
        x=16, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "red", "value": 1}],
    ),
    stat_panel(
        "Write Batch Retries (5m)",
        'sum(increase(loki_write_batch_retries_total{namespace="$namespace", job="alloy"}[5m])) or vector(0)',
        x=20, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 10}],
    ),

    # === ROW 2: LOG PIPELINE THROUGHPUT & LATENCY ===
    row_panel("2. Log Pipeline Throughput & End-to-End Propagation Latency", y=5),
    timeseries_panel(
        "Lines Read vs Entries Sent per Pod",
        [
            ('sum by (pod) (rate(loki_source_file_read_lines_total{namespace="$namespace", job="alloy"}[$__rate_interval]))', "{{pod}} read"),
            ('sum by (pod) (rate(loki_write_sent_entries_total{namespace="$namespace", job="alloy"}[$__rate_interval]))', "{{pod}} sent"),
        ],
        x=0, y=6, w=8, h=8, unit="ops",
    ),
    timeseries_panel(
        "Throughput: Read vs Sent Bytes per Pod",
        [
            ('sum by (pod) (rate(loki_source_file_read_bytes_total{namespace="$namespace", job="alloy"}[$__rate_interval]))', "{{pod}} read"),
            ('sum by (pod) (rate(loki_write_sent_bytes_total{namespace="$namespace", job="alloy"}[$__rate_interval]))', "{{pod}} sent"),
        ],
        x=8, y=6, w=8, h=8, unit="Bps",
    ),
    timeseries_panel(
        "End-to-End Log Lag & HTTP Push Latency (P95)",
        [
            ('histogram_quantile(0.95, sum by (le, pod) (rate(loki_write_entry_propagation_latency_seconds_bucket{namespace="$namespace", job="alloy"}[$__rate_interval])))', "{{pod}} E2E lag P95"),
            ('histogram_quantile(0.95, sum by (le, pod) (rate(loki_write_request_duration_seconds_bucket{namespace="$namespace", job="alloy"}[$__rate_interval])))', "{{pod}} HTTP push P95"),
        ],
        x=16, y=6, w=8, h=8, unit="s",
    ),

    # === ROW 3: ERRORS, CRI DIAGNOSTICS & AGENT FOOTPRINT ===
    row_panel("3. Pipeline Errors, CRI Parsing & Agent Resource Usage", y=14),
    timeseries_panel(
        "Drops, Retries, Write Errors & CRI Truncations (5m)",
        [
            ('sum by (pod) (increase(loki_write_dropped_entries_total{namespace="$namespace", job="alloy"}[5m]))', "{{pod}} dropped"),
            ('sum by (pod) (increase(loki_write_batch_retries_total{namespace="$namespace", job="alloy"}[5m]))', "{{pod}} retries"),
            ('sum by (pod) (increase(loki_write_failures_logged_total{namespace="$namespace", job="alloy"}[5m]))', "{{pod}} write fail"),
            ('sum by (pod) (increase(loki_process_cri_lines_truncated_total{namespace="$namespace", job="alloy"}[5m]))', "{{pod}} CRI trunc"),
        ],
        x=0, y=15, w=8, h=8, unit="short",
    ),
    timeseries_panel(
        "Agent Resident Memory (RSS vs 512Mi Limit)",
        [('sum by (pod) (alloy_resources_process_resident_memory_bytes{namespace="$namespace", job="alloy"})', "{{pod}} RSS")],
        x=8, y=15, w=8, h=8, unit="bytes",
    ),
    timeseries_panel(
        "Agent CPU Usage per Pod (cores)",
        [('sum by (pod) (rate(alloy_resources_process_cpu_seconds_total{namespace="$namespace", job="alloy"}[$__rate_interval]))', "{{pod}} CPU")],
        x=16, y=15, w=8, h=8, unit="short",
    ),
]

dashboard = {
    "id": None,
    "uid": "plat-grafana-alloy",
    "title": "Grafana Alloy — Log Pipeline & Agent Health",
    "tags": ["alloy", "loki", "logging", "collector", "dashboard-as-code"],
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
                "query": {"query": "label_values(alloy_build_info, namespace)", "refId": "StandardVariableQuery"},
                "refresh": 1,
                "sort": 1,
                "includeAll": False,
                "multi": False,
            }
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "90-observability-internals" / "json" / "grafana-alloy.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated Grafana Alloy dashboard -> {out_path} ({out_path.stat().st_size} bytes)")
