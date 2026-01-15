# SecureSlotVPN Backend

Production-ready FastAPI backend for time-based WireGuard VPN access control.

## Requirements

- Python 3.11+
- Linux with WireGuard installed
- PostgreSQL (Supabase)
- Root/sudo access for WireGuard commands

## Quick Start

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux
# or: .\venv\Scripts\activate  # Windows (dev only)

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your settings

# Run development server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Run production
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000
```

## Environment Variables

See `.env.example` for all required configuration.

## API Documentation

Once running, visit:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
