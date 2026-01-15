# SecureSlotVPN Deployment Guide

## Prerequisites

- Linux VM (Ubuntu 22.04+ recommended)
- Root access
- Domain name (optional but recommended)
- Supabase project

## Backend Deployment

### 1. System Setup

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install dependencies
sudo apt install -y python3.11 python3.11-venv python3-pip wireguard-tools

# Install WireGuard kernel module (usually already present)
sudo modprobe wireguard
```

### 2. WireGuard Configuration

```bash
# Generate server keys
wg genkey | tee /etc/wireguard/server_private.key | wg pubkey > /etc/wireguard/server_public.key
chmod 600 /etc/wireguard/server_private.key

# Get the private key
SERVER_PRIVATE_KEY=$(cat /etc/wireguard/server_private.key)
SERVER_PUBLIC_KEY=$(cat /etc/wireguard/server_public.key)

# Create WireGuard config
cat > /etc/wireguard/wg0.conf << EOF
[Interface]
PrivateKey = $SERVER_PRIVATE_KEY
Address = 10.0.0.1/24
ListenPort = 51820
PostUp = iptables -A FORWARD -i wg0 -j ACCEPT; iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE
PostDown = iptables -D FORWARD -i wg0 -j ACCEPT; iptables -t nat -D POSTROUTING -o eth0 -j MASQUERADE

# Peers will be added dynamically by the backend
EOF

# Enable IP forwarding
echo "net.ipv4.ip_forward = 1" >> /etc/sysctl.conf
sysctl -p

# Start WireGuard
systemctl enable wg-quick@wg0
systemctl start wg-quick@wg0
```

### 3. Application Setup

```bash
# Create app user
useradd -m -s /bin/bash secureslot

# Allow WireGuard commands without password
echo "secureslot ALL=(ALL) NOPASSWD: /usr/bin/wg, /usr/bin/wg-quick" >> /etc/sudoers.d/secureslot

# Clone repository
git clone https://github.com/your-org/secureslot-vpn.git /opt/secureslot
chown -R secureslot:secureslot /opt/secureslot

# Setup virtual environment
cd /opt/secureslot/backend
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with production values
```

### 4. Systemd Service

```bash
cat > /etc/systemd/system/secureslot.service << 'EOF'
[Unit]
Description=SecureSlotVPN Backend
After=network.target

[Service]
Type=simple
User=secureslot
WorkingDirectory=/opt/secureslot/backend
Environment=PATH=/opt/secureslot/backend/venv/bin
ExecStart=/opt/secureslot/backend/venv/bin/gunicorn app.main:app -w 1 -k uvicorn.workers.UvicornWorker -b 127.0.0.1:8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable secureslot
systemctl start secureslot
```

### 5. Nginx Reverse Proxy

```bash
apt install -y nginx certbot python3-certbot-nginx

cat > /etc/nginx/sites-available/secureslot << 'EOF'
server {
    listen 80;
    server_name api.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }
}
EOF

ln -s /etc/nginx/sites-available/secureslot /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# Get SSL certificate
certbot --nginx -d api.yourdomain.com
```

### 6. Update Supabase Database

Update the `wg_servers` table with actual values:

```sql
UPDATE wg_servers
SET 
    hostname = 'vpn.yourdomain.com',
    public_key = 'YOUR_SERVER_PUBLIC_KEY',
    endpoint = 'vpn.yourdomain.com:51820'
WHERE name = 'primary';
```

## Frontend Deployment (Vercel)

### 1. Environment Variables

Set in Vercel project settings:
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`
- `VITE_API_URL` (your backend URL)

### 2. Update vercel.json

```json
{
  "rewrites": [
    {
      "source": "/api/:path*",
      "destination": "https://api.yourdomain.com/api/:path*"
    }
  ]
}
```

### 3. Deploy

Connect GitHub repo and deploy via Vercel dashboard.

## Monitoring

### Logs

```bash
# Backend logs
journalctl -u secureslot -f

# WireGuard status
sudo wg show
```

### Health Check

```bash
curl https://api.yourdomain.com/health
```

## Firewall

```bash
# Allow WireGuard
ufw allow 51820/udp

# Allow HTTP/HTTPS
ufw allow 80/tcp
ufw allow 443/tcp

# Enable firewall
ufw enable
```

## Backup

Backup the database regularly via Supabase dashboard or pg_dump.

WireGuard server keys should be backed up securely:
```bash
cp /etc/wireguard/server_private.key /secure-backup/
```
