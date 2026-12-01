#!/usr/bin/env python3
"""
Production Dashboard-as-Code: Cilium Envoy & Gateway API L7 Overview (Grafana 13 Schema)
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
    # === ROW 1: GATEWAY FLEET, TLS & L7 SECURITY HEALTH ===
    row_panel("1. Gateway Fleet, TLS Certificate & L7 Policy Summary", y=0),
    stat_panel(
        "Live Envoy Proxies",
        'sum(envoy_server_live{job="cilium-envoy", node=~"$node"})',
        x=0, y=1,
        thresholds=[{"color": "red", "value": None}, {"color": "yellow", "value": 3}, {"color": "green", "value": 4}],
    ),
    stat_panel(
        "Gateway Request Rate",
        'sum(rate(envoy_http_downstream_rq_total{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval]))',
        x=4, y=1, unit="reqps",
        thresholds=[{"color": "blue", "value": None}],
    ),
    stat_panel(
        "Gateway 5xx Error Rate",
        '(sum(rate(envoy_http_downstream_rq_xx{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener", envoy_response_code_class="5"}[$__rate_interval])) / clamp_min(sum(rate(envoy_http_downstream_rq_completed{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval])), 0.001) * 100) or vector(0)',
        x=8, y=1, unit="percent",
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}],
    ),
    stat_panel(
        "Active Client Connections",
        'sum(envoy_http_downstream_cx_active{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"})',
        x=12, y=1,
        thresholds=[{"color": "green", "value": None}],
    ),
    stat_panel(
        "Min TLS Cert Expiry (Days)",
        'min(envoy_server_days_until_first_cert_expiring{job="cilium-envoy", node=~"$node"})',
        x=16, y=1, unit="d",
        thresholds=[{"color": "red", "value": None}, {"color": "orange", "value": 14}, {"color": "green", "value": 30}],
    ),
    stat_panel(
        "L7 Policy Denials (5m)",
        '(sum(increase(envoy_cilium_access_denied{job="cilium-envoy", node=~"$node"}[5m])) or vector(0)) + (sum(increase(envoy_cluster_cilium_access_denied{job="cilium-envoy", node=~"$node"}[5m])) or vector(0))',
        x=20, y=1,
        thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 20}],
    ),

    # === ROW 2: DOWNSTREAM GATEWAY API TRAFFIC (RED METRICS) ===
    row_panel("2. Downstream Gateway API Traffic — Rate, Status Codes & Latency", y=5),
    timeseries_panel(
        "Downstream RPS by HTTP Status Class",
        [('sum by (envoy_response_code_class) (rate(envoy_http_downstream_rq_xx{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval]))', "{{envoy_response_code_class}}xx")],
        x=0, y=6, w=8, h=8, unit="reqps",
    ),
    timeseries_panel(
        "Downstream End-to-End Latency (P50 / P95 / P99)",
        [
            ('histogram_quantile(0.50, sum by (le) (rate(envoy_http_downstream_rq_time_bucket{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval])))', "P50"),
            ('histogram_quantile(0.95, sum by (le) (rate(envoy_http_downstream_rq_time_bucket{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval])))', "P95"),
            ('histogram_quantile(0.99, sum by (le) (rate(envoy_http_downstream_rq_time_bucket{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval])))', "P99"),
        ],
        x=8, y=6, w=8, h=8, unit="ms",
    ),
    timeseries_panel(
        "Gateway Network Throughput (RX / TX per Node)",
        [
            ('sum by (node) (rate(envoy_http_downstream_cx_rx_bytes_total{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval]))', "{{node}} RX"),
            ('sum by (node) (rate(envoy_http_downstream_cx_tx_bytes_total{job="cilium-envoy", node=~"$node", envoy_http_conn_manager_prefix=~"$listener"}[$__rate_interval]))', "{{node}} TX"),
        ],
        x=16, y=6, w=8, h=8, unit="Bps",
    ),

    # === ROW 3: UPSTREAM K8S SERVICES & ENVOY RUNTIME ===
    row_panel("3. Upstream Backend Services (HTTPRoute Targets) & Envoy Runtime", y=14),
    timeseries_panel(
        "Top Upstream Backend Service RPS",
        [('topk(10, sum by (envoy_cluster_name) (rate(envoy_cluster_upstream_rq_total{job="cilium-envoy", node=~"$node"}[$__rate_interval])))', "{{envoy_cluster_name}}")],
        x=0, y=15, w=8, h=8, unit="reqps",
    ),
    timeseries_panel(
        "Upstream Backend Service Latency (P95)",
        [('topk(10, histogram_quantile(0.95, sum by (le, envoy_cluster_name) (rate(envoy_cluster_upstream_rq_time_bucket{job="cilium-envoy", node=~"$node"}[$__rate_interval]))))', "{{envoy_cluster_name}} P95")],
        x=8, y=15, w=8, h=8, unit="ms",
    ),
    timeseries_panel(
        "Upstream Connect Failures, Timeouts & Envoy Memory",
        [
            ('sum by (node) (increase(envoy_cluster_upstream_cx_connect_fail{job="cilium-envoy", node=~"$node"}[5m]))', "{{node}} connect fail (5m)"),
            ('sum by (node) (increase(envoy_cluster_upstream_rq_timeout{job="cilium-envoy", node=~"$node"}[5m]))', "{{node}} rq timeout (5m)"),
            ('sum by (node) (increase(envoy_cilium_npds_update_rejected{job="cilium-envoy", node=~"$node"}[5m]) + increase(envoy_http_rds_update_rejected{job="cilium-envoy", node=~"$node"}[5m]))', "{{node}} xDS rejected (5m)"),
        ],
        x=16, y=15, w=8, h=8, unit="short",
    ),
]

dashboard = {
    "id": None,
    "uid": "infra-cilium-envoy",
    "title": "Cilium Envoy & Gateway API — L7 Traffic Overview",
    "tags": ["cilium", "envoy", "gateway-api", "networking", "dashboard-as-code"],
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
                "name": "node",
                "label": "Node",
                "type": "query",
                "datasource": DS,
                "query": {"query": 'label_values(envoy_server_live{job="cilium-envoy"}, node)', "refId": "StandardVariableQuery"},
                "refresh": 1,
                "sort": 1,
                "includeAll": True,
                "allValue": ".*",
                "multi": True,
            },
            {
                "name": "listener",
                "label": "Gateway Listener",
                "type": "query",
                "datasource": DS,
                "query": {"query": 'label_values(envoy_http_downstream_rq_total{job="cilium-envoy"}, envoy_http_conn_manager_prefix)', "refId": "StandardVariableQuery"},
                "regex": "/^listener-.*/",
                "refresh": 1,
                "sort": 1,
                "includeAll": True,
                "allValue": "listener-.*",
                "multi": True,
            },
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "02-infra-networking" / "json" / "cilium-envoy.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated Cilium Envoy dashboard -> {out_path} ({out_path.stat().st_size} bytes)")
