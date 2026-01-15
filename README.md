# SecureSlotVPN

A production-ready time-based VPN access control system built with:

- **Frontend**: React + Vite (deployed on Vercel)
- **Backend**: FastAPI (deployed on Linux VM)
- **Database**: PostgreSQL via Supabase
- **Auth**: Supabase Auth (JWT)
- **VPN**: WireGuard

## Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Users         │────▶│  React Frontend │────▶│  Supabase Auth  │
│   (browsers)    │     │   (Vercel)      │     │                 │
└─────────────────┘     └────────┬────────┘     └─────────────────┘
                                 │
                                 ▼
                        ┌─────────────────┐
                        │  FastAPI        │
                        │  Backend        │◀──── Scheduler
                        │  (Linux VM)     │◀──── Reconciler
                        └────────┬────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              ▼                  ▼                  ▼
     ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
     │  WireGuard      │ │  PostgreSQL     │ │  Audit Logs     │
     │  (kernel)       │ │  (Supabase)     │ │                 │
     └─────────────────┘ └─────────────────┘ └─────────────────┘
```

## Key Features

- **Time-based access**: Book VPN access for specific time windows
- **Automatic activation/revocation**: Sessions start and end precisely
- **One keypair per session**: No credential reuse
- **Fail-open semantics**: Active sessions survive backend restarts
- **Admin override**: Immediate revocation capability
- **Full audit trail**: Every action is logged

## Project Structure

```
SecureSlotVPN/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── api/            # REST endpoints
│   │   ├── auth/           # JWT validation
│   │   ├── db/             # Database connection
│   │   ├── models/         # Pydantic schemas
│   │   ├── scheduler/      # Background jobs
│   │   ├── services/       # Business logic
│   │   ├── config.py       # Settings
│   │   └── main.py         # FastAPI app
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/               # React frontend
│   ├── src/
│   │   ├── components/
│   │   ├── contexts/
│   │   ├── lib/
│   │   └── pages/
│   ├── package.json
│   └── vercel.json
└── database/
    └── schema.sql          # PostgreSQL schema
```

## Quick Start

### 1. Database Setup (Supabase)

1. Create a Supabase project
2. Go to SQL Editor
3. Run `database/schema.sql`
4. Copy your project URL and keys

### 2. Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # or .\venv\Scripts\activate on Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment  
cp .env.example .env
# Edit .env with your Supabase credentials and settings

# Generate encryption key
python -c "from app.services.encryption import generate_encryption_key; print(generate_encryption_key())"
# Add this to .env as ENCRYPTION_KEY

# Run development server
uvicorn app.main:app --reload
```

### 3. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Configure environment
cp .env.example .env.local
# Edit .env.local with your Supabase URL and anon key

# Run development server
npm run dev
```

## Deployment

### Backend (Linux VM)

1. Install WireGuard: `apt install wireguard`
2. Configure WireGuard interface
3. Clone repository
4. Set up systemd service
5. Configure environment

### Frontend (Vercel)

1. Connect GitHub repository
2. Set environment variables
3. Update `vercel.json` with backend URL
4. Deploy

See deployment guide in `docs/` for detailed instructions.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/slots` | Book a time slot |
| GET | `/api/slots` | List user's slots |
| DELETE | `/api/slots/{id}` | Cancel pending slot |
| GET | `/api/sessions/active` | Get active session |
| GET | `/api/sessions/{id}/config` | Download WireGuard config |
| POST | `/api/admin/sessions/{id}/revoke` | Revoke session (admin) |
| GET | `/api/admin/audit` | View audit logs (admin) |

## Security

- Server-side key generation only
- Encrypted private key storage
- JWT validation with Supabase
- Row Level Security on all tables
- Append-only audit logs
- No long-lived credentials

## License

MIT
