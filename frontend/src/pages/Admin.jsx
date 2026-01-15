import { useState, useEffect } from 'react'
import { format } from 'date-fns'
import { admin } from '../lib/api'
import './Admin.css'

export default function Admin() {
    const [activeTab, setActiveTab] = useState('sessions')
    const [sessions, setSessions] = useState([])
    const [allSlots, setAllSlots] = useState([])
    const [auditLogs, setAuditLogs] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')

    const [revokeModal, setRevokeModal] = useState(null)
    const [revokeReason, setRevokeReason] = useState('')
    const [revokeLoading, setRevokeLoading] = useState(false)

    useEffect(() => {
        loadData()
    }, [activeTab])

    const loadData = async () => {
        setLoading(true)
        setError('')

        try {
            switch (activeTab) {
                case 'sessions':
                    const sessionsData = await admin.listActiveSessions()
                    setSessions(sessionsData)
                    break
                case 'slots':
                    const slotsData = await admin.listSlots()
                    setAllSlots(slotsData)
                    break
                case 'audit':
                    const logsData = await admin.getAuditLogs()
                    setAuditLogs(logsData)
                    break
            }
        } catch (err) {
            setError(err.message)
        } finally {
            setLoading(false)
        }
    }

    const handleRevoke = async () => {
        if (!revokeModal || !revokeReason.trim()) return

        setRevokeLoading(true)
        try {
            await admin.revokeSession(revokeModal.id, revokeReason)
            setRevokeModal(null)
            setRevokeReason('')
            await loadData()
        } catch (err) {
            setError(err.message)
        } finally {
            setRevokeLoading(false)
        }
    }

    const getStatusBadge = (status) => {
        const badges = {
            scheduled: 'badge-info',
            active: 'badge-success',
            expired: 'badge-warning',
            revoked: 'badge-error',
            pending: 'badge-info',
        }
        return badges[status] || 'badge-info'
    }

    return (
        <div className="container admin-page">
            <header className="admin-header">
                <h1>Admin Dashboard</h1>
                <p>Manage VPN sessions and monitor system activity</p>
            </header>

            {error && (
                <div className="alert alert-error mb-4">
                    {error}
                </div>
            )}

            <div className="admin-tabs">
                <button
                    className={`tab ${activeTab === 'sessions' ? 'active' : ''}`}
                    onClick={() => setActiveTab('sessions')}
                >
                    Active Sessions
                </button>
                <button
                    className={`tab ${activeTab === 'slots' ? 'active' : ''}`}
                    onClick={() => setActiveTab('slots')}
                >
                    All Slots
                </button>
                <button
                    className={`tab ${activeTab === 'audit' ? 'active' : ''}`}
                    onClick={() => setActiveTab('audit')}
                >
                    Audit Logs
                </button>
            </div>

            <div className="admin-content card">
                {loading ? (
                    <div className="loading-state">Loading...</div>
                ) : (
                    <>
                        {/* Active Sessions */}
                        {activeTab === 'sessions' && (
                            <div className="table-container">
                                {sessions.length === 0 ? (
                                    <p className="empty-message">No active sessions</p>
                                ) : (
                                    <table className="data-table">
                                        <thead>
                                            <tr>
                                                <th>User</th>
                                                <th>IP Address</th>
                                                <th>State</th>
                                                <th>Expires</th>
                                                <th>Actions</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {sessions.map((session) => (
                                                <tr key={session.id}>
                                                    <td>{session.user_email || session.user_id}</td>
                                                    <td className="monospace">{session.assigned_ip}</td>
                                                    <td>
                                                        <span className={`badge ${getStatusBadge(session.state)}`}>
                                                            {session.state}
                                                        </span>
                                                    </td>
                                                    <td>{format(new Date(session.expires_at), 'MMM d, h:mm a')}</td>
                                                    <td>
                                                        <button
                                                            className="btn btn-danger btn-sm"
                                                            onClick={() => setRevokeModal(session)}
                                                        >
                                                            Revoke
                                                        </button>
                                                    </td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                )}
                            </div>
                        )}

                        {/* All Slots */}
                        {activeTab === 'slots' && (
                            <div className="table-container">
                                {allSlots.length === 0 ? (
                                    <p className="empty-message">No slots found</p>
                                ) : (
                                    <table className="data-table">
                                        <thead>
                                            <tr>
                                                <th>User</th>
                                                <th>Status</th>
                                                <th>Start</th>
                                                <th>End</th>
                                                <th>Purpose</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {allSlots.map((slot) => (
                                                <tr key={slot.id}>
                                                    <td>{slot.user_email || slot.user_id}</td>
                                                    <td>
                                                        <span className={`badge ${getStatusBadge(slot.status)}`}>
                                                            {slot.status}
                                                        </span>
                                                    </td>
                                                    <td>{format(new Date(slot.start_time), 'MMM d, h:mm a')}</td>
                                                    <td>{format(new Date(slot.end_time), 'h:mm a')}</td>
                                                    <td>{slot.purpose || '-'}</td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                )}
                            </div>
                        )}

                        {/* Audit Logs */}
                        {activeTab === 'audit' && (
                            <div className="table-container">
                                {auditLogs.length === 0 ? (
                                    <p className="empty-message">No audit logs</p>
                                ) : (
                                    <table className="data-table">
                                        <thead>
                                            <tr>
                                                <th>Time</th>
                                                <th>Actor</th>
                                                <th>Action</th>
                                                <th>Resource</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {auditLogs.map((log) => (
                                                <tr key={log.id}>
                                                    <td>{format(new Date(log.created_at), 'MMM d, h:mm:ss a')}</td>
                                                    <td>
                                                        <span className={`badge badge-${log.actor_type === 'admin' ? 'warning' : log.actor_type === 'system' ? 'info' : 'success'}`}>
                                                            {log.actor_type}
                                                        </span>
                                                    </td>
                                                    <td>{log.action}</td>
                                                    <td>{log.resource_type}</td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                )}
                            </div>
                        )}
                    </>
                )}
            </div>

            {/* Revoke Modal */}
            {revokeModal && (
                <div className="modal-overlay" onClick={() => setRevokeModal(null)}>
                    <div className="modal" onClick={(e) => e.stopPropagation()}>
                        <h3>Revoke Session</h3>
                        <p>This will immediately disconnect the user.</p>

                        <div className="input-group">
                            <label htmlFor="revokeReason">Reason</label>
                            <input
                                type="text"
                                id="revokeReason"
                                className="input"
                                value={revokeReason}
                                onChange={(e) => setRevokeReason(e.target.value)}
                                placeholder="Policy violation, security concern, etc."
                                required
                            />
                        </div>

                        <div className="modal-actions">
                            <button
                                className="btn btn-secondary"
                                onClick={() => setRevokeModal(null)}
                            >
                                Cancel
                            </button>
                            <button
                                className="btn btn-danger"
                                onClick={handleRevoke}
                                disabled={!revokeReason.trim() || revokeLoading}
                            >
                                {revokeLoading ? 'Revoking...' : 'Revoke Session'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}
