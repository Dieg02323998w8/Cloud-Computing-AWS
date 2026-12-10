"""Metricas personalizadas con Embedded Metric Format (sin llamadas adicionales a CloudWatch)."""
import json
import time


class Metrics:
    NAMESPACE = "EasyReserves"

    def __init__(self, service: str, sink=print):
        self.service = service
        self.sink = sink

    def count(self, name: str, value: int = 1) -> None:
        self.sink(json.dumps({
            "_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
                "Namespace": self.NAMESPACE, "Dimensions": [["Service"]],
                "Metrics": [{"Name": name, "Unit": "Count"}]}]},
            "Service": self.service, name: value,
        }))
