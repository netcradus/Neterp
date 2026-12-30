import { useEffect, useMemo, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const MONTHS = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]

function pad(n) {
  return String(n).padStart(2, '0')
}

function toDateKey(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

function toDatetimeLocalValue(d) {
  return `${toDateKey(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function parseServerDate(str) {
  if (!str) return null
  const normalized = String(str).replace(' ', 'T').slice(0, 19)
  const d = new Date(normalized)
  return Number.isNaN(d.getTime()) ? null : d
}

function eventTouchesDate(ev, dateKey) {
  const start = parseServerDate(ev.starts_on)
  if (!start) return false
  const end = parseServerDate(ev.ends_on) || start
  const startKey = toDateKey(start)
  const endKey = toDateKey(end)
  return dateKey >= startKey && dateKey <= endKey
}

function formatTimeRange(ev) {
  if (ev.all_day) return 'All day'
  const start = parseServerDate(ev.starts_on)
  const end = parseServerDate(ev.ends_on)
  if (!start) return ''
  const fmt = (d) => d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  return end ? `${fmt(start)} – ${fmt(end)}` : fmt(start)
}

function startOfWeek(d) {
  const out = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  out.setDate(out.getDate() - out.getDay())
  return out
}

function buildMonthGrid(anchor) {
  const first = new Date(anchor.getFullYear(), anchor.getMonth(), 1)
  const start = startOfWeek(first)
  const days = []
  for (let i = 0; i < 42; i += 1) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    days.push(d)
  }
  return days
}

function buildWeekDays(anchor) {
  const start = startOfWeek(anchor)
  return Array.from({ length: 7 }, (_, i) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + i))
}

function defaultFormForDate(dateObj, currentUser) {
  const base = dateObj ? new Date(dateObj) : new Date()
  const start = new Date(base.getFullYear(), base.getMonth(), base.getDate(), 10, 0)
  const end = new Date(base.getFullYear(), base.getMonth(), base.getDate(), 11, 0)
  return {
    subject: '',
    event_type: 'Public',
    event_category: 'Meeting',
    starts_on: toDatetimeLocalValue(start),
    ends_on: toDatetimeLocalValue(end),
    all_day: false,
    status: 'Open',
    location: '',
    description: '',
    send_reminder: true,
    participants: currentUser ? [currentUser] : [],
  }
}

export function CalendarPage({ notify, currentUser, initialEventId = '', onClearRouteParam }) {
  const [viewMode, setViewMode] = useState('month') // month | week | day | list
  const [anchor, setAnchor] = useState(() => new Date())
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  const [modalOpen, setModalOpen] = useState(false)
  const [editingEvent, setEditingEvent] = useState(null)
  const [readOnlyMode, setReadOnlyMode] = useState(false)
  const [form, setForm] = useState(() => defaultFormForDate(new Date(), currentUser))
  const [participantSearch, setParticipantSearch] = useState('')
  const [formError, setFormError] = useState('')
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [rsvping, setRsvping] = useState(false)
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => clearTimeout(t)
  }, [search])

  const rangeBounds = useMemo(() => {
    if (viewMode === 'month') {
      const days = buildMonthGrid(anchor)
      return { start_date: toDateKey(days[0]), end_date: toDateKey(days[41]), days }
    }
    if (viewMode === 'week') {
      const days = buildWeekDays(anchor)
      return { start_date: toDateKey(days[0]), end_date: toDateKey(days[6]), days }
    }
    if (viewMode === 'day') {
      const key = toDateKey(anchor)
      return { start_date: key, end_date: key, days: [new Date(anchor.getFullYear(), anchor.getMonth(), anchor.getDate())] }
    }
    return { start_date: '', end_date: '', days: [] }
  }, [viewMode, anchor])

  const query = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.workspace.get_workspace_items', {
        module: 'calendar',
        limit: 100,
        start_date: rangeBounds.start_date,
        end_date: rangeBounds.end_date,
        event_type: typeFilter,
        status: statusFilter,
        search: debouncedSearch,
      }),
    [rangeBounds.start_date, rangeBounds.end_date, typeFilter, statusFilter, debouncedSearch],
  )

  const events = useMemo(() => query.data?.rows || [], [query.data])
  const perms = query.data?.permissions || { read: 1, write: 0, create: 0, delete: 0 }
  const reloadQuery = query.reload

  // Refresh live events on tab focus and periodically when modal is closed.
  useEffect(() => {
    const refresh = () => {
      if (!modalOpen && document.visibilityState === 'visible') reloadQuery()
    }
    const timer = setInterval(refresh, 30000)
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', refresh)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [modalOpen, reloadQuery])

  // Open deep-linked event (#calendar/EV00002) automatically.
  useEffect(() => {
    if (!initialEventId) return
    const existing = events.find((ev) => ev.name === initialEventId)
    const openFromRow = (ev) => {
      const start = parseServerDate(ev.starts_on)
      const end = parseServerDate(ev.ends_on)
      if (start) setAnchor(start)
      setEditingEvent(ev)
      setReadOnlyMode(!ev.can_edit)
      setForm({
        subject: ev.subject || '',
        event_type: ev.event_type || 'Public',
        event_category: ev.event_category || 'Event',
        starts_on: start ? toDatetimeLocalValue(start) : '',
        ends_on: end ? toDatetimeLocalValue(end) : '',
        all_day: Boolean(ev.all_day),
        status: ev.status || 'Open',
        location: ev.location || '',
        description: ev.description || '',
        send_reminder: Boolean(ev.send_reminder),
        participants: (ev.participants || []).map((p) => p.user),
      })
      setParticipantSearch('')
      setFormError('')
      setConfirmDeleteOpen(false)
      setModalOpen(true)
      onClearRouteParam?.()
    }
    if (existing) {
      openFromRow(existing)
      return
    }
    let active = true
    apiGet('netryx.tenant_api.workspace.get_workspace_items', { module: 'calendar', limit: 100 })
      .then((res) => {
        if (!active) return
        const found = (res?.rows || []).find((ev) => ev.name === initialEventId)
        if (found) openFromRow(found)
        else {
          notify?.('That event could not be found or you do not have permission to view it.', 'error')
          onClearRouteParam?.()
        }
      })
      .catch(() => {
        if (active) onClearRouteParam?.()
      })
    return () => { active = false }
  }, [initialEventId, events, notify, onClearRouteParam])
  const canCreate = Boolean(perms.create)
  const assignableUsers = useMemo(() => query.data?.assignable_users || [], [query.data])
  const filteredUsers = useMemo(() => {
    const q = participantSearch.trim().toLowerCase()
    if (!q) return assignableUsers
    return assignableUsers.filter(
      (u) => (u.full_name || '').toLowerCase().includes(q) || (u.email || '').toLowerCase().includes(q),
    )
  }, [assignableUsers, participantSearch])

  const [todayKey] = useState(() => toDateKey(new Date()))

  const rangeLabel = useMemo(() => {
    if (viewMode === 'month') return `${MONTHS[anchor.getMonth()]} ${anchor.getFullYear()}`
    if (viewMode === 'week') {
      const first = rangeBounds.days[0]
      const last = rangeBounds.days[6]
      return `${first.toLocaleDateString([], { month: 'short', day: 'numeric' })} – ${last.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' })}`
    }
    if (viewMode === 'day') {
      return anchor.toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })
    }
    return 'All Upcoming & Recent Events'
  }, [viewMode, anchor, rangeBounds.days])

  const shiftAnchor = (dir) => {
    const next = new Date(anchor)
    if (viewMode === 'month') next.setMonth(next.getMonth() + dir)
    else if (viewMode === 'week') next.setDate(next.getDate() + dir * 7)
    else next.setDate(next.getDate() + dir)
    setAnchor(next)
  }

  const openCreateModal = (dateObj) => {
    if (!canCreate) return
    setEditingEvent(null)
    setReadOnlyMode(false)
    setForm(defaultFormForDate(dateObj || anchor, currentUser))
    setParticipantSearch('')
    setFormError('')
    setConfirmDeleteOpen(false)
    setModalOpen(true)
  }

  const openEventModal = (ev) => {
    const start = parseServerDate(ev.starts_on)
    const end = parseServerDate(ev.ends_on)
    setEditingEvent(ev)
    setReadOnlyMode(!ev.can_edit)
    setForm({
      subject: ev.subject || '',
      event_type: ev.event_type || 'Public',
      event_category: ev.event_category || 'Event',
      starts_on: start ? toDatetimeLocalValue(start) : '',
      ends_on: end ? toDatetimeLocalValue(end) : '',
      all_day: Boolean(ev.all_day),
      status: ev.status || 'Open',
      location: ev.location || '',
      description: ev.description || '',
      send_reminder: Boolean(ev.send_reminder),
      participants: (ev.participants || []).map((p) => p.user),
    })
    setParticipantSearch('')
    setFormError('')
    setConfirmDeleteOpen(false)
    setModalOpen(true)
  }

  const toggleParticipant = (uid) => {
    if (readOnlyMode) return
    setForm((prev) => {
      const exists = prev.participants.includes(uid)
      return {
        ...prev,
        participants: exists ? prev.participants.filter((x) => x !== uid) : [...prev.participants, uid],
      }
    })
  }

  const handleSave = async (e) => {
    e.preventDefault()
    if (readOnlyMode) return
    setFormError('')
    if (!form.subject.trim()) {
      setFormError('Event subject is required.')
      return
    }
    if (!form.starts_on) {
      setFormError('Start date and time are required.')
      return
    }
    const startVal = form.all_day ? form.starts_on.slice(0, 10) : form.starts_on
    const endVal = form.ends_on ? (form.all_day ? form.ends_on.slice(0, 10) : form.ends_on) : ''
    if (endVal && new Date(endVal) < new Date(startVal)) {
      setFormError('End date and time cannot be before start date and time.')
      return
    }

    setSaving(true)
    try {
      await apiPost('netryx.tenant_api.workspace.save_event', {
        name: editingEvent?.name || null,
        subject: form.subject.trim(),
        event_type: form.event_type,
        event_category: form.event_category,
        starts_on: startVal,
        ends_on: endVal || null,
        all_day: form.all_day ? 1 : 0,
        status: form.status,
        location: form.location.trim(),
        description: form.description.trim(),
        send_reminder: form.send_reminder ? 1 : 0,
        participants: JSON.stringify(form.participants),
      })
      notify?.(editingEvent ? 'Event updated.' : 'Event created.', 'success')
      setModalOpen(false)
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to save event.')
    } finally {
      setSaving(false)
    }
  }

  const handleCancelEvent = async () => {
    if (!editingEvent?.can_edit) return
    setSaving(true)
    setFormError('')
    try {
      await apiPost('netryx.tenant_api.workspace.save_event', {
        name: editingEvent.name,
        subject: form.subject.trim() || editingEvent.subject,
        event_type: form.event_type,
        event_category: form.event_category,
        starts_on: form.all_day ? form.starts_on.slice(0, 10) : form.starts_on,
        ends_on: form.ends_on ? (form.all_day ? form.ends_on.slice(0, 10) : form.ends_on) : null,
        all_day: form.all_day ? 1 : 0,
        status: 'Cancelled',
        location: form.location.trim(),
        description: form.description.trim(),
        send_reminder: form.send_reminder ? 1 : 0,
        participants: JSON.stringify(form.participants),
      })
      notify?.('Event cancelled.', 'success')
      setModalOpen(false)
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to cancel event.')
    } finally {
      setSaving(false)
    }
  }

  const handleRsvp = async (attending) => {
    if (!editingEvent) return
    setRsvping(true)
    setFormError('')
    try {
      await apiPost('netryx.tenant_api.workspace.respond_to_event_invitation', {
        name: editingEvent.name,
        attending,
      })
      setEditingEvent({ ...editingEvent, my_attending: attending })
      notify?.(`RSVP updated to ${attending}.`, 'success')
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to update RSVP.')
    } finally {
      setRsvping(false)
    }
  }

  const handleDeleteEvent = async () => {
    if (!editingEvent?.can_delete) return
    setDeleting(true)
    setFormError('')
    try {
      await apiPost('netryx.tenant_api.workspace.delete_event', { name: editingEvent.name })
      notify?.('Event deleted.', 'success')
      setConfirmDeleteOpen(false)
      setModalOpen(false)
      query.reload()
    } catch (err) {
      setFormError(err?.message || 'Unable to delete event.')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Workspace / Calendar</div>
          <h1>Calendar & Events</h1>
          <p className="nx-muted">Schedule meetings, calls, and tenant events backed directly by Frappe Event records.</p>
        </div>
        <div className="nx-row-actions">
          <button type="button" className="nx-btn" onClick={query.reload}>Refresh</button>
          {canCreate ? (
            <button type="button" className="nx-btn nx-btn-primary" onClick={() => openCreateModal(anchor)}>
              <Icon name="plus" size={16} />
              Create Event
            </button>
          ) : null}
        </div>
      </div>

      <div className="nx-card">
        <div className="nx-toolbar" style={{ flexWrap: 'wrap', justifyContent: 'space-between', gap: 10 }}>
          <div className="nx-row-actions" style={{ flexWrap: 'wrap' }}>
            {viewMode !== 'list' ? (
              <>
                <button type="button" className="nx-btn nx-btn-sm" onClick={() => shiftAnchor(-1)} aria-label="Previous">‹</button>
                <button type="button" className="nx-btn nx-btn-sm" onClick={() => setAnchor(new Date())}>Today</button>
                <button type="button" className="nx-btn nx-btn-sm" onClick={() => shiftAnchor(1)} aria-label="Next">›</button>
              </>
            ) : null}
            <strong style={{ fontSize: 15, marginLeft: 4 }}>{rangeLabel}</strong>
          </div>

          <div className="nx-row-actions" role="tablist" aria-label="Calendar view mode">
            {[['month', 'Month'], ['week', 'Week'], ['day', 'Day'], ['list', 'List']].map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={`nx-btn nx-btn-sm${viewMode === id ? ' nx-btn-primary' : ''}`}
                onClick={() => setViewMode(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="nx-toolbar" style={{ flexWrap: 'wrap', paddingTop: 0 }}>
          <div className="nx-search-box nx-flex-1">
            <Icon name="search" size={16} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search subject, location, description, or participant..."
            />
          </div>
          <select className="nx-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label="Filter by event type">
            <option value="">All types</option>
            <option value="Public">Public</option>
            <option value="Private">Private</option>
          </select>
          <select className="nx-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status">
            <option value="">All statuses</option>
            <option value="Open">Open</option>
            <option value="Completed">Completed</option>
            <option value="Closed">Closed</option>
            <option value="Cancelled">Cancelled</option>
          </select>
        </div>

        {query.loading ? (
          <div className="nx-loading-box">Loading calendar events...</div>
        ) : query.error ? (
          <div className="nx-error-banner">
            <span>{query.error}</span>
            <button type="button" className="nx-btn nx-btn-sm" onClick={query.reload}>Retry</button>
          </div>
        ) : query.data?.available === false ? (
          <EmptyState title="Calendar unavailable" description="The Event DocType is not installed on this site." />
        ) : viewMode === 'month' ? (
          <div className="nx-cal-grid-wrap">
            <div className="nx-cal-weekdays">
              {WEEKDAYS.map((w) => <div key={w} className="nx-cal-weekday">{w}</div>)}
            </div>
            <div className="nx-cal-month">
              {rangeBounds.days.map((d) => {
                const key = toDateKey(d)
                const isOther = d.getMonth() !== anchor.getMonth()
                const isToday = key === todayKey
                const dayEvents = events.filter((ev) => eventTouchesDate(ev, key))
                return (
                  <div
                    key={key}
                    className={`nx-cal-cell${isOther ? ' is-other' : ''}${isToday ? ' is-today' : ''}`}
                    onDoubleClick={() => canCreate && openCreateModal(d)}
                  >
                    <div className="nx-cal-cell-head">
                      <span className="nx-cal-daynum">{d.getDate()}</span>
                      {canCreate ? (
                        <button
                          type="button"
                          className="nx-cal-add-mini"
                          title={`Add event on ${key}`}
                          onClick={() => openCreateModal(d)}
                        >
                          +
                        </button>
                      ) : null}
                    </div>
                    <div className="nx-cal-pills">
                      {dayEvents.slice(0, 3).map((ev) => (
                        <button
                          key={ev.name}
                          type="button"
                          className={`nx-cal-pill${ev.status === 'Cancelled' ? ' is-cancelled' : ev.event_type === 'Private' ? ' is-private' : ''}`}
                          onClick={() => openEventModal(ev)}
                          title={`${ev.subject} (${formatTimeRange(ev)})`}
                        >
                          <span className="nx-cal-pill-time">{ev.all_day ? 'All day' : formatTimeRange(ev).split(' – ')[0]}</span>{' '}
                          {ev.subject}
                        </button>
                      ))}
                      {dayEvents.length > 3 ? (
                        <button
                          type="button"
                          className="nx-cal-more"
                          onClick={() => { setAnchor(d); setViewMode('day') }}
                        >
                          +{dayEvents.length - 3} more
                        </button>
                      ) : null}
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        ) : viewMode === 'week' ? (
          <div className="nx-cal-week">
            {rangeBounds.days.map((d) => {
              const key = toDateKey(d)
              const isToday = key === todayKey
              const dayEvents = events.filter((ev) => eventTouchesDate(ev, key))
              return (
                <div key={key} className={`nx-cal-week-col${isToday ? ' is-today' : ''}`}>
                  <div className="nx-cal-week-head">
                    <div>
                      <strong>{WEEKDAYS[d.getDay()]}</strong>{' '}
                      <span>{d.getDate()}</span>
                    </div>
                    {canCreate ? (
                      <button type="button" className="nx-cal-add-mini" onClick={() => openCreateModal(d)} title="Create event">+</button>
                    ) : null}
                  </div>
                  <div className="nx-cal-pills">
                    {dayEvents.length === 0 ? (
                      <div className="nx-muted" style={{ fontSize: 12, padding: '6px 2px' }}>No events</div>
                    ) : (
                      dayEvents.map((ev) => (
                        <button
                          key={ev.name}
                          type="button"
                          className={`nx-cal-pill nx-cal-pill-block${ev.status === 'Cancelled' ? ' is-cancelled' : ev.event_type === 'Private' ? ' is-private' : ''}`}
                          onClick={() => openEventModal(ev)}
                        >
                          <div className="nx-cal-pill-time">{formatTimeRange(ev)}</div>
                          <div><strong>{ev.subject}</strong></div>
                          {ev.location ? <div className="nx-cell-sub">{ev.location}</div> : null}
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        ) : viewMode === 'day' ? (
          events.length === 0 ? (
            <EmptyState
              title="No events on this day"
              description="Schedule a meeting, call, or event for this date."
              action={canCreate ? (
                <button type="button" className="nx-btn nx-btn-primary" onClick={() => openCreateModal(anchor)}>
                  Create Event
                </button>
              ) : null}
            />
          ) : (
            <div className="nx-cal-day-list">
              {events.map((ev) => (
                <div key={ev.name} className="nx-cal-day-card" onClick={() => openEventModal(ev)}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
                    <div>
                      <strong>{ev.subject}</strong>
                      <div className="nx-cell-sub">{formatTimeRange(ev)} · {ev.event_category} · {ev.event_type}</div>
                    </div>
                    <StatusBadge status={ev.status} />
                  </div>
                  {ev.description ? <div className="nx-muted" style={{ fontSize: 13, marginTop: 6 }}>{ev.description}</div> : null}
                  <div className="nx-cell-sub" style={{ marginTop: 6 }}>
                    Organizer: {ev.owner_name}
                    {ev.location ? ` · Location: ${ev.location}` : ''}
                    {ev.participants?.length ? ` · ${ev.participants.length} participant(s)` : ''}
                  </div>
                </div>
              ))}
            </div>
          )
        ) : events.length === 0 ? (
          <EmptyState
            title="No events found"
            description="Create your first calendar event to get started."
            action={canCreate ? (
              <button type="button" className="nx-btn nx-btn-primary" onClick={() => openCreateModal(new Date())}>
                Create Event
              </button>
            ) : null}
          />
        ) : (
          <div className="nx-table-wrap">
            <table className="nx-table">
              <thead>
                <tr>
                  <th>Subject</th>
                  <th>When</th>
                  <th>Type</th>
                  <th>Organizer</th>
                  <th>Participants</th>
                  <th>Status</th>
                  <th className="nx-align-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.name}>
                    <td>
                      <div className="nx-cell-main">{ev.subject}</div>
                      {ev.location ? (
                        <div className="nx-cell-sub">
                          {ev.is_meeting_link ? (
                            <a href={ev.location} target="_blank" rel="noreferrer" className="nx-link" onClick={(e) => e.stopPropagation()}>
                              {ev.location}
                            </a>
                          ) : ev.location}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <div>{ev.starts_on ? ev.starts_on.slice(0, 10) : '—'}</div>
                      <div className="nx-cell-sub">{formatTimeRange(ev)}</div>
                    </td>
                    <td>{ev.event_category} · {ev.event_type}</td>
                    <td>{ev.owner_name}</td>
                    <td>{ev.participants?.length ? ev.participants.map((p) => p.full_name).join(', ') : '—'}</td>
                    <td><StatusBadge status={ev.status} /></td>
                    <td className="nx-align-right">
                      <button type="button" className="nx-btn nx-btn-sm" onClick={() => openEventModal(ev)}>
                        {ev.can_edit ? 'Edit' : 'View'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={
          editingEvent
            ? (readOnlyMode ? `Event: ${editingEvent.subject}` : `Edit Event: ${editingEvent.subject}`)
            : 'Create Event'
        }
        subtitle={editingEvent ? `Organizer: ${editingEvent.owner_name}` : 'Schedule a tenant event or meeting.'}
      >
        <form onSubmit={handleSave} className="nx-form">
          {formError ? <div className="nx-error-banner">{formError}</div> : null}

          <label className="nx-field">
            <span>Event Subject *</span>
            <input
              type="text"
              required
              maxLength={200}
              disabled={readOnlyMode}
              value={form.subject}
              onChange={(e) => setForm({ ...form, subject: e.target.value })}
              placeholder="e.g., Q4 Sales Review"
            />
          </label>

          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Event Type</span>
              <select
                disabled={readOnlyMode}
                value={form.event_type}
                onChange={(e) => setForm({ ...form, event_type: e.target.value })}
              >
                <option value="Public">Public (Tenant visible)</option>
                <option value="Private">Private (Organizer & participants)</option>
              </select>
            </label>
            <label className="nx-field">
              <span>Category</span>
              <select
                disabled={readOnlyMode}
                value={form.event_category}
                onChange={(e) => setForm({ ...form, event_category: e.target.value })}
              >
                <option value="Meeting">Meeting</option>
                <option value="Event">Event</option>
                <option value="Call">Call</option>
                <option value="Other">Other</option>
              </select>
            </label>
          </div>

          <label className="nx-checkbox">
            <input
              type="checkbox"
              disabled={readOnlyMode}
              checked={form.all_day}
              onChange={(e) => setForm({ ...form, all_day: e.target.checked })}
            />
            <span>All day event</span>
          </label>

          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Start Date & Time *</span>
              <input
                type={form.all_day ? 'date' : 'datetime-local'}
                required
                disabled={readOnlyMode}
                value={form.all_day ? (form.starts_on || '').slice(0, 10) : form.starts_on}
                onChange={(e) => {
                  const val = e.target.value
                  setForm({ ...form, starts_on: form.all_day ? `${val}T00:00` : val })
                }}
              />
            </label>
            <label className="nx-field">
              <span>End Date & Time</span>
              <input
                type={form.all_day ? 'date' : 'datetime-local'}
                disabled={readOnlyMode}
                value={form.all_day ? (form.ends_on || '').slice(0, 10) : form.ends_on}
                onChange={(e) => {
                  const val = e.target.value
                  setForm({ ...form, ends_on: val ? (form.all_day ? `${val}T23:59` : val) : '' })
                }}
              />
            </label>
          </div>

          <div className="nx-form-grid">
            <label className="nx-field">
              <span>Location or Meeting Link</span>
              <input
                type="text"
                maxLength={300}
                disabled={readOnlyMode}
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                placeholder="Conference Room A or https://meet..."
              />
              {readOnlyMode && editingEvent?.is_meeting_link ? (
                <a href={editingEvent.location} target="_blank" rel="noreferrer" className="nx-link" style={{ fontSize: 12.5 }}>
                  Open meeting link
                </a>
              ) : null}
            </label>
            <label className="nx-field">
              <span>Status</span>
              <select
                disabled={readOnlyMode}
                value={form.status}
                onChange={(e) => setForm({ ...form, status: e.target.value })}
              >
                <option value="Open">Open</option>
                <option value="Completed">Completed</option>
                <option value="Closed">Closed</option>
                <option value="Cancelled">Cancelled</option>
              </select>
            </label>
          </div>

          <label className="nx-field">
            <span>Description</span>
            <textarea
              rows={3}
              disabled={readOnlyMode}
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              placeholder="Agenda, notes, or meeting details"
            />
          </label>

          <div className="nx-field">
            <span>Participants ({form.participants.length} selected)</span>
            {!readOnlyMode && assignableUsers.length > 5 ? (
              <input
                type="search"
                value={participantSearch}
                onChange={(e) => setParticipantSearch(e.target.value)}
                placeholder="Filter tenant users..."
                style={{ marginBottom: 6 }}
              />
            ) : null}
            <div className="nx-cal-participants">
              {filteredUsers.map((u) => (
                <label key={u.name} className="nx-checkbox" style={{ margin: 0 }}>
                  <input
                    type="checkbox"
                    disabled={readOnlyMode}
                    checked={form.participants.includes(u.name)}
                    onChange={() => toggleParticipant(u.name)}
                  />
                  <span>{u.full_name} <small className="nx-muted">({u.email})</small></span>
                </label>
              ))}
              {filteredUsers.length === 0 ? (
                <div className="nx-muted" style={{ fontSize: 12.5 }}>No matching active tenant users.</div>
              ) : null}
            </div>
          </div>

          {editingEvent?.is_participant && editingEvent.owner !== currentUser && editingEvent.status === 'Open' ? (
            <div className="nx-info-box" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
              <span style={{ fontSize: 12.5 }}>
                Your RSVP: <strong>{editingEvent.my_attending || 'Pending'}</strong>
              </span>
              <div className="nx-row-actions">
                {[['Yes', 'Accept'], ['Maybe', 'Maybe'], ['No', 'Decline']].map(([val, lbl]) => (
                  <button
                    key={val}
                    type="button"
                    disabled={rsvping}
                    className={`nx-btn nx-btn-sm${editingEvent.my_attending === val ? ' nx-btn-primary' : ''}`}
                    onClick={() => handleRsvp(val)}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          <label className="nx-checkbox">
            <input
              type="checkbox"
              disabled={readOnlyMode}
              checked={form.send_reminder}
              onChange={(e) => setForm({ ...form, send_reminder: e.target.checked })}
            />
            <span>Send email reminder in the morning</span>
          </label>

          {confirmDeleteOpen ? (
            <div className="nx-error-banner" style={{ flexWrap: 'wrap', gap: 10 }}>
              <span>Permanently delete this event?</span>
              <div className="nx-row-actions">
                <button type="button" className="nx-btn nx-btn-sm" onClick={() => setConfirmDeleteOpen(false)}>Keep</button>
                <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" disabled={deleting} onClick={handleDeleteEvent}>
                  {deleting ? 'Deleting...' : 'Confirm Delete'}
                </button>
              </div>
            </div>
          ) : null}

          <div className="nx-modal-foot" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
            <div className="nx-row-actions">
              {editingEvent?.can_edit && editingEvent.status !== 'Cancelled' ? (
                <button type="button" className="nx-btn" disabled={saving} onClick={handleCancelEvent}>
                  Cancel Event
                </button>
              ) : null}
              {editingEvent?.can_delete && !confirmDeleteOpen ? (
                <button type="button" className="nx-btn nx-btn-danger" disabled={deleting} onClick={() => setConfirmDeleteOpen(true)}>
                  Delete
                </button>
              ) : null}
            </div>
            <div className="nx-row-actions">
              <button type="button" className="nx-btn" onClick={() => setModalOpen(false)}>
                {readOnlyMode ? 'Close' : 'Cancel'}
              </button>
              {!readOnlyMode ? (
                <button type="submit" className="nx-btn nx-btn-primary" disabled={saving}>
                  {saving ? 'Saving...' : editingEvent ? 'Save Changes' : 'Create Event'}
                </button>
              ) : null}
            </div>
          </div>
        </form>
      </Modal>
    </div>
  )
}
