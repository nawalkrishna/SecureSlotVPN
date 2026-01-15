"""
Database Queries

Centralized SQL queries for type safety and maintainability.
"""

# =============================================================================
# WireGuard Servers
# =============================================================================

GET_SERVER_BY_ID = """
    SELECT * FROM wg_servers WHERE id = :server_id AND is_active = true
"""

GET_ACTIVE_SERVERS = """
    SELECT * FROM wg_servers WHERE is_active = true ORDER BY current_peer_count ASC
"""

GET_LEAST_LOADED_SERVER = """
    SELECT * FROM wg_servers 
    WHERE is_active = true 
      AND current_peer_count < max_peers
    ORDER BY current_peer_count ASC 
    LIMIT 1
"""

# =============================================================================
# Time Slots
# =============================================================================

CREATE_SLOT = """
    INSERT INTO time_slots (user_id, wg_server_id, start_time, end_time, purpose)
    VALUES (:user_id, :wg_server_id, :start_time, :end_time, :purpose)
    RETURNING *
"""

GET_SLOT_BY_ID = """
    SELECT * FROM time_slots WHERE id = :slot_id
"""

GET_USER_SLOTS = """
    SELECT ts.*, vs.state as session_state
    FROM time_slots ts
    LEFT JOIN vpn_sessions vs ON vs.slot_id = ts.id
    WHERE ts.user_id = :user_id
    ORDER BY ts.start_time DESC
    LIMIT :limit OFFSET :offset
"""

GET_USER_ACTIVE_SLOT = """
    SELECT * FROM time_slots 
    WHERE user_id = :user_id AND status = 'active'
    LIMIT 1
"""

GET_SLOTS_PENDING_ACTIVATION = """
    SELECT * FROM time_slots 
    WHERE status = 'scheduled' 
      AND start_time <= :now
      AND end_time > :now
    ORDER BY start_time ASC
    FOR UPDATE SKIP LOCKED
"""

GET_SLOTS_PENDING_EXPIRATION = """
    SELECT * FROM time_slots 
    WHERE status = 'active' 
      AND end_time <= :now
    ORDER BY end_time ASC
    FOR UPDATE SKIP LOCKED
"""

UPDATE_SLOT_STATUS = """
    UPDATE time_slots 
    SET status = :status, updated_at = now()
    WHERE id = :slot_id
    RETURNING *
"""

CANCEL_SLOT = """
    UPDATE time_slots 
    SET status = 'cancelled', updated_at = now()
    WHERE id = :slot_id AND user_id = :user_id AND status = 'scheduled'
    RETURNING *
"""

COUNT_USER_SLOTS_TODAY = """
    SELECT COUNT(*) as count FROM time_slots 
    WHERE user_id = :user_id 
      AND created_at >= :today_start
      AND created_at < :today_end
      AND status != 'cancelled'
"""

CHECK_SLOT_OVERLAP = """
    SELECT EXISTS (
        SELECT 1 FROM time_slots 
        WHERE user_id = :user_id 
          AND status IN ('scheduled', 'active')
          AND (
              (start_time <= :start_time AND end_time > :start_time) OR
              (start_time < :end_time AND end_time >= :end_time) OR
              (start_time >= :start_time AND end_time <= :end_time)
          )
    ) as has_overlap
"""

# Admin queries
GET_ALL_SLOTS = """
    SELECT ts.*, u.email as user_email
    FROM time_slots ts
    JOIN auth.users u ON u.id = ts.user_id
    ORDER BY ts.created_at DESC
    LIMIT :limit OFFSET :offset
"""

GET_ALL_ACTIVE_SLOTS = """
    SELECT ts.*, u.email as user_email
    FROM time_slots ts
    JOIN auth.users u ON u.id = ts.user_id
    WHERE ts.status = 'active'
    ORDER BY ts.end_time ASC
"""

# =============================================================================
# VPN Sessions
# =============================================================================

CREATE_SESSION = """
    INSERT INTO vpn_sessions (
        slot_id, wg_server_id, public_key, private_key_encrypted,
        assigned_ip, state, expires_at
    )
    VALUES (
        :slot_id, :wg_server_id, :public_key, :private_key_encrypted,
        :assigned_ip, 'pending', :expires_at
    )
    RETURNING *
"""

