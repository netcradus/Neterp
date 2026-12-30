import React, { useMemo, useState } from 'react';

const initialRequests = [
  {
    id: 'SR-1001',
    tenant: 'Acme Travels',
    subject: 'Unable to access dashboard',
    description: 'Our team is unable to access the tenant dashboard. The page keeps loading after login.',
    requester: 'admin@acmetr avels.com'.replace(' ', ''),
    priority: 'High',
    status: 'Open',
    date: '2026-12-17 10:30',
    reply: ''
  },
  {
    id: 'SR-1002',
    tenant: 'Bright Education',
    subject: 'Request to increase storage',
    description: 'We need additional storage for our uploaded documents and learning materials.',
    requester: 'admin@brighteducation.com',
    priority: 'Medium',
    status: 'In Progress',
    date: '2026-12-16 14:20',
    reply: 'Your request is being reviewed.'
  },
  {
    id: 'SR-1003',
    tenant: 'Nova Retail',
    subject: 'Invoice download issue',
    description: 'Invoice PDF downloads are failing for our latest billing cycle.',
    requester: 'support@novaretail.com',
    priority: 'Critical',
    status: 'Open',
    date: '2026-12-15 09:15',
    reply: ''
  },
  {
    id: 'SR-1004',
    tenant: 'Skyline Logistics',
    subject: 'User access assistance',
    description: 'Please help us understand how to manage user access permissions.',
    requester: 'admin@skylinelogistics.com',
    priority: 'Low',
    status: 'Resolved',
    date: '2026-12-13 11:40',
    reply: 'Guidance has been shared with your administrator.'
  }
];

const statusOptions = ['All', 'Open', 'In Progress', 'Resolved', 'Closed'];
const priorityOptions = ['All', 'Critical', 'High', 'Medium', 'Low'];

const statusClass = status =>
  status.toLowerCase().replace(/\s+/g, '-');

