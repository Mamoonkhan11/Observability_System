import logging
import json
import time
import random
from flask import Flask, request
from prometheus_flask_exporter import PrometheusMetrics

# OpenTelemetry Imports
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.flask import FlaskInstrumentor

# 1. Setup Tracing (OpenTelemetry -> Jaeger)
resource = Resource(attributes={"service.name": "demo-flask-app"})
trace.set_tracer_provider(TracerProvider(resource=resource))
otlp_exporter = OTLPSpanExporter(endpoint="http://jaeger:4317", insecure=True)
trace.get_tracer_provider().add_span_processor(BatchSpanProcessor(otlp_exporter))
tracer = trace.get_tracer(__name__)

# 2. Initialize Flask & Prometheus Metrics
app = Flask(__name__)
FlaskInstrumentor().instrument_app(app)
metrics = PrometheusMetrics(app)  # Exposes /metrics automatically

# 3. Setup Structured JSON Logging (For Loki)
logger = logging.getLogger("app_logger")
logger.setLevel(logging.INFO)
file_handler = logging.FileHandler("/var/log/app/app.log")
logger.addHandler(file_handler)

def log_event(level, message, extra=None):
    # Extract current Trace ID so Grafana can link Logs <-> Traces
    span = trace.get_current_span()
    trace_id = format(span.get_span_context().trace_id, "032x") if span else "none"
    
    log_record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "level": level,
        "message": message,
        "trace_id": trace_id,
        **(extra or {})
    }
    logger.info(json.dumps(log_record))

@app.route("/")
def home():
    log_event("INFO", "Home endpoint accessed", {"path": "/"})
    return {"status": "ok", "message": "Observability Demo App"}

@app.route("/process")
def process_data():
    with tracer.start_as_current_span("database_query_simulation"):
        delay = random.uniform(0.1, 0.8)
        time.sleep(delay)
        
        if random.random() < 0.2:  # Simulate 20% error rate
            log_event("ERROR", "Database timeout occurred", {"delay": round(delay, 2)})
            return {"error": "Internal processing error"}, 500
            
        log_event("INFO", "Data processed successfully", {"delay": round(delay, 2)})
        return {"status": "processed", "duration": round(delay, 2)}

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
