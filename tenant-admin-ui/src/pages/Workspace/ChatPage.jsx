import { useEffect, useMemo, useRef, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { Icon } from '../../components/Icons'
import { Modal } from '../../components/Modal'
import { StatusBadge } from '../../components/StatusBadge'
import { useAsyncData } from '../../hooks/useAsyncData'
import { apiGet, apiPost } from '../../services/api'

function formatMsgTime(ts) {
  if (!ts) return ''
  return String(ts).slice(11, 16)
}

function formatShortDate(ts) {
  if (!ts) return ''
  return String(ts).slice(0, 16).replace('T', ' ')
}

function formatBytes(bytes) {
  const n = Number(bytes || 0)
  if (!n) return '0 B'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(2)} MB`
}

function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result || ''))
    reader.onerror = () => reject(new Error('Failed to read selected file.'))
    reader.readAsDataURL(file)
  })
}

export function ChatPage({ notify, currentUser, initialRoomId = '', onClearRouteParam, onUnreadChange, onReadRefresh }) {
  const [selectedRoom, setSelectedRoom] = useState(initialRoomId || '')
  const [highlightedMsgId, setHighlightedMsgId] = useState('')
  const [highlightNextOpen, setHighlightNextOpen] = useState(Boolean(initialRoomId))
  const [employeeQuery, setEmployeeQuery] = useState('')
  const [debouncedEmpQuery, setDebouncedEmpQuery] = useState('')
  const [draftMessage, setDraftMessage] = useState('')
  const [pendingFile, setPendingFile] = useState(null)
  const [sending, setSending] = useState(false)

  const [groupModalOpen, setGroupModalOpen] = useState(false)
  const [groupTitle, setGroupTitle] = useState('')
  const [groupMembers, setGroupMembers] = useState([])
  const [creatingGroup, setCreatingGroup] = useState(false)
  const [groupError, setGroupError] = useState('')

  const [addMemberOpen, setAddMemberOpen] = useState(false)
  const [newMemberId, setNewMemberId] = useState('')
  const [messagesData, setMessagesData] = useState(null)
  const [loadingMessages, setLoadingMessages] = useState(false)
  const [messagesError, setMessagesError] = useState('')
  const fileInputRef = useRef(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    const t = setTimeout(() => setDebouncedEmpQuery(employeeQuery.trim()), 250)
    return () => clearTimeout(t)
  }, [employeeQuery])

  const roomsQuery = useAsyncData(
    () =>
      apiGet('netryx.tenant_api.communication.list_chat_rooms').then((res) => {
        onUnreadChange?.(res?.total_unread ?? 0)
        return res
      }),
    [],
  )

  const employeesQuery = useAsyncData(
    () =>
      apiGet('netryx.chat_api.search_employees', {
        search: debouncedEmpQuery,
        limit: 30,
      }),
    [debouncedEmpQuery],
  )

  const rooms = useMemo(() => roomsQuery.data?.rooms || [], [roomsQuery.data])
  const employees = useMemo(() => employeesQuery.data || [], [employeesQuery.data])
  const canCreateRoom = Boolean(roomsQuery.data?.permissions?.can_create_room)
  const canSendMessage = Boolean(roomsQuery.data?.permissions?.can_send_message)
  const reloadRooms = roomsQuery.reload

  // Deep-link support (#chat/<room_name>)
  useEffect(() => {
    if (!initialRoomId) return undefined
    let active = true
    Promise.resolve().then(() => {
      if (!active) return
      setSelectedRoom(initialRoomId)
      setHighlightNextOpen(true)
      onClearRouteParam?.()
    })
    return () => { active = false }
  }, [initialRoomId, onClearRouteParam])

  const loadRoomMessages = async (roomName, { silent = false } = {}) => {
    if (!roomName) return
    if (!silent) {
      setLoadingMessages(true)
      setMessagesError('')
    }
    try {
      const res = await apiGet('netryx.tenant_api.communication.get_room_messages', {
        room: roomName,
        limit: 100,
      })
      setMessagesData(res)
      if (highlightNextOpen && !silent) {
        const incoming = (res?.messages || []).filter((m) => !m.is_mine)
        const target = incoming.length ? incoming[incoming.length - 1] : null
        setHighlightedMsgId(target?.name || '')
        setHighlightNextOpen(false)
      }
      if (!silent) {
        reloadRooms()
        onReadRefresh?.()
      }
    } catch (err) {
      if (!silent) setMessagesError(err?.message || 'Unable to load conversation.')
    } finally {
      if (!silent) setLoadingMessages(false)
    }
  }

  useEffect(() => {
    if (!selectedRoom) return undefined
    let active = true
    Promise.resolve().then(() => {
      if (active) loadRoomMessages(selectedRoom)
    })
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') {
        loadRoomMessages(selectedRoom, { silent: true })
        reloadRooms()
      }
    }, 10000)
    return () => {
      active = false
      clearInterval(timer)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRoom])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messagesData?.messages?.length])

  const handleStartDirect = async (emp) => {
    try {
      const res = await apiPost('netryx.tenant_api.communication.create_direct_chat_room', {
        target_user: emp.email,
      })
      setSelectedRoom(res.room)
      reloadRooms()
    } catch (err) {
      notify?.(err?.message || 'Unable to start direct chat.', 'error')
    }
  }

  const handleCreateGroup = async (e) => {
    e.preventDefault()
    setGroupError('')
    if (groupTitle.trim().length < 2) {
      setGroupError('Group name must be at least 2 characters.')
      return
    }
    if (groupMembers.length === 0) {
      setGroupError('Select at least one employee.')
      return
    }
    setCreatingGroup(true)
    try {
      const res = await apiPost('netryx.tenant_api.communication.create_group_chat', {
        title: groupTitle.trim(),
        members: JSON.stringify(groupMembers),
      })
      setGroupModalOpen(false)
      setGroupTitle('')
      setGroupMembers([])
      setSelectedRoom(res.room)
      notify?.('Group chat created.', 'success')
      reloadRooms()
    } catch (err) {
      setGroupError(err?.message || 'Unable to create group chat.')
    } finally {
      setCreatingGroup(false)
    }
  }

  const handleSend = async (e) => {
    e.preventDefault()
    if (!selectedRoom || (!draftMessage.trim() && !pendingFile)) return
    setSending(true)
    try {
      let filePayload = {}
      if (pendingFile) {
        const b64 = await readFileBase64(pendingFile)
        filePayload = { file_name: pendingFile.name, content_base64: b64 }
      }
      await apiPost('netryx.tenant_api.communication.send_chat_message', {
        room: selectedRoom,
        content: draftMessage.trim(),
        ...filePayload,
      })
      setDraftMessage('')
      setPendingFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      await loadRoomMessages(selectedRoom, { silent: true })
      reloadRooms()
    } catch (err) {
      notify?.(err?.message || 'Unable to send message.', 'error')
    } finally {
      setSending(false)
    }
  }

  const handleAddMember = async (e) => {
    e.preventDefault()
    if (!selectedRoom || !newMemberId) return
    try {
      await apiPost('netryx.tenant_api.communication.add_group_member', {
        room: selectedRoom,
        target_user: newMemberId,
      })
      notify?.('Member added to group.', 'success')
      setAddMemberOpen(false)
      setNewMemberId('')
      loadRoomMessages(selectedRoom, { silent: true })
      reloadRooms()
    } catch (err) {
      notify?.(err?.message || 'Unable to add member.', 'error')
    }
  }

  const handleLeaveGroup = async () => {
    if (!selectedRoom) return
    try {
      await apiPost('netryx.tenant_api.communication.leave_group_chat', { room: selectedRoom })
      notify?.('Left group chat.', 'success')
      setSelectedRoom('')
      setMessagesData(null)
      reloadRooms()
    } catch (err) {
      notify?.(err?.message || 'Unable to leave group.', 'error')
    }
  }

  const activeRoom = messagesData?.room || rooms.find((r) => r.name === selectedRoom) || null
  const existingParticipantIds = new Set((activeRoom?.participants || []).map((p) => p.user))
  const addableEmployees = employees.filter((e) => !existingParticipantIds.has(e.email))

  return (
    <div className="nx-page">
      <div className="nx-page-head">
        <div>
          <div className="nx-crumb">Workspace / Chat</div>
          <h1>Team Chat</h1>
          <p className="nx-muted">Tenant-isolated direct messages, group rooms, and secure file sharing.</p>
        </div>
        <div className="nx-row-actions">
          <button type="button" className="nx-btn" onClick={() => { reloadRooms(); if (selectedRoom) loadRoomMessages(selectedRoom) }}>
            Refresh
          </button>
          {canCreateRoom ? (
            <button
              type="button"
              className="nx-btn nx-btn-primary"
              onClick={() => {
                setGroupTitle('')
                setGroupMembers([])
                setGroupError('')
                setGroupModalOpen(true)
              }}
            >
              <Icon name="plus" size={16} />
              New Group
            </button>
          ) : null}
        </div>
      </div>

      <div className="nx-comm-layout">
        <aside className="nx-card nx-comm-sidebar">
          <div className="nx-search-box" style={{ marginBottom: 10 }}>
            <Icon name="search" size={16} />
            <input
              type="search"
              value={employeeQuery}
              onChange={(e) => setEmployeeQuery(e.target.value)}
              placeholder="Find tenant employee..."
            />
          </div>

          <div className="nx-comm-section-label">Conversations</div>
          {roomsQuery.loading ? (
            <div className="nx-muted" style={{ fontSize: 13 }}>Loading conversations...</div>
          ) : roomsQuery.error ? (
            <div className="nx-error-banner">{roomsQuery.error}</div>
          ) : rooms.length === 0 ? (
            <div className="nx-muted" style={{ fontSize: 12.5, padding: '6px 0' }}>
              No conversations yet. Select an employee below to start chatting.
            </div>
          ) : (
            <div className="nx-comm-list">
              {rooms.map((r) => (
                <button
                  key={r.name}
                  type="button"
                  className={`nx-comm-item${selectedRoom === r.name ? ' is-active' : ''}`}
                  onClick={() => setSelectedRoom(r.name)}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                    <strong style={{ fontSize: 13 }}>{r.room_title}</strong>
                    {r.unread_count > 0 ? <span className="nx-nav-badge">{r.unread_count}</span> : null}
                  </div>
                  <div className="nx-cell-sub" style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {r.last_message_preview || (r.room_type === 'Group' ? 'Group chat' : 'Direct message')}
                    </span>
                    <span>{r.room_type === 'Group' ? 'Group' : ''}</span>
                  </div>
                </button>
              ))}
            </div>
          )}

          <div className="nx-comm-section-label" style={{ marginTop: 14 }}>Employee Directory</div>
          <div className="nx-comm-list">
            {employees.length === 0 ? (
              <div className="nx-muted" style={{ fontSize: 12.5 }}>No matching active tenant employees.</div>
            ) : (
              employees.map((emp) => (
                <button
                  key={emp.email}
                  type="button"
                  className="nx-comm-item"
                  onClick={() => canCreateRoom && handleStartDirect(emp)}
                  disabled={!canCreateRoom}
                >
                  <strong style={{ fontSize: 13 }}>{emp.full_name}</strong>
                  <div className="nx-cell-sub">{emp.email}</div>
                </button>
              ))
            )}
          </div>
        </aside>

        <section className="nx-card nx-comm-main">
          {!selectedRoom ? (
            <EmptyState
              title="Select a conversation"
              description="Choose an existing chat on the left or click an employee to start a direct message."
            />
          ) : loadingMessages ? (
            <div className="nx-loading-box">Loading messages...</div>
          ) : messagesError ? (
            <div className="nx-error-banner">
              <span>{messagesError}</span>
              <button type="button" className="nx-btn nx-btn-sm" onClick={() => loadRoomMessages(selectedRoom)}>Retry</button>
            </div>
          ) : (
            <>
              <div className="nx-comm-header">
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <h2 style={{ margin: 0, fontSize: 16 }}>{activeRoom?.room_title || selectedRoom}</h2>
                    <StatusBadge status={activeRoom?.room_type === 'Group' ? 'Active' : 'Open'} />
                  </div>
                  <div className="nx-cell-sub">
                    {(activeRoom?.participants || []).map((p) => p.full_name || p.email).join(', ')}
                  </div>
                </div>
                <div className="nx-row-actions">
                  {activeRoom?.room_type === 'Group' && activeRoom?.my_role === 'Admin' ? (
                    <button type="button" className="nx-btn nx-btn-sm" onClick={() => setAddMemberOpen(true)}>
                      Add Member
                    </button>
                  ) : null}
                  {activeRoom?.room_type === 'Group' ? (
                    <button type="button" className="nx-btn nx-btn-sm nx-btn-danger" onClick={handleLeaveGroup}>
                      Leave
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="nx-comm-messages">
                {(messagesData?.messages || []).length === 0 ? (
                  <div className="nx-muted" style={{ fontSize: 13, textAlign: 'center', margin: 'auto' }}>
                    No messages yet. Say hello!
                  </div>
                ) : (
                  (messagesData?.messages || []).map((m) => (
                    <div key={m.name} className={`nx-chat-bubble${m.is_mine ? ' is-mine' : ''}${highlightedMsgId === m.name ? ' is-highlighted' : ''}`}>
                      <div className="nx-chat-meta">
                        <strong>{m.is_mine ? 'You' : m.sender_name}</strong>
                        <span>
                          {formatMsgTime(m.sent_at)}
                          {m.is_mine ? (m.read_by_other ? ' ✓✓' : ' ✓') : ''}
                        </span>
                      </div>
                      <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{m.content}</div>
                      {(m.attachments || []).map((att) => (
                        <a
                          key={att.name}
                          href={`/api/method/netryx.tenant_api.communication.download_chat_attachment?file_id=${encodeURIComponent(att.name)}`}
                          className="nx-link"
                          style={{ display: 'inline-block', marginTop: 4, fontSize: 12 }}
                        >
                          📎 {att.file_name} ({formatBytes(att.file_size)})
                        </a>
                      ))}
                      <div className="nx-cell-sub" style={{ fontSize: 10.5, marginTop: 2 }}>{formatShortDate(m.sent_at)}</div>
                    </div>
                  ))
                )}
                <div ref={bottomRef} />
              </div>

              {canSendMessage ? (
                <form onSubmit={handleSend} className="nx-comm-composer">
                  {pendingFile ? (
                    <div className="nx-info-box" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
                      <span>📎 {pendingFile.name} ({formatBytes(pendingFile.size)})</span>
                      <button type="button" className="nx-btn nx-btn-sm" onClick={() => { setPendingFile(null); if (fileInputRef.current) fileInputRef.current.value = '' }}>
                        Remove
                      </button>
                    </div>
                  ) : null}
                  <div className="nx-row-actions" style={{ gap: 8 }}>
                    <input
                      ref={fileInputRef}
                      type="file"
                      style={{ display: 'none' }}
                      onChange={(e) => setPendingFile(e.target.files?.[0] || null)}
                    />
                    <button type="button" className="nx-btn" onClick={() => fileInputRef.current?.click()} title="Attach file">
                      Attach
                    </button>
                    <input
                      type="text"
                      className="nx-flex-1"
                      value={draftMessage}
                      onChange={(e) => setDraftMessage(e.target.value)}
                      placeholder="Write a message..."
                      maxLength={4000}
                    />
                    <button type="submit" className="nx-btn nx-btn-primary" disabled={sending || (!draftMessage.trim() && !pendingFile)}>
                      {sending ? 'Sending...' : 'Send'}
                    </button>
                  </div>
                </form>
              ) : (
                <div className="nx-muted" style={{ fontSize: 12.5, paddingTop: 10 }}>
                  You have read-only chat permission.
                </div>
              )}
            </>
          )}
        </section>
      </div>

      <Modal open={groupModalOpen} onClose={() => setGroupModalOpen(false)} title="Create Group Chat">
        <form onSubmit={handleCreateGroup} className="nx-form">
          {groupError ? <div className="nx-error-banner">{groupError}</div> : null}
          <label className="nx-field">
            <span>Group Name *</span>
            <input
              type="text"
              required
              maxLength={120}
              value={groupTitle}
              onChange={(e) => setGroupTitle(e.target.value)}
              placeholder="e.g., Sales & Ops"
            />
          </label>
          <div className="nx-field">
            <span>Participants ({groupMembers.length} selected)</span>
            <div className="nx-cal-participants">
              {employees.filter((e) => e.email !== currentUser).map((emp) => (
                <label key={emp.email} className="nx-checkbox" style={{ margin: 0 }}>
                  <input
                    type="checkbox"
                    checked={groupMembers.includes(emp.email)}
                    onChange={() =>
                      setGroupMembers((prev) =>
                        prev.includes(emp.email) ? prev.filter((x) => x !== emp.email) : [...prev, emp.email],
                      )
                    }
                  />
                  <span>{emp.full_name} <small className="nx-muted">({emp.email})</small></span>
                </label>
              ))}
            </div>
          </div>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setGroupModalOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary" disabled={creatingGroup}>
              {creatingGroup ? 'Creating...' : 'Create Group'}
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={addMemberOpen} onClose={() => setAddMemberOpen(false)} title="Add Group Member">
        <form onSubmit={handleAddMember} className="nx-form">
          <label className="nx-field">
            <span>Select Employee</span>
            <select value={newMemberId} onChange={(e) => setNewMemberId(e.target.value)} required>
              <option value="">Choose employee...</option>
              {addableEmployees.map((emp) => (
                <option key={emp.email} value={emp.email}>{emp.full_name} ({emp.email})</option>
              ))}
            </select>
          </label>
          <div className="nx-modal-foot">
            <button type="button" className="nx-btn" onClick={() => setAddMemberOpen(false)}>Cancel</button>
            <button type="submit" className="nx-btn nx-btn-primary">Add</button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
