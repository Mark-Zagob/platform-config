#!/usr/bin/env python3
"""
Production Dashboard-as-Code: Zero-Code eBPF Application APM (RED, Exemplars & Service Graph)
"""
import json
from pathlib import Path

PROM_DS = {"type": "prometheus", "uid": "prometheus"}
TEMPO_DS = {"type": "tempo", "uid": "tempo"}
PANEL_ID = 0

def next_id() -> int:
    global PANEL_ID
    PANEL_ID += 1
    return PANEL_ID

def prom_target(expr: str, legend: str, idx: int = 0, exemplar: bool = False, instant: bool = False) -> dict:
    return {
        "datasource": PROM_DS,
        "editorMode": "code",
        "expr": expr,
        "legendFormat": legend,
        "range": not instant,
        "instant": instant,
        "exemplar": exemplar,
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

def stat_panel(title: str, expr: str, x: int, y: int, w: int = 6, h: int = 4,
               unit: str = "short", thresholds: list = None) -> dict:
    steps = thresholds or [{"color": "green", "value": None}]
    return {
        "id": next_id(),
        "type": "stat",
        "title": title,
        "datasource": PROM_DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [prom_target(expr, "")],
        "fieldConfig": {
            "defaults": {"unit": unit, "thresholds": {"mode": "absolute", "steps": steps}},
            "overrides": [],
        },
        "options": {
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "colorMode": "background",
            "graphMode": "none",
        },
    }

def timeseries_panel(title: str, queries: list, x: int, y: int, w: int = 8, h: int = 9,
                     unit: str = "short", exemplar: bool = False) -> dict:
    return {
        "id": next_id(),
        "type": "timeseries",
        "title": title,
        "datasource": PROM_DS,
        "gridPos": {"h": h, "w": w, "x": x, "y": y},
        "targets": [prom_target(q[0], q[1], i, exemplar=exemplar) for i, q in enumerate(queries)],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "custom": {"drawStyle": "line", "lineWidth": 2, "fillOpacity": 12, "showPoints": "auto"},
            },
            "overrides": [],
        },
        "options": {
            "legend": {"calcs": ["mean", "max"], "displayMode": "table", "placement": "bottom"},
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
    }

SPAN_FILTER = 'k8s_namespace_name=~"$namespace", service=~"$service", span_kind=~"SPAN_KIND_SERVER|SPAN_KIND_CONSUMER"'
ALL_KIND_FILTER = 'k8s_namespace_name=~"$namespace", service=~"$service"'

