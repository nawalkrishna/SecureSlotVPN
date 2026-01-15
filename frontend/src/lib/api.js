import { supabase } from './supabase'

const API_BASE = import.meta.env.VITE_API_URL || '/api'

/**
 * Make an authenticated API request
 */
async function apiRequest(endpoint, options = {}) {
    const { data: { session } } = await supabase.auth.getSession()

    if (!session) {
        throw new Error('Not authenticated')
    }

    const url = `${API_BASE}${endpoint}`

    const response = await fetch(url, {
        ...options,
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${session.access_token}`,
            ...options.headers,
        },
    })

    if (!response.ok) {
        const error = await response.json().catch(() => ({ detail: 'Request failed' }))
        throw new Error(error.detail || `HTTP ${response.status}`)
    }

    // Handle empty responses
    const text = await response.text()
    return text ? JSON.parse(text) : null
}

// Slots API
export const slots = {
    list: (limit = 20, offset = 0) =>
        apiRequest(`/slots?limit=${limit}&offset=${offset}`),

    getActive: () =>
        apiRequest('/slots/active'),

    get: (id) =>
        apiRequest(`/slots/${id}`),

    create: (data) =>
        apiRequest('/slots', {
            method: 'POST',
            body: JSON.stringify(data),
        }),

    cancel: (id) =>
        apiRequest(`/slots/${id}`, { method: 'DELETE' }),
}

// Sessions API
export const sessions = {
    getActive: () =>
        apiRequest('/sessions/active'),

    get: (id) =>
        apiRequest(`/sessions/${id}`),

    getConfig: async (id) => {
        const { data: { session } } = await supabase.auth.getSession()

        const response = await fetch(`${API_BASE}/sessions/${id}/config`, {
            headers: {
                'Authorization': `Bearer ${session.access_token}`,
            },
        })

        if (!response.ok) throw new Error('Failed to get config')
        return response.text()
    },

    getQR: (id) =>
        apiRequest(`/sessions/${id}/qr`),
}

// Admin API
export const admin = {
    listSlots: (limit = 50, offset = 0) =>
        apiRequest(`/admin/slots?limit=${limit}&offset=${offset}`),

    listActiveSessions: () =>
        apiRequest('/admin/sessions'),

    revokeSession: (id, reason) =>
        apiRequest(`/admin/sessions/${id}/revoke`, {
            method: 'POST',
            body: JSON.stringify({ reason }),
        }),

    getAuditLogs: (limit = 100, offset = 0) =>
        apiRequest(`/admin/audit?limit=${limit}&offset=${offset}`),
}
