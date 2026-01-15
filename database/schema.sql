-- ============================================================================
-- SecureSlotVPN - PostgreSQL Schema for Supabase
-- ============================================================================
-- Run this in Supabase SQL Editor
-- Requires: Supabase with auth.users table already provisioned
-- ============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- ENUM TYPES
-- ============================================================================

CREATE TYPE slot_status AS ENUM (
    'scheduled',    -- Booked, not yet active
    'active',       -- Currently active, peer added to WireGuard
    'expired',      -- Slot time ended naturally
    'revoked',      -- Admin or system revoked before end
    'cancelled'     -- User cancelled before start
);

CREATE TYPE session_state AS ENUM (
    'pending',      -- Session created, awaiting activation
    'active',       -- Peer is live in WireGuard
    'revoked',      -- Admin revoked
    'expired'       -- Slot expired, peer removed
);

CREATE TYPE actor_type AS ENUM (
    'user',
    'admin',
    'system'
);

-- ============================================================================
-- TABLES
-- ============================================================================

-- WireGuard Servers (for horizontal scaling)
-- Single server for now, but designed for multi-node
CREATE TABLE wg_servers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL UNIQUE,
    hostname TEXT NOT NULL,
    public_key TEXT NOT NULL,
    endpoint TEXT NOT NULL,              -- host:port (e.g., vpn.example.com:51820)
    internal_ip INET NOT NULL,           -- Server's internal IP (e.g., 10.0.0.1)
    ip_pool_cidr CIDR NOT NULL,          -- IP pool for clients (e.g., 10.0.0.0/24)
    ip_pool_start INET NOT NULL,         -- First allocatable IP (e.g., 10.0.0.2)
    ip_pool_end INET NOT NULL,           -- Last allocatable IP (e.g., 10.0.0.254)
    dns_servers TEXT[] DEFAULT ARRAY['1.1.1.1', '8.8.8.8'],
    allowed_ips TEXT DEFAULT '0.0.0.0/0, ::/0',  -- What clients can route through
    is_active BOOLEAN DEFAULT true,
    max_peers INTEGER DEFAULT 250,       -- Soft limit for load balancing
    current_peer_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

-- Time Slots (user's booking intent)
CREATE TABLE time_slots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    wg_server_id UUID REFERENCES wg_servers(id),
    
    -- Time bounds (always UTC)
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    
    -- Status tracking
    status slot_status NOT NULL DEFAULT 'scheduled',
    
    -- Metadata
    purpose TEXT,                        -- Optional: why user needs access
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    
    -- Constraints
    CONSTRAINT valid_time_range CHECK (end_time > start_time),
    CONSTRAINT reasonable_duration CHECK (end_time - start_time <= INTERVAL '24 hours'),
    CONSTRAINT min_duration CHECK (end_time - start_time >= INTERVAL '15 minutes')
);

-- VPN Sessions (enforcement state - one per slot)
CREATE TABLE vpn_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slot_id UUID NOT NULL UNIQUE REFERENCES time_slots(id) ON DELETE CASCADE,
    wg_server_id UUID NOT NULL REFERENCES wg_servers(id),
    
    -- WireGuard identity
    public_key TEXT NOT NULL,
    private_key_encrypted TEXT NOT NULL, -- Encrypted with app-level key
    
    -- Network assignment
    assigned_ip INET NOT NULL,
    
    -- Lifecycle state
    state session_state NOT NULL DEFAULT 'pending',
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT now(),
    activated_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL,     -- Copied from slot end_time for quick query
    revoked_at TIMESTAMPTZ,
    
    -- Revocation details
    revoke_reason TEXT,
    revoked_by UUID REFERENCES auth.users(id),
    
    -- Config delivery tracking
    config_downloaded_at TIMESTAMPTZ,
    
    -- Constraints
    CONSTRAINT unique_public_key UNIQUE (public_key),
    CONSTRAINT unique_ip_per_server UNIQUE (wg_server_id, assigned_ip)
);

