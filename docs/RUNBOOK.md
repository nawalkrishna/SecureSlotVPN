# SecureSlotVPN Operations Runbook

## Daily Operations

### Health Monitoring

```bash
# Check backend health
curl https://api.yourdomain.com/health

# Check WireGuard status
sudo wg show

# View active peers
sudo wg show wg0 peers

# Check systemd service
systemctl status secureslot
```

### Logs

```bash
# Backend logs (last 100 lines)
journalctl -u secureslot -n 100

# Follow logs in real-time
journalctl -u secureslot -f

# Filter by error level
journalctl -u secureslot -p err
```

---

## Incident Response

### Backend Not Responding

```bash
# 1. Check service status
systemctl status secureslot

# 2. Restart if needed
systemctl restart secureslot

# 3. Check logs for errors
journalctl -u secureslot -n 50 --no-pager

# 4. Verify database connectivity
psql $DATABASE_URL -c "SELECT 1"
```

### WireGuard Peers Not Connecting

```bash
# 1. Check WireGuard interface
sudo wg show wg0

# 2. Verify peer exists
sudo wg show wg0 peers | grep "PUBLIC_KEY"

# 3. Check firewall
sudo ufw status
sudo iptables -L -n

# 4. Verify port is listening
sudo ss -ulnp | grep 51820
```

### Session Stuck in Active State

```sql
-- Check in database
SELECT * FROM vpn_sessions WHERE state = 'active' AND expires_at < now();

-- Manual cleanup if needed (scheduler should handle this)
UPDATE vpn_sessions SET state = 'expired', revoked_at = now(), revoke_reason = 'manual_cleanup'
WHERE state = 'active' AND expires_at < now();
```

### Orphaned WireGuard Peers

```bash
# List WireGuard peers
sudo wg show wg0 dump | tail -n +2 | cut -f1

# Compare with database active sessions
psql $DATABASE_URL -c "SELECT public_key FROM vpn_sessions WHERE state = 'active'"

# Remove orphaned peer manually
sudo wg set wg0 peer "PUBLIC_KEY" remove
```

---

## Emergency Procedures

### Revoke All Sessions (Emergency)

```sql
-- In database
UPDATE vpn_sessions 
SET state = 'revoked', revoked_at = now(), revoke_reason = 'emergency_revoke'
WHERE state = 'active';

UPDATE time_slots SET status = 'revoked' WHERE status = 'active';
```

```bash
# Clear all WireGuard peers (nuclear option)
for peer in $(sudo wg show wg0 peers); do
    sudo wg set wg0 peer "$peer" remove
done
```

### Scheduler Lock Stuck

```sql
-- Release stuck lock
DELETE FROM scheduler_locks WHERE lock_name = 'vpn_scheduler_leader';
```

### Full System Restart

```bash
# 1. Stop backend
systemctl stop secureslot

# 2. Restart WireGuard
systemctl restart wg-quick@wg0

# 3. Start backend (reconciler will sync state)
systemctl start secureslot

# 4. Verify
curl https://api.yourdomain.com/health
```

---

## Maintenance Procedures

### Database Backup

```bash
# Backup via Supabase dashboard, or:
pg_dump $DATABASE_URL > backup_$(date +%Y%m%d).sql
```

### Audit Log Retention

```sql
-- Delete logs older than 90 days (adjust as needed)
DELETE FROM audit_logs WHERE created_at < now() - INTERVAL '90 days';
```

### Update Deployment

```bash
cd /opt/secureslot

# Pull latest code
git pull origin main

# Activate venv
source backend/venv/bin/activate

# Install any new dependencies
pip install -r backend/requirements.txt

# Restart service
systemctl restart secureslot
```

---

## Monitoring Queries

### Active Sessions Summary

```sql
SELECT 
    COUNT(*) as total_active,
    MIN(expires_at - now()) as soonest_expiry,
    MAX(expires_at - now()) as latest_expiry
FROM vpn_sessions 
WHERE state = 'active';
```

### Slots Created Today

```sql
SELECT 
    status,
    COUNT(*) as count
FROM time_slots 
WHERE created_at >= CURRENT_DATE
GROUP BY status;
```

### Recent Audit Actions

```sql
SELECT 
    action,
    actor_type,
    created_at
FROM audit_logs 
ORDER BY created_at DESC 
LIMIT 20;
```

### Server Utilization

```sql
SELECT 
    name,
    current_peer_count,
    max_peers,
    ROUND(100.0 * current_peer_count / NULLIF(max_peers, 0), 1) as utilization_pct
FROM wg_servers 
WHERE is_active = true;
```

---

## Contacts

| Role | Contact |
|------|---------|
| On-call Engineer | |
| Database Admin | |
| Network Admin | |