GET_SESSION_BY_ID = """
    SELECT * FROM vpn_sessions WHERE id = :session_id
"""

GET_SESSION_BY_SLOT = """
    SELECT * FROM vpn_sessions WHERE slot_id = :slot_id
"""

GET_SESSION_BY_PUBLIC_KEY = """
    SELECT * FROM vpn_sessions WHERE public_key = :public_key
"""

GET_USER_ACTIVE_SESSION = """
    SELECT vs.* 
    FROM vpn_sessions vs
    JOIN time_slots ts ON ts.id = vs.slot_id
    WHERE ts.user_id = :user_id AND vs.state = 'active'
    LIMIT 1
"""

GET_ALL_ACTIVE_SESSIONS = """
    SELECT vs.*, ts.user_id, ts.start_time, ts.end_time
    FROM vpn_sessions vs
    JOIN time_slots ts ON ts.id = vs.slot_id
    WHERE vs.state = 'active'
"""

GET_ACTIVE_SESSIONS_FOR_SERVER = """
    SELECT vs.*, ts.user_id, ts.start_time, ts.end_time
    FROM vpn_sessions vs
    JOIN time_slots ts ON ts.id = vs.slot_id
    WHERE vs.wg_server_id = :server_id AND vs.state = 'active'
"""

ACTIVATE_SESSION = """
    UPDATE vpn_sessions 
    SET state = 'active', activated_at = now()
    WHERE id = :session_id
    RETURNING *
"""

REVOKE_SESSION = """
    UPDATE vpn_sessions 
    SET state = 'revoked', revoked_at = now(), revoke_reason = :reason, revoked_by = :revoked_by
    WHERE id = :session_id
    RETURNING *
"""

EXPIRE_SESSION = """
    UPDATE vpn_sessions 
    SET state = 'expired', revoked_at = now(), revoke_reason = 'slot_expired'
    WHERE id = :session_id
    RETURNING *
"""

UPDATE_CONFIG_DOWNLOADED = """
    UPDATE vpn_sessions SET config_downloaded_at = now() WHERE id = :session_id
"""

# =============================================================================
# IP Allocations
# =============================================================================

ALLOCATE_IP = """
    SELECT allocate_ip(:server_id, :session_id) as ip_address
"""

RELEASE_IP = """
    SELECT release_ip(:session_id)
"""

# =============================================================================
# Audit Logs
# =============================================================================

CREATE_AUDIT_LOG = """
    INSERT INTO audit_logs (actor_id, actor_type, action, resource_type, resource_id, metadata, ip_address, user_agent)
    VALUES (:actor_id, :actor_type, :action, :resource_type, :resource_id, :metadata, :ip_address, :user_agent)
    RETURNING id
"""

GET_AUDIT_LOGS = """
    SELECT * FROM audit_logs 
    ORDER BY created_at DESC
    LIMIT :limit OFFSET :offset
"""

GET_AUDIT_LOGS_FOR_RESOURCE = """
    SELECT * FROM audit_logs 
    WHERE resource_type = :resource_type AND resource_id = :resource_id
    ORDER BY created_at DESC
"""

GET_AUDIT_LOGS_FOR_ACTOR = """
    SELECT * FROM audit_logs 
    WHERE actor_id = :actor_id
    ORDER BY created_at DESC
    LIMIT :limit OFFSET :offset
"""

# =============================================================================
# Scheduler Locks
# =============================================================================

ACQUIRE_SCHEDULER_LOCK = """
    SELECT acquire_scheduler_lock(:lock_name, :holder_id, :ttl_seconds) as acquired
"""

REFRESH_SCHEDULER_LOCK = """
    SELECT refresh_scheduler_lock(:lock_name, :holder_id, :ttl_seconds) as refreshed
"""

RELEASE_SCHEDULER_LOCK = """
    DELETE FROM scheduler_locks WHERE lock_name = :lock_name AND holder_id = :holder_id
"""