-- IP Allocations (track IP pool usage)
CREATE TABLE ip_allocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    wg_server_id UUID NOT NULL REFERENCES wg_servers(id),
    ip_address INET NOT NULL,
    session_id UUID REFERENCES vpn_sessions(id) ON DELETE SET NULL,
    
    -- Lifecycle
    allocated_at TIMESTAMPTZ DEFAULT now(),
    released_at TIMESTAMPTZ,
    
    -- Prevent same IP allocated twice on same server
    CONSTRAINT unique_ip_allocation UNIQUE (wg_server_id, ip_address)
);

-- Audit Logs (append-only)
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Actor information
    actor_id UUID,                       -- NULL for system actions
    actor_type actor_type NOT NULL,
    
    -- Action details
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,         -- 'slot', 'session', 'server'
    resource_id UUID,
    
    -- Context
    metadata JSONB DEFAULT '{}',
    ip_address INET,
    user_agent TEXT,
    
    -- Timestamp (immutable)
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Scheduler Lock (for single-leader scheduler)
CREATE TABLE scheduler_locks (
    lock_name TEXT PRIMARY KEY,
    holder_id TEXT NOT NULL,             -- Unique ID of the scheduler instance
    acquired_at TIMESTAMPTZ DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    heartbeat_at TIMESTAMPTZ DEFAULT now()
);

-- ============================================================================
-- INDEXES
-- ============================================================================

-- Time slot queries
CREATE INDEX idx_slots_user_status 
    ON time_slots(user_id, status);

CREATE INDEX idx_slots_pending_activation 
    ON time_slots(start_time) 
    WHERE status = 'scheduled';

CREATE INDEX idx_slots_pending_expiry 
    ON time_slots(end_time) 
    WHERE status = 'active';

CREATE INDEX idx_slots_server 
    ON time_slots(wg_server_id);

-- VPN session queries
CREATE INDEX idx_sessions_state 
    ON vpn_sessions(state);

CREATE INDEX idx_sessions_expires 
    ON vpn_sessions(expires_at) 
    WHERE state = 'active';

CREATE INDEX idx_sessions_public_key 
    ON vpn_sessions(public_key);

CREATE INDEX idx_sessions_server_state 
    ON vpn_sessions(wg_server_id, state);

-- IP allocation queries
CREATE INDEX idx_ip_allocations_available 
    ON ip_allocations(wg_server_id, ip_address) 
    WHERE released_at IS NOT NULL OR session_id IS NULL;

-- Audit log queries
CREATE INDEX idx_audit_actor 
    ON audit_logs(actor_id, created_at DESC);

CREATE INDEX idx_audit_resource 
    ON audit_logs(resource_type, resource_id, created_at DESC);

CREATE INDEX idx_audit_action 
    ON audit_logs(action, created_at DESC);

-- ============================================================================
-- FUNCTIONS
-- ============================================================================

-- Auto-update updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Allocate next available IP from server pool
CREATE OR REPLACE FUNCTION allocate_ip(
    p_server_id UUID,
    p_session_id UUID
) RETURNS INET AS $$
DECLARE
    v_ip INET;
    v_pool_start INET;
    v_pool_end INET;
BEGIN
    -- Get server pool bounds
    SELECT ip_pool_start, ip_pool_end 
    INTO v_pool_start, v_pool_end
    FROM wg_servers 
    WHERE id = p_server_id;
    
    -- Try to reuse a released IP first
    SELECT ip_address INTO v_ip
    FROM ip_allocations
    WHERE wg_server_id = p_server_id
      AND (released_at IS NOT NULL OR session_id IS NULL)
    ORDER BY released_at ASC NULLS LAST
    LIMIT 1
    FOR UPDATE SKIP LOCKED;
    
    IF v_ip IS NOT NULL THEN
        -- Reuse existing allocation
        UPDATE ip_allocations
        SET session_id = p_session_id,
            allocated_at = now(),
            released_at = NULL
        WHERE wg_server_id = p_server_id AND ip_address = v_ip;
        
        RETURN v_ip;
    END IF;
    
    -- Find next unallocated IP in pool
    SELECT (v_pool_start + s.i)::INET INTO v_ip
    FROM generate_series(0, (v_pool_end - v_pool_start)::INTEGER) AS s(i)
    WHERE NOT EXISTS (
        SELECT 1 FROM ip_allocations 
        WHERE wg_server_id = p_server_id 
          AND ip_address = (v_pool_start + s.i)::INET
    )
    LIMIT 1;
    
    IF v_ip IS NULL THEN
        RAISE EXCEPTION 'No available IPs in pool for server %', p_server_id;
    END IF;
    
    -- Create new allocation
    INSERT INTO ip_allocations (wg_server_id, ip_address, session_id)
    VALUES (p_server_id, v_ip, p_session_id);
    
    -- Update server peer count
    UPDATE wg_servers 
    SET current_peer_count = current_peer_count + 1
    WHERE id = p_server_id;
    
    RETURN v_ip;