export default function SupportRequests() {
  const [requests, setRequests] = useState(initialRequests);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [priorityFilter, setPriorityFilter] = useState('All');
  const [selected, setSelected] = useState(null);
  const [reply, setReply] = useState('');

  const filtered = useMemo(() => requests.filter(item => {
    const query = search.toLowerCase();
    const matchesSearch =
      item.id.toLowerCase().includes(query) ||
      item.tenant.toLowerCase().includes(query) ||
      item.subject.toLowerCase().includes(query) ||
      item.requester.toLowerCase().includes(query);

    return matchesSearch &&
      (statusFilter === 'All' || item.status === statusFilter) &&
      (priorityFilter === 'All' || item.priority === priorityFilter);
  }), [requests, search, statusFilter, priorityFilter]);

  const counts = {
    total: requests.length,
    open: requests.filter(x => x.status === 'Open').length,
    progress: requests.filter(x => x.status === 'In Progress').length,
    resolved: requests.filter(x => x.status === 'Resolved' || x.status === 'Closed').length
  };

  const updateRequest = (id, changes) => {
    setRequests(current => current.map(item =>
      item.id === id ? { ...item, ...changes } : item
    ));

    setSelected(current =>
      current?.id === id ? { ...current, ...changes } : current
    );
  };

  const saveReply = () => {
    if (!selected || !reply.trim()) return;
    updateRequest(selected.id, { reply: reply.trim() });
    setReply('');
  };

  const openDetails = item => {
    setSelected(item);
    setReply('');
  };

  return (
    <div className="sr-page">
      <div className="sr-header">
        <div>
          <div className="sr-eyebrow">PLATFORM OPERATIONS</div>
          <h1>Support Requests</h1>
          <p>Review tenant issues, track progress and manage support responses.</p>
        </div>
        <span className="sr-preview">Frontend preview data</span>
      </div>

      <div className="sr-stats">
        <div className="sr-stat">
          <span>Total Requests</span>
          <strong>{counts.total}</strong>
          <small>All support requests</small>
        </div>
        <div className="sr-stat">
          <span>Open</span>
          <strong>{counts.open}</strong>
          <small>Awaiting attention</small>
        </div>
        <div className="sr-stat">
          <span>In Progress</span>
          <strong>{counts.progress}</strong>
          <small>Currently being handled</small>
        </div>
        <div className="sr-stat">
          <span>Resolved</span>
          <strong>{counts.resolved}</strong>
          <small>Completed requests</small>
        </div>
      </div>

      <div className="sr-toolbar">
        <div className="sr-search">
          <span>⌕</span>
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by ID, tenant or subject..."
          />
        </div>

        <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
          {statusOptions.map(x => <option key={x}>{x}</option>)}
        </select>

        <select value={priorityFilter} onChange={e => setPriorityFilter(e.target.value)}>
          {priorityOptions.map(x => <option key={x}>{x}</option>)}
        </select>
      </div>

      <div className="sr-table-card">
        <div className="sr-table-heading">
          <div>
            <h2>All Requests</h2>
            <p>{filtered.length} requests found</p>
          </div>
        </div>

        <div className="sr-table-scroll">
          <table className="sr-table">
            <thead>
              <tr>
                <th>REQUEST</th>
                <th>TENANT</th>
                <th>PRIORITY</th>
                <th>STATUS</th>
                <th>SUBMITTED</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map(item => (
                <tr key={item.id}>
                  <td>
                    <strong>{item.subject}</strong>
                    <small>{item.id}</small>
                  </td>
                  <td>{item.tenant}</td>
                  <td>
                    <span className={`sr-priority ${item.priority.toLowerCase()}`}>
                      {item.priority}
                    </span>
                  </td>
                  <td>
                    <span className={`sr-status ${statusClass(item.status)}`}>
                      {item.status}
                    </span>
                  </td>
                  <td>{item.date}</td>
                  <td>
                    <button className="sr-view" onClick={() => openDetails(item)}>
                      View details →
                    </button>
                  </td>
                </tr>
              ))}
              {!filtered.length && (
                <tr>
                  <td colSpan="6" className="sr-empty">
                    <span>⌕</span>
                    <strong>No requests found</strong>
                    <small>Try changing your search or filters.</small>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="sr-overlay" onMouseDown={e => {
          if (e.target === e.currentTarget) setSelected(null);
        }}>
          <section className="sr-drawer">
            <div className="sr-drawer-head">
              <div>
                <span className="sr-eyebrow">{selected.id}</span>
                <h2>Request details</h2>
              </div>
              <button className="sr-close" onClick={() => setSelected(null)}>×</button>
            </div>

            <div className="sr-detail-content">
              <h3>{selected.subject}</h3>
              <div className="sr-detail-tags">
                <span className={`sr-priority ${selected.priority.toLowerCase()}`}>
                  {selected.priority} priority
                </span>
                <span className={`sr-status ${statusClass(selected.status)}`}>
                  {selected.status}
                </span>
              </div>

              <div className="sr-detail-grid">
                <div><small>TENANT</small><strong>{selected.tenant}</strong></div>
                <div><small>REQUESTER</small><strong>{selected.requester}</strong></div>
                <div><small>SUBMITTED</small><strong>{selected.date}</strong></div>
              </div>

              <div className="sr-detail-section">
                <label>Issue description</label>
                <p>{selected.description}</p>
              </div>

              <div className="sr-detail-section">
                <label>Update status</label>
                <select
                  value={selected.status}
                  onChange={e => updateRequest(selected.id, { status: e.target.value })}
                >
                  {statusOptions.slice(1).map(x => <option key={x}>{x}</option>)}
                </select>
              </div>

              <div className="sr-detail-section">
                <label>Admin reply</label>
                {selected.reply && <div className="sr-existing-reply">{selected.reply}</div>}
                <textarea
                  value={reply}
                  onChange={e => setReply(e.target.value)}
                  placeholder="Write a response to the tenant..."
                  rows="5"
                />
                <button className="sr-primary-btn" onClick={saveReply} disabled={!reply.trim()}>
                  Save reply
                </button>
              </div>

              <p className="sr-local-note">
                Preview only. Status changes and replies are not saved to the backend.
              </p>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
