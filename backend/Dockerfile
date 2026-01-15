FROM python:3.11-slim

# Install WireGuard tools
RUN apt-get update && apt-get install -y \
    wireguard-tools \
    iproute2 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create non-root user (WireGuard commands will use sudo)
RUN useradd -m -u 1000 appuser
RUN echo "appuser ALL=(ALL) NOPASSWD: /usr/bin/wg, /usr/bin/wg-quick" >> /etc/sudoers

# Set ownership
RUN chown -R appuser:appuser /app

USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import httpx; httpx.get('http://localhost:8000/health').raise_for_status()"

# Run application
CMD ["gunicorn", "app.main:app", "-w", "1", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000"]
