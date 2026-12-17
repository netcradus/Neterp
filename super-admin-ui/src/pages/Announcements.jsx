import React, { useMemo, useState } from 'react';

const initialData = [
  {
    id: 1,
    title: 'Scheduled Platform Maintenance',
    message: 'Netryx will undergo scheduled maintenance to improve platform performance and reliability.',
    type: 'Maintenance',
    audience: 'All Tenants',
    status: 'Published',
    date: '2026-12-17',
    created: '2026-12-16'
  },
  {
    id: 2,
    title: 'New Platform Improvements',
    message: 'We are introducing improvements to the platform experience and system performance.',
    type: 'Update',
    audience: 'All Tenants',
    status: 'Draft',
    date: '2026-12-20',
    created: '2026-12-17'
  },
  {
    id: 3,
    title: 'Important Account Notice',
    message: 'Please review your administrator contact information to ensure you receive important updates.',
    type: 'Important',
    audience: 'All Tenants',
    status: 'Published',
    date: '2026-12-15',
    created: '2026-12-14'
  }
];

const emptyForm = {
  title: '',
  message: '',
  type: 'General',
  audience: 'All Tenants',
  status: 'Draft',
  date: new Date().toISOString().slice(0, 10)
};

export default function Announcements() {
  const [items, setItems] = useState(initialData);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('All');
  const [showForm, setShowForm] = useState(false);
  const [preview, setPreview] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [deleteId, setDeleteId] = useState(null);

  const counts = {
    total: items.length,
    published: items.filter(x => x.status === 'Published').length,
    drafts: items.filter(x => x.status === 'Draft').length,
    scheduled: items.filter(x => x.status === 'Scheduled').length
  };

  const filtered = useMemo(() => items.filter(item => {
    const q = search.toLowerCase();
    return (
      (item.title.toLowerCase().includes(q) ||
       item.message.toLowerCase().includes(q)) &&
      (filter === 'All' || item.status === filter)
    );
  }), [items, search, filter]);

  const updateField = (key, value) =>
    setForm(current => ({ ...current, [key]: value }));

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setShowForm(true);
    setPreview(false);
  };

  const openEdit = item => {
    setEditingId(item.id);
    setForm({
      title: item.title,
      message: item.message,
      type: item.type,
      audience: item.audience,
      status: item.status,
      date: item.date
    });
    setShowForm(true);
    setPreview(false);
  };

  const saveAnnouncement = status => {
    if (!form.title.trim() || !form.message.trim()) {
      alert('Please enter an announcement title and message.');
      return;
    }

    const nextStatus = status || form.status;
    const record = {
      ...form,
      status: nextStatus,
      date: form.date,
      created: new Date().toISOString().slice(0, 10)
    };

    if (editingId) {
      setItems(current => current.map(item =>
        item.id === editingId ? { ...item, ...record } : item
      ));
    } else {
      setItems(current => [
        { ...record, id: Date.now() },
        ...current
      ]);
    }

    setShowForm(false);
    setPreview(false);
    setEditingId(null);
    setForm(emptyForm);
  };

  const changeStatus = (id, status) => {
    setItems(current => current.map(item =>
      item.id === id ? { ...item, status } : item
    ));
  };

  const deleteAnnouncement = () => {
    setItems(current => current.filter(item => item.id !== deleteId));
    setDeleteId(null);
  };

  const statusClass = status => status.toLowerCase();

  return (
    <div className="ann-page">
      <header className="ann-header">
        <div>
          <span className="ann-eyebrow">PLATFORM COMMUNICATION</span>
          <h1>Announcements</h1>
          <p>Create and manage important updates for your tenants.</p>
        </div>
        <button className="ann-primary" onClick={openCreate}>
          <span>＋</span> Create announcement
        </button>
      </header>

      <section className="ann-stats">
        <div className="ann-stat">
          <span>Total announcements</span>
          <strong>{counts.total}</strong>
          <small>All created announcements</small>
        </div>
        <div className="ann-stat">
          <span>Published</span>
          <strong>{counts.published}</strong>
          <small>Currently published</small>
        </div>
        <div className="ann-stat">
          <span>Drafts</span>
          <strong>{counts.drafts}</strong>
          <small>Saved for later</small>
        </div>
        <div className="ann-stat">
          <span>Scheduled</span>
          <strong>{counts.scheduled}</strong>
          <small>Planned announcements</small>
        </div>
      </section>

      <section className="ann-list-card">
        <div className="ann-list-header">
          <div>
            <h2>All announcements</h2>
            <p>Manage your platform communications.</p>
          </div>
          <div className="ann-filters">
            <input
              placeholder="Search announcements..."
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
            <select value={filter} onChange={e => setFilter(e.target.value)}>
              {['All', 'Published', 'Draft', 'Scheduled'].map(x =>
                <option key={x}>{x}</option>
              )}
            </select>
          </div>
        </div>

        <div className="ann-list">
          {filtered.map(item => (
            <article className="ann-item" key={item.id}>
              <div className="ann-item-icon">
                {item.type === 'Maintenance' ? '⚙' :
                 item.type === 'Important' ? '!' :
                 item.type === 'Update' ? '↗' : '◈'}
              </div>
              <div className="ann-item-main">
                <div className="ann-item-title">
                  <h3>{item.title}</h3>
                  <span className={`ann-status ${statusClass(item.status)}`}>
                    {item.status}
                  </span>
                </div>
                <p>{item.message}</p>
                <div className="ann-meta">
                  <span>{item.type}</span>
                  <span>{item.audience}</span>
                  <span>{item.date}</span>
                </div>
              </div>
              <div className="ann-actions">
                <button onClick={() => openEdit(item)}>Edit</button>
                {item.status === 'Draft' && (
                  <button onClick={() => changeStatus(item.id, 'Published')}>
                    Publish
                  </button>
                )}
                {item.status === 'Published' && (
                  <button onClick={() => changeStatus(item.id, 'Draft')}>
                    Unpublish
                  </button>
                )}
                <button className="ann-delete" onClick={() => setDeleteId(item.id)}>
                  Delete
                </button>
              </div>
            </article>
          ))}
          {!filtered.length && (
            <div className="ann-empty">
              <span>◈</span>
              <strong>No announcements found</strong>
              <p>Try another search or create a new announcement.</p>
            </div>
          )}
        </div>
      </section>

      {showForm && (
        <div className="ann-overlay" onMouseDown={e => {
          if (e.target === e.currentTarget) setShowForm(false);
        }}>
          <section className="ann-modal">
            <header className="ann-modal-header">
              <div>
                <span className="ann-eyebrow">COMMUNICATION MANAGER</span>
                <h2>{editingId ? 'Edit announcement' : 'Create announcement'}</h2>
              </div>
              <button onClick={() => setShowForm(false)}>×</button>
            </header>

            {preview ? (
              <div className="ann-preview">
                <span className={`ann-type ${form.type.toLowerCase()}`}>
                  {form.type}
                </span>
                <h2>{form.title || 'Announcement title'}</h2>
                <p>{form.message || 'Your announcement message will appear here.'}</p>
                <div className="ann-preview-meta">
                  Audience: {form.audience}<br />
                  Date: {form.date}
                </div>
                <button className="ann-secondary" onClick={() => setPreview(false)}>
                  Back to editing
                </button>
              </div>
            ) : (
              <div className="ann-form">
                <label>Announcement title *</label>
                <input
                  value={form.title}
                  onChange={e => updateField('title', e.target.value)}
                  placeholder="Enter a clear announcement title"
                  maxLength={120}
                />

                <label>Message *</label>
                <textarea
                  rows="6"
                  value={form.message}
                  onChange={e => updateField('message', e.target.value)}
                  placeholder="Write the announcement details..."
                />

                <div className="ann-form-grid">
                  <div>
                    <label>Announcement type</label>
                    <select value={form.type} onChange={e => updateField('type', e.target.value)}>
                      {['General', 'Maintenance', 'Update', 'Important'].map(x =>
                        <option key={x}>{x}</option>
                      )}
                    </select>
                  </div>
                  <div>
                    <label>Audience</label>
                    <select value={form.audience} onChange={e => updateField('audience', e.target.value)}>
                      <option>All Tenants</option>
                      <option>Selected Tenants</option>
                    </select>
                  </div>
                  <div>
                    <label>Publication date</label>
                    <input type="date" value={form.date}
                      onChange={e => updateField('date', e.target.value)} />
                  </div>
                  <div>
                    <label>Status</label>
                    <select value={form.status} onChange={e => updateField('status', e.target.value)}>
                      <option>Draft</option>
                      <option>Scheduled</option>
                      <option>Published</option>
                    </select>
                  </div>
                </div>

                {form.audience === 'Selected Tenants' && (
                  <div className="ann-info">
                    Selected-tenant targeting will be connected when the backend is integrated.
                  </div>
                )}
              </div>
            )}

            <footer className="ann-modal-footer">
              <button className="ann-secondary" onClick={() => setShowForm(false)}>
                Cancel
              </button>
              {!preview && (
                <button className="ann-secondary" onClick={() => setPreview(true)}>
                  Preview
                </button>
              )}
              <button className="ann-primary" onClick={() =>
                saveAnnouncement(form.status === 'Published' ? 'Published' : form.status)
              }>
                {editingId ? 'Save changes' : 'Save announcement'}
              </button>
              {!editingId && !preview && (
                <button className="ann-publish" onClick={() => saveAnnouncement('Published')}>
                  Publish now
                </button>
              )}
            </footer>
          </section>
        </div>
      )}

      {deleteId !== null && (
        <div className="ann-overlay">
          <section className="ann-confirm">
            <h3>Delete announcement?</h3>
            <p>This will remove the announcement from this frontend preview.</p>
            <div>
              <button className="ann-secondary" onClick={() => setDeleteId(null)}>
                Cancel
              </button>
              <button className="ann-danger" onClick={deleteAnnouncement}>
                Delete
              </button>
            </div>
          </section>
        </div>
      )}

      <p className="ann-preview-note">
        Frontend preview — changes are temporary and are not saved to the server.
      </p>
    </div>
  );
}
