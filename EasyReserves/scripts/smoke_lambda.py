#!/usr/bin/env python3
"""Prueba de humo de una version de Lambda ANTES de mover el alias: invoca GET /<servicio>/health como API Gateway."""
import json
import sys

import boto3

function, qualifier, service = sys.argv[1:4]
event = {"version": "2.0", "routeKey": f"GET /{service}/health", "rawPath": f"/{service}/health", "rawQueryString": "",
         "headers": {"accept": "application/json"},
         "requestContext": {"accountId": "0", "apiId": "smoke", "domainName": "smoke", "domainPrefix": "smoke",
                            "http": {"method": "GET", "path": f"/{service}/health", "protocol": "HTTP/1.1",
                                     "sourceIp": "127.0.0.1", "userAgent": "ci-smoke"},
                            "requestId": "smoke", "routeKey": f"GET /{service}/health", "stage": "$default",
                            "time": "01/Jan/2026:00:00:00 +0000", "timeEpoch": 0},
         "isBase64Encoded": False}
resp = boto3.client("lambda").invoke(FunctionName=function, Qualifier=qualifier, Payload=json.dumps(event).encode())
payload = json.loads(resp["Payload"].read())
if resp.get("FunctionError") or payload.get("statusCode") != 200:
    print(f"FALLO prueba de humo {function}:{qualifier}: {payload}")
    sys.exit(1)
print(f"OK {function}:{qualifier} -> {payload['body']}")
