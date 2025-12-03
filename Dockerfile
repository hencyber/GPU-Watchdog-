# GPU Watchdog V5 - Production Container
# Multi-stage build for minimal attack surface

FROM python:3.11-slim as builder

WORKDIR /build

# Install build dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --target=/build/deps -r requirements.txt

# Production stage with distroless
FROM gcr.io/distroless/python3-debian11

# Copy dependencies from builder
COPY --from=builder /build/deps /app/deps

# Copy application code
COPY src/gpu_watchdog /app/gpu_watchdog
COPY docker_entrypoint.py /app/

# Set Python path
ENV PYTHONPATH=/app/deps:/app

WORKDIR /app

# Non-root user (distroless default)
USER nonroot:nonroot

# Entrypoint
ENTRYPOINT ["python3", "docker_entrypoint.py"]
