import { useState, useEffect } from 'react'
import { format, addHours } from 'date-fns'
import { slots, sessions } from '../lib/api'
import './Dashboard.css'

export default function Dashboard() {
    const [activeSession, setActiveSession] = useState(null)
    const [userSlots, setUserSlots] = useState([])
    const [loading, setLoading] = useState(true)
    const [error, setError] = useState('')
    const [showBooking, setShowBooking] = useState(false)

    // Booking form state
    const [startTime, setStartTime] = useState('')
    const [duration, setDuration] = useState('1')
    const [purpose, setPurpose] = useState('')
    const [bookingLoading, setBookingLoading] = useState(false)

    useEffect(() => {
        loadData()
    }, [])

    const loadData = async () => {
        try {
            setLoading(true)
            const [activeData, slotsData] = await Promise.all([
                sessions.getActive(),
                slots.list(),
            ])
            setActiveSession(activeData.has_active_session ? activeData : null)
            setUserSlots(slotsData)
        } catch (err) {
            setError(err.message)
        } finally {
            setLoading(false)
        }
    }

    const handleBookSlot = async (e) => {
        e.preventDefault()
        setBookingLoading(true)
        setError('')

        try {
            const start = new Date(startTime)
            const end = addHours(start, parseInt(duration))

            await slots.create({
                start_time: start.toISOString(),
                end_time: end.toISOString(),
                purpose: purpose || null,
            })

            setShowBooking(false)
            setStartTime('')
            setDuration('1')
            setPurpose('')
            await loadData()
        } catch (err) {
            setError(err.message)
        } finally {
            setBookingLoading(false)
        }
    }

    const handleCancelSlot = async (slotId) => {
        if (!confirm('Cancel this slot?')) return

        try {
            await slots.cancel(slotId)
            await loadData()
        } catch (err) {
            setError(err.message)
        }
    }

    const downloadConfig = (config, sessionId) => {
        const blob = new Blob([config], { type: 'text/plain' })
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `wg-session-${sessionId}.conf`
        a.click()
        URL.revokeObjectURL(url)
    }

    const getStatusBadge = (status) => {
        const badges = {
            scheduled: 'badge-info',
            active: 'badge-success',
            expired: 'badge-warning',
            revoked: 'badge-error',
            cancelled: 'badge-error',
        }
        return badges[status] || 'badge-info'
    }

    if (loading) {
        return (
            <div className="container">
                <div className="loading-state">Loading...</div>
            </div>
        )
    }

    return (
        <div className="container dashboard">
            <header className="dashboard-header">
                <div>
                    <h1>VPN Access</h1>
                    <p>Book and manage your secure network access</p>
                </div>
                <button
                    className="btn btn-primary"
                    onClick={() => setShowBooking(!showBooking)}
                >
                    {showBooking ? 'Cancel' : '+ Book Slot'}
                </button>
            </header>

            {error && (
                <div className="alert alert-error mb-4">
                    {error}
                    <button onClick={() => setError('')} className="alert-close">&times;</button>
                </div>
            )}

            {/* Active Session */}
            {activeSession && activeSession.session && (
                <section className="active-session card-elevated animate-slide-up">
                    <div className="session-header">
                        <div>
                            <span className="badge badge-success">Active Session</span>
                            <h3>VPN Connected</h3>
                        </div>
                        <div className="session-timer">
                            <span className="timer-label">Time Remaining</span>
                            <span className="timer-value">
                                {Math.floor(activeSession.time_remaining_seconds / 60)} min
                            </span>
                        </div>
                    </div>

                    <div className="session-details">
                        <div className="detail-item">
                            <span className="detail-label">IP Address</span>
                            <span className="detail-value">{activeSession.session.assigned_ip}</span>
                        </div>
                        <div className="detail-item">
                            <span className="detail-label">Expires</span>
                            <span className="detail-value">
                                {format(new Date(activeSession.session.expires_at), 'MMM d, h:mm a')}
                            </span>
                        </div>
                    </div>

                    <div className="session-actions">
                        <button
                            className="btn btn-secondary"
                            onClick={() => downloadConfig(activeSession.session.config, activeSession.session.id)}
                        >
                            Download Config
                        </button>
                        <button
                            className="btn btn-ghost"
                            onClick={() => {
                                const qrWindow = window.open('', '_blank')
                                qrWindow.document.write(`
                  <html>
                    <head><title>WireGuard QR Code</title></head>
                    <body style="display:flex;justify-content:center;align-items:center;min-height:100vh;background:#111;">
                      <img src="data:image/png;base64,${activeSession.session.qr_code}" alt="QR Code" />
                    </body>
                  </html>
                `)
                            }}
                        >
                            Show QR Code
                        </button>
                    </div>
                </section>
            )}

            {/* Booking Form */}
            {showBooking && (
                <section className="booking-form card animate-slide-up">
                    <h3>Book VPN Access</h3>
                    <form onSubmit={handleBookSlot}>
                        <div className="form-row">
                            <div className="input-group">
                                <label htmlFor="startTime">Start Time</label>
                                <input
                                    type="datetime-local"
                                    id="startTime"
                                    className="input"
                                    value={startTime}
                                    onChange={(e) => setStartTime(e.target.value)}
                                    min={format(new Date(), "yyyy-MM-dd'T'HH:mm")}
                                    required
                                />
                            </div>
                            <div className="input-group">
                                <label htmlFor="duration">Duration</label>
                                <select
                                    id="duration"
                                    className="input"
                                    value={duration}
                                    onChange={(e) => setDuration(e.target.value)}
                                >
                                    <option value="0.25">15 minutes</option>
                                    <option value="0.5">30 minutes</option>
                                    <option value="1">1 hour</option>
                                    <option value="2">2 hours</option>
                                    <option value="4">4 hours</option>
                                    <option value="8">8 hours</option>
                                    <option value="24">24 hours</option>
                                </select>
                            </div>
                        </div>
                        <div className="input-group">
                            <label htmlFor="purpose">Purpose (optional)</label>
                            <input
                                type="text"
                                id="purpose"
                                className="input"
                                value={purpose}
                                onChange={(e) => setPurpose(e.target.value)}
                                placeholder="Lab access, development, etc."
                            />
                        </div>
                        <button
                            type="submit"
                            className="btn btn-primary"
                            disabled={bookingLoading}
                        >
                            {bookingLoading ? 'Booking...' : 'Book Slot'}
                        </button>
                    </form>
                </section>
            )}

            {/* Slots List */}
            <section className="slots-section">
                <h2>Your Bookings</h2>
                {userSlots.length === 0 ? (
                    <div className="empty-state card">
                        <p>No bookings yet. Book a slot to get started!</p>
                    </div>
                ) : (
                    <div className="slots-grid">
                        {userSlots.map((slot) => (
                            <div key={slot.id} className="slot-card card">
                                <div className="slot-header">
                                    <span className={`badge ${getStatusBadge(slot.status)}`}>
                                        {slot.status}
                                    </span>
                                    {slot.status === 'scheduled' && (
                                        <button
                                            className="btn btn-ghost btn-sm"
                                            onClick={() => handleCancelSlot(slot.id)}
                                        >
                                            Cancel
                                        </button>
                                    )}
                                </div>
                                <div className="slot-time">
                                    <div className="time-range">
                                        <span>{format(new Date(slot.start_time), 'MMM d, h:mm a')}</span>
                                        <span className="time-arrow">→</span>
                                        <span>{format(new Date(slot.end_time), 'h:mm a')}</span>
                                    </div>
                                </div>
                                {slot.purpose && (
                                    <p className="slot-purpose">{slot.purpose}</p>
                                )}
                            </div>
                        ))}
                    </div>
                )}
            </section>
        </div>
    )
}
