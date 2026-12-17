import React, { useMemo, useState } from 'react';

const initialMembers = [
  {id:1,name:'Aarav Sharma',email:'aarav@netryx.com',role:'Super Admin',department:'Management',phone:'+91 98765 43210',status:'Active',joined:'2026-08-12'},
  {id:2,name:'Priya Mehta',email:'priya@netryx.com',role:'Platform Admin',department:'Operations',phone:'+91 98765 12340',status:'Active',joined:'2026-09-05'},
  {id:3,name:'Rahul Verma',email:'rahul@netryx.com',role:'Technical',department:'Engineering',phone:'+91 98765 23451',status:'Active',joined:'2026-09-18'},
  {id:4,name:'Ananya Singh',email:'ananya@netryx.com',role:'Support',department:'Customer Support',phone:'+91 98765 34562',status:'Active',joined:'2026-10-02'},
  {id:5,name:'Karan Patel',email:'karan@netryx.com',role:'Operations',department:'Operations',phone:'+91 98765 45673',status:'Inactive',joined:'2026-10-20'}
];

const emptyMember = {
  name:'',email:'',role:'Support',department:'Customer Support',
  phone:'',status:'Active',joined:new Date().toISOString().slice(0,10)
};

export default function PlatformTeam() {
  const [members,setMembers] = useState(initialMembers);
  const [search,setSearch] = useState('');
  const [roleFilter,setRoleFilter] = useState('All');
  const [statusFilter,setStatusFilter] = useState('All');
  const [showForm,setShowForm] = useState(false);
  const [selected,setSelected] = useState(null);
  const [editingId,setEditingId] = useState(null);
  const [deleteId,setDeleteId] = useState(null);
  const [form,setForm] = useState(emptyMember);

  const counts = {
    total:members.length,
    active:members.filter(m=>m.status==='Active').length,
    inactive:members.filter(m=>m.status==='Inactive').length,
    admins:members.filter(m=>['Super Admin','Platform Admin'].includes(m.role)).length
  };

  const filtered = useMemo(()=>members.filter(m=>{
    const q=search.toLowerCase();
    return (
      (m.name.toLowerCase().includes(q) ||
       m.email.toLowerCase().includes(q) ||
       m.department.toLowerCase().includes(q)) &&
      (roleFilter==='All' || m.role===roleFilter) &&
      (statusFilter==='All' || m.status===statusFilter)
    );
  }),[members,search,roleFilter,statusFilter]);

  const updateField=(key,value)=>setForm(current=>({...current,[key]:value}));

  const openCreate=()=>{
    setEditingId(null);
    setForm(emptyMember);
    setShowForm(true);
  };

  const openEdit=member=>{
    setEditingId(member.id);
    setForm({...member});
    setSelected(null);
    setShowForm(true);
  };

  const saveMember=()=>{
    if(!form.name.trim() || !form.email.trim()){
      alert('Name and email are required.');
      return;
    }
    const record={...form};
    if(editingId){
      setMembers(current=>current.map(m=>m.id===editingId?{...m,...record}:m));
    }else{
      setMembers(current=>[{...record,id:Date.now()},...current]);
    }
    setShowForm(false);
    setEditingId(null);
    setForm(emptyMember);
  };

  const toggleStatus=id=>{
    setMembers(current=>current.map(m=>m.id===id?{
      ...m,status:m.status==='Active'?'Inactive':'Active'
    }:m));
    setSelected(current=>current?.id===id?{
      ...current,status:current.status==='Active'?'Inactive':'Active'
    }:current);
  };

  const confirmDelete=()=>{
    setMembers(current=>current.filter(m=>m.id!==deleteId));
    setSelected(null);
    setDeleteId(null);
  };

  const initials=name=>name.split(' ').map(x=>x[0]).slice(0,2).join('').toUpperCase();

  return (
    <div className="pt-page">
      <header className="pt-header">
        <div>
          <span className="pt-eyebrow">PLATFORM MANAGEMENT</span>
          <h1>Platform Team</h1>
          <p>Manage the people responsible for operating Netryx.</p>
        </div>
        <button className="pt-primary" onClick={openCreate}>＋ Add team member</button>
      </header>

      <section className="pt-stats">
        <div className="pt-stat"><span>Total Members</span><strong>{counts.total}</strong><small>Platform team members</small></div>
        <div className="pt-stat"><span>Active Members</span><strong>{counts.active}</strong><small>Currently active</small></div>
        <div className="pt-stat"><span>Inactive Members</span><strong>{counts.inactive}</strong><small>Currently inactive</small></div>
        <div className="pt-stat"><span>Administrators</span><strong>{counts.admins}</strong><small>Platform admin roles</small></div>
      </section>

      <section className="pt-directory">
        <div className="pt-directory-head">
          <div><h2>Team directory</h2><p>View and manage platform team members.</p></div>
          <div className="pt-filters">
            <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search members..."/>
            <select value={roleFilter} onChange={e=>setRoleFilter(e.target.value)}>
              <option>All</option>
              {['Super Admin','Platform Admin','Support','Operations','Technical'].map(x=><option key={x}>{x}</option>)}
            </select>
            <select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}>
              {['All','Active','Inactive'].map(x=><option key={x}>{x}</option>)}
            </select>
          </div>
        </div>

        <div className="pt-table-wrap">
          <table className="pt-table">
            <thead><tr><th>TEAM MEMBER</th><th>ROLE</th><th>DEPARTMENT</th><th>STATUS</th><th>JOINED</th><th>ACTIONS</th></tr></thead>
            <tbody>
              {filtered.map(member=>(
                <tr key={member.id}>
                  <td>
                    <div className="pt-person">
                      <div className="pt-avatar">{initials(member.name)}</div>
                      <div><strong>{member.name}</strong><small>{member.email}</small></div>
                    </div>
                  </td>
                  <td>{member.role}</td>
                  <td>{member.department}</td>
                  <td><span className={`pt-status ${member.status.toLowerCase()}`}>{member.status}</span></td>
                  <td>{member.joined}</td>
                  <td><div className="pt-row-actions">
                    <button onClick={()=>setSelected(member)}>View</button>
                    <button onClick={()=>openEdit(member)}>Edit</button>
                    <button onClick={()=>toggleStatus(member.id)}>{member.status==='Active'?'Deactivate':'Activate'}</button>
                  </div></td>
                </tr>
              ))}
              {!filtered.length&&<tr><td colSpan="6" className="pt-empty">No team members found.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {showForm&&(
        <div className="pt-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)setShowForm(false);}}>
          <section className="pt-modal">
            <header className="pt-modal-head">
              <div><span className="pt-eyebrow">TEAM MANAGEMENT</span><h2>{editingId?'Edit team member':'Add team member'}</h2></div>
              <button onClick={()=>setShowForm(false)}>×</button>
            </header>
            <div className="pt-form">
              <label>Full name *</label>
              <input value={form.name} onChange={e=>updateField('name',e.target.value)} placeholder="Enter full name"/>
              <label>Email address *</label>
              <input type="email" value={form.email} onChange={e=>updateField('email',e.target.value)} placeholder="name@netryx.com"/>
              <div className="pt-form-grid">
                <div><label>Role</label><select value={form.role} onChange={e=>updateField('role',e.target.value)}>
                  {['Super Admin','Platform Admin','Support','Operations','Technical'].map(x=><option key={x}>{x}</option>)}
                </select></div>
                <div><label>Department</label><select value={form.department} onChange={e=>updateField('department',e.target.value)}>
                  {['Management','Operations','Engineering','Customer Support','Finance','Security'].map(x=><option key={x}>{x}</option>)}
                </select></div>
                <div><label>Phone</label><input value={form.phone} onChange={e=>updateField('phone',e.target.value)} placeholder="Contact number"/></div>
                <div><label>Status</label><select value={form.status} onChange={e=>updateField('status',e.target.value)}><option>Active</option><option>Inactive</option></select></div>
                <div><label>Joining date</label><input type="date" value={form.joined} onChange={e=>updateField('joined',e.target.value)}/></div>
              </div>
              <div className="pt-notice">Frontend preview only. Adding a member here does not create a Frappe user or assign system permissions.</div>
            </div>
            <footer className="pt-modal-foot">
              <button className="pt-secondary" onClick={()=>setShowForm(false)}>Cancel</button>
              <button className="pt-primary" onClick={saveMember}>{editingId?'Save changes':'Add member'}</button>
            </footer>
          </section>
        </div>
      )}

      {selected&&(
        <div className="pt-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)setSelected(null);}}>
          <section className="pt-profile">
            <header className="pt-modal-head"><h2>Team member profile</h2><button onClick={()=>setSelected(null)}>×</button></header>
            <div className="pt-profile-body">
              <div className="pt-profile-avatar">{initials(selected.name)}</div>
              <h2>{selected.name}</h2><p>{selected.email}</p>
              <span className={`pt-status ${selected.status.toLowerCase()}`}>{selected.status}</span>
              <div className="pt-profile-details">
                <div><small>ROLE</small><strong>{selected.role}</strong></div>
                <div><small>DEPARTMENT</small><strong>{selected.department}</strong></div>
                <div><small>PHONE</small><strong>{selected.phone||'Not provided'}</strong></div>
                <div><small>JOINED</small><strong>{selected.joined}</strong></div>
              </div>
              <div className="pt-profile-actions">
                <button className="pt-secondary" onClick={()=>openEdit(selected)}>Edit profile</button>
                <button className="pt-secondary" onClick={()=>toggleStatus(selected.id)}>{selected.status==='Active'?'Deactivate':'Activate'}</button>
                <button className="pt-delete" onClick={()=>setDeleteId(selected.id)}>Remove member</button>
              </div>
            </div>
          </section>
        </div>
      )}

      {deleteId!==null&&(
        <div className="pt-overlay">
          <section className="pt-confirm">
            <h3>Remove team member?</h3>
            <p>This only removes the member from this temporary frontend preview.</p>
            <div><button className="pt-secondary" onClick={()=>setDeleteId(null)}>Cancel</button><button className="pt-delete" onClick={confirmDelete}>Remove</button></div>
          </section>
        </div>
      )}

      <p className="pt-footnote">Frontend preview — member changes are temporary and do not affect Frappe accounts.</p>
    </div>
  );
}