END;
$$ LANGUAGE plpgsql;

-- Release IP allocation
CREATE OR REPLACE FUNCTION release_ip(p_session_id UUID) RETURNS VOID AS $$
DECLARE
    v_server_id UUID;
BEGIN
    SELECT wg_server_id INTO v_server_id
    FROM ip_allocations
    WHERE session_id = p_session_id;
    
    UPDATE ip_allocations
    SET released_at = now(),
        session_id = NULL
    WHERE session_id = p_session_id;
    
    IF v_server_id IS NOT NULL THEN
        UPDATE wg_servers 
        SET current_peer_count = GREATEST(0, current_peer_count - 1)
        WHERE id = v_server_id;
    END IF;
END;
$$ LANGUAGE plpgsql;

-- Check if user has role
CREATE OR REPLACE FUNCTION user_has_role(p_role TEXT) RETURNS BOOLEAN AS $$
BEGIN
    RETURN EXISTS (
        SELECT 1 FROM auth.users 
        WHERE id = auth.uid() 
          AND (raw_user_meta_data->>'role' = p_role 
               OR raw_app_meta_data->>'role' = p_role)
    );
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Acquire scheduler lock (single-leader pattern)
CREATE OR REPLACE FUNCTION acquire_scheduler_lock(
    p_lock_name TEXT,
    p_holder_id TEXT,
    p_ttl_seconds INTEGER DEFAULT 60
) RETURNS BOOLEAN AS $$
DECLARE
    v_acquired BOOLEAN := FALSE;
BEGIN
    -- Try to insert or update if expired
    INSERT INTO scheduler_locks (lock_name, holder_id, expires_at)
    VALUES (p_lock_name, p_holder_id, now() + (p_ttl_seconds || ' seconds')::INTERVAL)
    ON CONFLICT (lock_name) DO UPDATE
    SET holder_id = p_holder_id,
        acquired_at = now(),
        expires_at = now() + (p_ttl_seconds || ' seconds')::INTERVAL,
        heartbeat_at = now()
    WHERE scheduler_locks.expires_at < now()
       OR scheduler_locks.holder_id = p_holder_id;
    
    -- Check if we hold the lock
    SELECT holder_id = p_holder_id INTO v_acquired
    FROM scheduler_locks
    WHERE lock_name = p_lock_name;
    
    RETURN COALESCE(v_acquired, FALSE);
END;
$$ LANGUAGE plpgsql;

-- Refresh scheduler lock heartbeat
CREATE OR REPLACE FUNCTION refresh_scheduler_lock(
    p_lock_name TEXT,
    p_holder_id TEXT,
    p_ttl_seconds INTEGER DEFAULT 60
) RETURNS BOOLEAN AS $$
BEGIN
    UPDATE scheduler_locks
    SET heartbeat_at = now(),
        expires_at = now() + (p_ttl_seconds || ' seconds')::INTERVAL
    WHERE lock_name = p_lock_name
      AND holder_id = p_holder_id;
    
    RETURN FOUND;
END;
$$ LANGUAGE plpgsql;

-- ============================================================================
-- TRIGGERS
-- ============================================================================

CREATE TRIGGER update_wg_servers_updated_at
    BEFORE UPDATE ON wg_servers
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER update_time_slots_updated_at
    BEFORE UPDATE ON time_slots
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

-- ============================================================================
-- ROW LEVEL SECURITY
-- ============================================================================

