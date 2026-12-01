#!/usr/bin/env python3
"""
Production Dashboard-as-Code: Kubernetes Pod Logs Live Explorer (Loki Datasource)
"""
import json
from pathlib import Path

LOKI_DS = {"type": "loki", "uid": "loki"}

panels = [
    {
        "id": 1,
        "type": "stat",
        "title": "Total Log Lines (Selected Window)",
        "datasource": LOKI_DS,
        "gridPos": {"h": 4, "w": 8, "x": 0, "y": 0},
        "targets": [{
            "datasource": LOKI_DS,
            "editorMode": "code",
            "expr": 'sum(count_over_time({namespace="$namespace", app=~"$app", container=~"$container"} |~ "$search" [$__range]))',
            "queryType": "instant",
            "refId": "A",
        }],
        "fieldConfig": {
            "defaults": {"unit": "short", "thresholds": {"mode": "absolute", "steps": [{"color": "blue", "value": None}]}},
            "overrides": [],
        },
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "background", "graphMode": "none"},
    },
    {
        "id": 2,
        "type": "stat",
        "title": "Error / Exception Matches (Selected Window)",
        "datasource": LOKI_DS,
        "gridPos": {"h": 4, "w": 8, "x": 8, "y": 0},
        "targets": [{
            "datasource": LOKI_DS,
            "editorMode": "code",
            "expr": 'sum(count_over_time({namespace="$namespace", app=~"$app", container=~"$container"} |~ "(?i)error|exception|fatal|panic" |~ "$search" [$__range])) or vector(0)',
            "queryType": "instant",
            "refId": "A",
        }],
        "fieldConfig": {
            "defaults": {
                "unit": "short",
                "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 20}]},
            },
            "overrides": [],
        },
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "background", "graphMode": "none"},
    },
    {
        "id": 3,
        "type": "stat",
        "title": "Active Apps Streaming Logs",
        "datasource": LOKI_DS,
        "gridPos": {"h": 4, "w": 8, "x": 16, "y": 0},
        "targets": [{
            "datasource": LOKI_DS,
            "editorMode": "code",
            "expr": 'count(sum by (app) (count_over_time({namespace="$namespace", app=~"$app", container=~"$container"}[$__range])))',
            "queryType": "instant",
            "refId": "A",
        }],
        "fieldConfig": {
            "defaults": {"unit": "short", "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}]}},
            "overrides": [],
        },
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}, "colorMode": "background", "graphMode": "none"},
    },
    {
        "id": 4,
        "type": "timeseries",
        "title": "Logs Volume by App",
        "datasource": LOKI_DS,
        "gridPos": {"h": 6, "w": 24, "x": 0, "y": 4},
        "targets": [{
            "datasource": LOKI_DS,
            "editorMode": "code",
            "expr": 'sum by (app) (count_over_time({namespace="$namespace", app=~"$app", container=~"$container"} |~ "$search" [$__interval]))',
            "legendFormat": "{{app}}",
            "queryType": "range",
            "refId": "A",
        }],
        "fieldConfig": {
            "defaults": {
                "unit": "short",
                "custom": {"drawStyle": "bars", "fillOpacity": 80, "lineWidth": 1, "stacking": {"group": "A", "mode": "normal"}},
            },
            "overrides": [],
        },
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}},
    },
    {
        "id": 5,
        "type": "logs",
        "title": "Live Container Logs Stream",
        "datasource": LOKI_DS,
        "gridPos": {"h": 18, "w": 24, "x": 0, "y": 10},
        "targets": [{
            "datasource": LOKI_DS,
            "editorMode": "code",
            "expr": '{namespace="$namespace", app=~"$app", container=~"$container"} |~ "$search"',
            "queryType": "range",
            "refId": "A",
        }],
        "options": {
            "dedupStrategy": "none",
            "enableLogDetails": True,
            "prettifyLogMessage": False,
            "showCommonLabels": False,
            "showLabels": True,
            "showTime": True,
            "sortOrder": "Descending",
            "wrapLogMessage": True,
        },
    },
]

dashboard = {
    "id": None,
    "uid": "plat-k8s-logs-explorer",
    "title": "Kubernetes Pod Logs — Live Explorer",
    "tags": ["logs", "loki", "kubernetes", "explorer", "dashboard-as-code"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "15s",
    "editable": False,
    "time": {"from": "now-30m", "to": "now"},
    "templating": {
        "list": [
            {
                "name": "namespace",
                "label": "Namespace",
                "type": "query",
                "datasource": LOKI_DS,
                "query": {"label": "namespace", "refId": "LokiVariableQueryEditor-VariableQuery", "stream": "", "type": 1},
                "refresh": 2,
                "sort": 1,
                "includeAll": False,
                "multi": False,
            },
            {
                "name": "app",
                "label": "App",
                "type": "query",
                "datasource": LOKI_DS,
                "query": {"label": "app", "refId": "LokiVariableQueryEditor-VariableQuery", "stream": '{namespace="$namespace"}', "type": 1},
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
                "datasource": LOKI_DS,
                "query": {"label": "container", "refId": "LokiVariableQueryEditor-VariableQuery", "stream": '{namespace="$namespace", app=~"$app"}', "type": 1},
                "refresh": 2,
                "sort": 1,
                "includeAll": True,
                "allValue": ".+",
                "multi": True,
            },
            {
                "name": "search",
                "label": "Search Regex",
                "type": "textbox",
                "current": {"selected": False, "text": "", "value": ""},
                "query": "",
            },
        ]
    },
    "panels": panels,
}

out_path = Path(__file__).resolve().parent.parent / "04-logs-traces-profiles" / "json" / "k8s-logs-explorer.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(dashboard, indent=2) + "\n", encoding="utf-8")
print(f"[OK] Generated K8s Logs Explorer -> {out_path} ({out_path.stat().st_size} bytes)")