panels = [
    # === ROW 1: EXECUTIVE APM SUMMARY ===
    row_panel("1. Application Fleet Summary (Zero-Code eBPF Telemetry)", y=0),
    stat_panel(
        "Discovered Microservices",
        f'count(sum by (service) (traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}}}))',
        x=0, y=1,
        thresholds=[{"color": "blue", "value": None}],
    ),
    stat_panel(
        "Total Request Rate (RPS)",
        f'sum(rate(traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}}}[$__rate_interval]))',
        x=6, y=1, unit="reqps",
        thresholds=[{"color": "green", "value": None}],
    ),
    stat_panel(
        "Global Error Rate (%)",
        f'(sum(rate(traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}, status_code="STATUS_CODE_ERROR"}}[$__rate_interval])) / clamp_min(sum(rate(traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}}}[$__rate_interval])), 0.001) * 100) or vector(0)',
        x=12, y=1, unit="percent",
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}],
    ),
    stat_panel(
        "Fleet P95 Latency",
        f'histogram_quantile(0.95, sum by (le) (rate(traces_spanmetrics_latency_bucket{{{ALL_KIND_FILTER}}}[$__rate_interval])))',
        x=18, y=1, unit="s",
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 0.5}, {"color": "red", "value": 2.0}],
    ),

    # === ROW 2: RED METRICS + INTERACTIVE EXEMPLARS (CLICK DIAMOND TO JUMP TO TEMPO!) ===
    row_panel("2. RED Metrics & Interactive Exemplars (Click ◆ Diamonds on Latency Chart -> Jump to Tempo Trace)", y=5),
    timeseries_panel(
        "Request Rate by Service (Top 10 RPS)",
        [(f'topk(10, sum by (service) (rate(traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}}}[$__rate_interval])))', "{{service}}")],
        x=0, y=6, w=8, h=9, unit="reqps",
    ),
    timeseries_panel(
        "Error Rate by Service (STATUS_CODE_ERROR)",
        [(f'sum by (service) (rate(traces_spanmetrics_calls_total{{{ALL_KIND_FILTER}, status_code="STATUS_CODE_ERROR"}}[$__rate_interval])) > 0', "{{service}}")],
        x=8, y=6, w=8, h=9, unit="reqps",
    ),
    timeseries_panel(
        "P95 Latency with Exemplars (◆ Click to View Trace)",
        [(f'topk(10, histogram_quantile(0.95, sum by (le, service) (rate(traces_spanmetrics_latency_bucket{{{ALL_KIND_FILTER}}}[$__rate_interval]))))', "{{service}} P95")],
        x=16, y=6, w=8, h=9, unit="s", exemplar=True,
    ),

    # === ROW 3: INTERACTIVE SERVICE GRAPH & TOP SLOW OPERATIONS ===
    row_panel("3. Live Service Dependency Map (Client -> Server) & Slowest Operations", y=15),
    {
        "id": next_id(),
        "type": "nodeGraph",
        "title": "Live Microservice Topology Map (Tempo Service Graph)",
        "datasource": TEMPO_DS,
        "gridPos": {"h": 12, "w": 12, "x": 0, "y": 16},
        "targets": [{
            "datasource": TEMPO_DS,
            "queryType": "serviceMap",
            "refId": "A",
        }],
    },
    timeseries_panel(
        "Service-to-Service Edge Call Rate (Client -> Server)",
        [('topk(12, sum by (client, server) (rate(traces_service_graph_request_total{k8s_namespace_name=~"$namespace"}[$__rate_interval])))', "{{client}} ➔ {{server}}")],
        x=12, y=16, w=12, h=6, unit="reqps",
    ),
    timeseries_panel(
        "Top 10 Slowest Endpoints / Operations (P95 + ◆ Exemplars)",
        [(f'topk(10, histogram_quantile(0.95, sum by (le, service, span_name) (rate(traces_spanmetrics_latency_bucket{{{ALL_KIND_FILTER}}}[$__rate_interval]))))', "{{service}} :: {{span_name}}")],
        x=12, y=22, w=12, h=6, unit="s", exemplar=True,
    ),
]

dashboard = {
    "id": None,
    "uid": "app-zero-code-ebpf-apm",
    "title": "Zero-Code Application APM — RED, Exemplars & Service Graph",
    "tags": ["apm", "tempo", "ebpf", "beyla", "exemplars", "service-graph", "dashboard-as-code"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "30s",
    "editable": False,
    "graphTooltip": 1,
    "time": {"from": "now-30m", "to": "now"},
    "templating": {
        "list": [
            {
                "name": "namespace",
                "label": "Namespace",
                "type": "query",
                "datasource": PROM_DS,
                "query": {"query": "label_values(traces_spanmetrics_calls_total, k8s_namespace_name)", "refId": "StandardVariableQuery"},
                "refresh": 2,
                "sort": 1,
                "includeAll": True,
                "allValue": ".*",
                "multi": True,
            },
            {
                "name": "service",
                "label": "Microservice",
                "type": "query",
                "datasource": PROM_DS,
                "query": {"query": 'label_values(traces_spanmetrics_calls_total{k8s_namespace_name=~"$namespace"}, service)', "refId": "StandardVariableQuery"},
                "refresh": 2,
                "sort": 1,
                "includeAll": True,
                "allValue": ".*",
                "multi": True,
            },
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "04-logs-traces-profiles" / "json" / "ebpf-apm-overview.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated Zero-Code APM Dashboard -> {out_path} ({out_path.stat().st_size} bytes)")
