import { useEffect, useState } from 'react';
import { BrainCircuit, CalendarClock, Download, FileSpreadsheet, FileText, ShieldCheck, Users, Zap } from 'lucide-react';
import * as api from '../api';

export default function UpgradePanel({ role='viewer' }) {
  const [forecast,setForecast]=useState(null);
  const [message,setMessage]=useState('');
  const [users,setUsers]=useState([]);
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [newRole,setNewRole]=useState('teacher');
  const admin=role==='admin';
  async function refresh(){
    try { setForecast(await api.getForecast()); } catch(e){ setMessage(e.message); }
    if(admin) api.getUsers().then(r=>setUsers(r.users)).catch(e=>setMessage(e.message));
  }
  useEffect(()=>{refresh();},[role]);
  async function download(kind){try{await api.downloadReport(kind);setMessage(`${kind.toUpperCase()} report downloaded.`)}catch(e){setMessage(e.message)}}
  async function addUser(e){e.preventDefault();try{await api.createUser({username,password,role:newRole});setUsername('');setPassword('');await refresh();setMessage('User created.')}catch(e){setMessage(e.message)}}
  return <section className="glass panel upgrade-panel">
    <h2><BrainCircuit size={19}/> Aeron intelligence & management</h2>
    <div className="upgrade-grid">
      <div className="upgrade-tile">
        <strong><CalendarClock size={16}/> Timetable-based smart automation</strong>
        <p className="muted small">Uses Aeron's existing daily schedules and timers to switch classroom fan and lights automatically through MQTT. Create and manage rules in the Schedules section. No temperature, occupancy, weather or environmental sensors are required.</p>
        <span className="pill ok">Software automation</span>
      </div>
      <div className="upgrade-tile">
        <strong><Zap size={16}/> Energy analytics & prediction</strong>
        {forecast?.available ? <><div className="forecast-number">{forecast.estimated_next_7_days_total_kwh} kWh</div><p className="muted small">Estimated next 7 days · {forecast.method} · average {forecast.average_daily_kwh} kWh/day</p><div className="forecast-bars">{forecast.next_7_days_kwh.map((v,i)=><div key={i} title={`${v} kWh`}><span style={{height:`${Math.max(4,Math.min(100,v/Math.max(...forecast.next_7_days_kwh,1)*100))}%`}}/><small>{['D1','D2','D3','D4','D5','D6','D7'][i]}</small></div>)}</div></> : <p className="muted small">{forecast?.reason || 'Waiting for energy meter history.'} Prediction uses existing stored energy-meter readings only. No additional environmental sensors are included.</p>}
      </div>
      <div className="upgrade-tile">
        <strong><Download size={16}/> Export reports</strong><p className="muted small">Download measured energy readings from the existing energy monitoring system.</p>
        <div className="report-buttons"><button className="chip" onClick={()=>download('pdf')}><FileText size={16}/> PDF</button><button className="chip" onClick={()=>download('xlsx')}><FileSpreadsheet size={16}/> Excel</button><button className="chip" onClick={()=>download('csv')}>CSV</button></div>
      </div>
    </div>
    {admin&&<div className="user-admin"><h3><Users size={17}/> User management</h3><form className="user-form" onSubmit={addUser}><input placeholder="Username" value={username} onChange={e=>setUsername(e.target.value)} minLength="3" required/><input placeholder="Temporary password (10+ chars)" type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength="10" required/><select value={newRole} onChange={e=>setNewRole(e.target.value)}><option value="teacher">Teacher</option><option value="viewer">Viewer</option><option value="admin">Admin</option></select><button className="primary">Add user</button></form><ul className="user-list">{users.map(u=><li key={u.id}><span>{u.username} <small>{u.role}</small></span><span className={u.active?'ok-ink':'bad-ink'}>{u.active?'Active':'Disabled'}</span></li>)}</ul></div>}
    {message&&<p className="muted small" role="status">{message}</p>}
    <p className="muted small"><ShieldCheck size={14}/> Access role: {role}. Viewers can monitor and export; teachers can control devices and schedules; administrators manage users.</p>
  </section>;
}