-- Enable RLS on all tables
ALTER TABLE wg_servers ENABLE ROW LEVEL SECURITY;
ALTER TABLE time_slots ENABLE ROW LEVEL SECURITY;
ALTER TABLE vpn_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE ip_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE scheduler_locks ENABLE ROW LEVEL SECURITY;

-- WG Servers: public read (for endpoint info), admin write
CREATE POLICY "Anyone can view active servers" 
    ON wg_servers FOR SELECT 
    USING (is_active = true);

CREATE POLICY "Admins can manage servers" 
    ON wg_servers FOR ALL 
    USING (user_has_role('admin'));

-- Time Slots: users own their slots, admins see all
CREATE POLICY "Users view own slots" 
    ON time_slots FOR SELECT 
    USING (auth.uid() = user_id);

CREATE POLICY "Users create own slots" 
    ON time_slots FOR INSERT 
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users update own pending slots" 
    ON time_slots FOR UPDATE 
    USING (auth.uid() = user_id AND status = 'scheduled');

CREATE POLICY "Users delete own pending slots" 
    ON time_slots FOR DELETE 
    USING (auth.uid() = user_id AND status = 'scheduled');

CREATE POLICY "Admins view all slots" 
    ON time_slots FOR SELECT 
    USING (user_has_role('admin'));

CREATE POLICY "Admins update all slots" 
    ON time_slots FOR UPDATE 
    USING (user_has_role('admin'));

-- VPN Sessions: users see own, admins see all
CREATE POLICY "Users view own sessions" 
    ON vpn_sessions FOR SELECT 
    USING (
        EXISTS (
            SELECT 1 FROM time_slots 
            WHERE time_slots.id = vpn_sessions.slot_id 
              AND time_slots.user_id = auth.uid()
        )
    );

CREATE POLICY "Admins view all sessions" 
    ON vpn_sessions FOR SELECT 
    USING (user_has_role('admin'));

CREATE POLICY "Admins update sessions" 
    ON vpn_sessions FOR UPDATE 
    USING (user_has_role('admin'));

-- IP Allocations: only service role
CREATE POLICY "Service role manages IPs" 
    ON ip_allocations FOR ALL 
    USING (auth.role() = 'service_role');

-- Audit Logs: append-only, admins read
CREATE POLICY "System inserts audit logs" 
    ON audit_logs FOR INSERT 
    WITH CHECK (true);

CREATE POLICY "Admins view audit logs" 
    ON audit_logs FOR SELECT 
    USING (user_has_role('admin'));

-- No UPDATE or DELETE on audit_logs (append-only)

-- Scheduler Locks: service role only
CREATE POLICY "Service role manages locks" 
    ON scheduler_locks FOR ALL 
    USING (auth.role() = 'service_role');

-- ============================================================================
-- DEFAULT DATA
-- ============================================================================

-- Insert a default WireGuard server (update these values for your setup)
INSERT INTO wg_servers (
    name,
    hostname,
    public_key,
    endpoint,
    internal_ip,
    ip_pool_cidr,
    ip_pool_start,
    ip_pool_end
) VALUES (
    'primary',
    'vpn.example.com',
    'SERVER_PUBLIC_KEY_PLACEHOLDER',
    'vpn.example.com:51820',
    '10.0.0.1',
    '10.0.0.0/24',
    '10.0.0.2',
    '10.0.0.254'
);

-- ============================================================================
-- COMMENTS
-- ============================================================================

COMMENT ON TABLE wg_servers IS 'WireGuard server nodes for VPN access';
COMMENT ON TABLE time_slots IS 'User booking intent for VPN access time windows';
COMMENT ON TABLE vpn_sessions IS 'Active VPN sessions with WireGuard peer configuration';
COMMENT ON TABLE ip_allocations IS 'IP address pool management per WireGuard server';
COMMENT ON TABLE audit_logs IS 'Immutable audit trail for all system actions';
COMMENT ON TABLE scheduler_locks IS 'Distributed lock for single-leader scheduler pattern';

COMMENT ON FUNCTION allocate_ip IS 'Atomically allocate next available IP from server pool';
COMMENT ON FUNCTION release_ip IS 'Release IP allocation when session ends';
COMMENT ON FUNCTION acquire_scheduler_lock IS 'Acquire distributed lock for scheduler leader election';
