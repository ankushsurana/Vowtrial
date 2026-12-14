import React, { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Activity, ArrowUpRight, Bell, CalendarDays, Check, ChevronDown, CircleHelp, Clock3, Command, Heart, LayoutGrid, LoaderCircle, LockKeyhole, LogOut, Mic, Search, Settings2, ShieldCheck, Sparkles, Users, WandSparkles, X } from 'lucide-react';

import PeopleProjects from './PeopleProjects.jsx';
import Workspace, {modules} from './Workspace.jsx';
import './theme.css';
import Calendar from './Calendar.jsx';
const API = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '');
const VoiceSession = lazy(() => import('./VoiceSession.jsx'));
let activeAccountId=null;
async function request(path, options = {}) {
  const requestAccount=activeAccountId;
  const readOnly=!options.method||options.method==='GET';
  for(let attempt=0;attempt<(readOnly?2:1);attempt++){
    const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),path.includes('/calendar/')?45000:path.includes('/voice/sessions')?15000:5000);
    try{
      const response=await fetch(`${API}${path}`,{credentials:'include',...options,headers:{'Content-Type':'application/json',...(requestAccount&&!path.startsWith('/api/v1/auth/')?{'X-Vowtrail-Account':requestAccount}:{}),...(options.headers||{})},signal:controller.signal});
      if(response.status===401&&!path.endsWith('/auth/login')&&requestAccount===activeAccountId)window.dispatchEvent(new Event('auth-expired'));
      if(!response.ok){const data=await response.json().catch(()=>({}));const error=new Error(typeof data.detail==='string'?data.detail:'Request rejected. Check the entered details.');error.http=true;throw error;}
      return response.status===204?null:response.json();
    }catch(e){
      if(e.http)throw e;
      if(readOnly&&attempt===0)continue;
      throw new Error(e.name==='AbortError'?'The server took too long to respond. Please retry.':'Cannot reach the Vowtrail API. Reconnecting automatically; your saved data is unchanged.');
    }finally{clearTimeout(timer);}
  }
}

function VoiceCard({ onClose, onDraft, onPending, onFinished }) {
  const [credentials, setCredentials] = useState(null); const [error, setError] = useState(''); const [busy, setBusy] = useState(false); const [captured, setCaptured] = useState('');
  useEffect(()=>{return ()=>{if(credentials?.session_id)request(`/api/v1/voice/sessions/${credentials.session_id}`,{method:'DELETE'}).catch(()=>{});};},[credentials]);
  const mounted=useRef(true);
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
  const connect = async () => { setBusy(true); setError(''); try { const next=await request('/api/v1/voice/sessions', { method: 'POST' }); if(!mounted.current){await request(`/api/v1/voice/sessions/${next.session_id}`,{method:'DELETE'});return;} setCredentials(next); } catch (e) { setError(e.message); } finally { setBusy(false); } };
  const stop = (sessionId = credentials?.session_id) => { setCredentials(current => current?.session_id === sessionId ? null : current); if (sessionId) request(`/api/v1/voice/sessions/${sessionId}`, { method: 'DELETE' }).catch(() => {}); };
  const retry = () => { stop(credentials?.session_id); connect(); };
  return <div className="modal-scrim" onMouseDown={e => {if(e.target === e.currentTarget){stop();onClose();}}}><section className="voice-modal">
    <button className="icon-button close" onClick={()=>{stop();onClose();}} aria-label="Close"><X size={18}/></button>
    <div className="mic-orb"><div><Mic size={23}/></div></div><p className="eyebrow center">VOICE SESSION</p><h2>Let’s get it out<br/>of your head.</h2>
    {credentials ? <Suspense fallback={<p className="muted">Connecting to your voice session…</p>}><VoiceSession key={credentials.session_id} credentials={credentials} onText={setCaptured} onPending={onPending} onStop={()=>stop(credentials.session_id)} onRetry={retry} onFinished={()=>{stop(credentials.session_id);onFinished();onClose();}}/></Suspense> : <><p className="muted center">Talk it through. I’ll help you find the next step.</p><button className="primary-button wide" disabled={busy} onClick={connect}>{busy ? <LoaderCircle className="spin" size={17}/> : <Mic size={17}/>} Start listening</button></>}
    {error && <p className="error-text">{error}</p>}{captured && <button className="text-button" onClick={() => { onDraft(captured); stop(); onClose(); }}>Review this as a commitment <ArrowUpRight size={14}/></button>}
  </section></div>;
}

function Login({ onLogin }) {
  const [signup,setSignup]=useState(false),[name,setName]=useState(''),[username,setUsername]=useState(''),[password,setPassword]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const submit=async e=>{e.preventDefault();setBusy(true);setError('');try{const profile=await request('/api/v1/auth/'+(signup?'signup':'login'),{method:'POST',body:JSON.stringify({username,password,...(signup?{name}:{})})});setPassword('');onLogin(profile);}catch(e){setError(e.message);}finally{setBusy(false);}};
  return <main className="login-screen"><div className="login-card"><div className="brand-mark"><Heart size={16}/></div><p className="eyebrow center">YOUR OWN SPACE</p><h1>{signup?'Create your account':'Welcome back'}</h1><p className="muted center">Your memories, plans and Calendar stay private to your account.</p><form onSubmit={submit}>
    {signup&&<><label className="field-label" htmlFor="signup-name">Name</label><input id="signup-name" autoComplete="name" required maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></>}
    <label className="field-label" htmlFor="username">Username (email address)</label><input id="username" type="email" autoComplete="username" required maxLength={254} value={username} onChange={e=>setUsername(e.target.value)} placeholder="you@example.com"/>
    <label className="field-label" htmlFor="password">Password</label><input id="password" type="password" autoComplete={signup?'new-password':'current-password'} required minLength={signup?12:1} maxLength={256} value={password} onChange={e=>setPassword(e.target.value)} placeholder={signup?'At least 12 characters':'Your password'}/>
    <button className="primary-button wide" disabled={busy}>{busy?'Please wait…':signup?'Create account':'Sign in'} <ArrowUpRight size={16}/></button></form>
    {error&&<p className="error-text" role="alert">{error}</p>}<button className="text-button" disabled={busy} onClick={()=>{setSignup(!signup);setPassword('');setError('');}}>{signup?'Already have an account? Sign in':'New to Vowtrail? Create an account'}</button>
    <small className="secure-note"><LockKeyhole size={13}/> Each account connects its own Google Calendar.</small></div></main>;
}

export default function App(){
  const [account,setAccount]=useState(undefined);
  const signedIn=profile=>{activeAccountId=profile.id;setAccount(profile);};
  const signedOut=()=>{activeAccountId=null;setAccount(null);};
  useEffect(()=>{request('/api/v1/auth/me').then(signedIn).catch(signedOut);window.addEventListener('auth-expired',signedOut);return()=>window.removeEventListener('auth-expired',signedOut);},[]);
  if(account===undefined)return <div className="loading"><LoaderCircle className="spin"/></div>;
  if(!account)return <Login onLogin={signedIn}/>;
  return <MainApp key={account.id} account={account} onLogout={signedOut}/>;
}

function MainApp({account,onLogout}) {
  const [proposal,setProposal]=useState(null);
  const [calendarProposal,setCalendarProposal]=useState(null);
  const [inbox,setInbox]=useState(false);
  const authed=true; const [tab, setTab] = useState('Dashboard'); const [voiceOpen, setVoiceOpen] = useState(false); const [commitments, setCommitments] = useState([]); const [people, setPeople] = useState([]); const [projects, setProjects] = useState([]); const [notifications, setNotifications] = useState([]); const [health, setHealth] = useState({}); const [query, setQuery] = useState(''); const [commitmentView,setCommitmentView]=useState('open'); const [toast, setToast] = useState(''); const [draft, setDraft] = useState(''); const [selectedPerson, setSelectedPerson] = useState(''); const [selectedProject, setSelectedProject] = useState(''); const [dueAt, setDueAt] = useState(''); const [pending, setPending] = useState(null); const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => { const data = await Promise.all([request('/api/v1/commitments'), request('/api/v1/people'), request('/api/v1/projects'), request('/api/v1/notifications')]); setCommitments(data[0]); setPeople(data[1]); setProjects(data[2]); setNotifications(data[3]); }, []);
  useEffect(() => { request('/api/v1/health').then(setHealth).catch(() => {}); }, []);
  useEffect(() => { if (authed) reload().catch(e => setToast(e.message)); }, [authed, reload]);
  useEffect(() => { const onKeyDown = e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setVoiceOpen(true); } }; window.addEventListener('keydown', onKeyDown); return () => window.removeEventListener('keydown', onKeyDown); }, []);
  useEffect(()=>{if(!authed)return;const timer=setInterval(()=>{if(!document.hidden)reload().catch(()=>{});},5000);return()=>clearInterval(timer);},[authed,reload]);
  const open = useMemo(() => commitments.filter(c => ['open', 'in_progress'].includes(c.status)), [commitments]);
  const overdue = useMemo(() => open.filter(c => c.due_at && new Date(c.due_at) < new Date()), [open]);
  const filtered = useMemo(() => (commitmentView==='open'?open:commitments.filter(c=>c.status==='completed_user_reported')).filter(c => `${c.title} ${c.person_name || ''} ${c.project_name || ''}`.toLowerCase().includes(query.toLowerCase())), [open, commitments, commitmentView, query]);
  const flash = message => { setToast(message); setTimeout(() => setToast(''), 3200); };
  const makeDraft = text => { setDraft(text); setTab('Commitments'); setTimeout(() => document.getElementById('capture-title')?.focus(), 0); };
  const saveDraft = async e => { e.preventDefault(); if (!draft.trim()) return; setBusy(true); try { const p = await request('/api/v1/actions/commitments/prepare', { method: 'POST', body: JSON.stringify({ title: draft.trim(), source_text: draft.trim(), due_at: dueAt ? new Date(dueAt).toISOString() : null, person_id: selectedPerson || null, project_id: selectedProject || null }) }); setPending(p); setDraft(''); } catch (e) { flash(e.message); } finally { setBusy(false); } };
  const confirm = async () => { if (!pending) return; setBusy(true); try { const result = await request(`/api/v1/actions/${pending.action_id}/confirm`, { method: 'POST' }); if (result.verified) { setPending(null); await reload(); flash('Saved to your commitments.'); } } catch (e) { flash(e.message); } finally { setBusy(false); } };
  const complete = async c => { try { await request(`/api/v1/commitments/${c.id}/complete`, { method: 'POST', body: JSON.stringify({ source: 'app' }) }); await reload(); flash('Marked complete — based on your confirmation.'); } catch (e) { flash(e.message); } };





  const logout = async () => { setVoiceOpen(false); await request('/api/v1/auth/logout', { method: 'POST' }).catch(() => {}); onLogout(); };
  const nav = [{name:'Dashboard',icon:LayoutGrid},{name:'Communication',icon:Activity},{name:'Calendar',icon:CalendarDays},...Object.keys(modules).map(name=>({name,icon:Sparkles})),{name:'Promise preflight',icon:Clock3},{ name: 'Commitments', icon: Check, count: open.length }, { name: 'People & projects', icon: Users }];
  return <div className="app-shell">
    <aside className="sidebar"><div className="brand"><span className="brand-mark"><Heart size={15}/></span><span>vowtrail<small>YOUR LIFE, CONNECTED</small></span></div><div className="side-caption">YOUR SPACE</div><nav>{nav.map(({name, icon:Icon, count})=><button key={name} aria-label={name} title={name} className={`nav-item ${tab===name?'active':''}`} onClick={()=>setTab(name)}><Icon size={17}/><span>{name}</span>{count>0&&<b>{count}</b>}</button>)}</nav><div className="sidebar-bottom"><div className="privacy-card"><span className="privacy-icon"><ShieldCheck size={15}/></span><span><strong>Your space is private</strong><small>Only you can see what’s here.</small></span></div><button className="profile-button"><span className="avatar">Y</span><span><strong>{account.name}</strong><small>{account.email}</small></span><ChevronDown size={15}/></button><button className="quiet-link" onClick={logout}><LogOut size={13}/> Sign out</button></div></aside>
    <main className="main-panel"><header className="topbar"><div className="crumb">Your space <span>/</span> <strong>{tab}</strong></div><div className="top-actions"><button className="primary-button" onClick={()=>setVoiceOpen(true)}><Mic size={16}/> Talk</button><span className="today-label">{new Intl.DateTimeFormat('en', {weekday:'short',month:'short',day:'numeric'}).format(new Date())}</span><button className="icon-button bell" aria-label="Notifications" onClick={()=>setInbox(true)}><Bell size={17}/>{notifications.some(n=>!n.read_at)&&<i/>}</button><button className="avatar small-avatar" aria-label="Your profile" title={account.email}>{account.name.slice(0,1).toUpperCase()}</button></div></header>
      <section className="page-content">{inbox&&<div className="modal-scrim"><section className="record-editor" role="dialog" aria-label="Notifications"><button onClick={()=>setInbox(false)}>Close</button><h2>Notifications</h2><p>Deadlines and saved-record changes. Checked every minute while the reminder service runs.</p>{notifications.map(n=><article className="work-card" key={n.id}><p>{n.body}</p><small>{new Date(n.created_at).toLocaleString()}</small>{!n.read_at&&<button onClick={async()=>{try{await request('/api/v1/notifications/'+n.id+'/read',{method:'POST'});await reload();}catch(e){flash(e.message);}}}>Mark read</button>}</article>)}{!notifications.length&&<p>Nothing needs attention right now.</p>}</section></div>}
        {(modules[tab] || ['Dashboard','Promise preflight','Communication'].includes(tab))&&<Workspace tab={tab} request={request} proposal={voiceOpen?null:proposal} onProposalDone={()=>setProposal(null)} onChanged={reload}/> }
        {tab==='Dashboard'&&<><button className="voice-banner" onClick={()=>setVoiceOpen(true)}><span className="banner-icon"><WandSparkles size={19}/></span><span className="banner-copy"><strong>Something on your mind?</strong><small>Say it naturally. We’ll find the next step together.</small></span><span className="banner-cta">Start a conversation <ArrowUpRight size={15}/></span><div className="banner-deco">✳</div></button>
          <div className="section-heading"><div><h2>Your open loops</h2><p>The things you said you’d get to.</p></div><button className="quiet-link" onClick={()=>setTab('Commitments')}>See all <ArrowUpRight size={14}/></button></div>
          <div className="loop-list">{open.slice(0,4).map(c=><CommitmentRow key={c.id} item={c} onComplete={complete}/>)}</div>{!open.length&&<EmptyState onClick={()=>setVoiceOpen(true)}/>}
          <div className="lower-grid"><div className="surface snapshot"><div className="surface-head"><div><p className="eyebrow">AT A GLANCE</p><h3>Your week, gently</h3></div><CalendarDays size={18}/></div><p className="snapshot-copy">{open.length ? `You have ${open.length} open commitment${open.length===1?'':'s'} to keep in view.` : 'Your week is clear. Let’s keep it that way.'}</p><div className="snapshot-stats"><span><Clock3 size={15}/>{overdue.length} overdue</span><span><Check size={15}/>{commitments.filter(x=>x.status==='completed_user_reported').length} completed</span></div></div><div className="surface people-peek"><div className="surface-head"><div><p className="eyebrow">YOUR PEOPLE</p><h3>Keep context close</h3></div><Users size={18}/></div><p className="snapshot-copy">{people.length?`${people.length} people connected to your commitments.`:'Add the people who are part of your story.'}</p><button className="quiet-link" onClick={()=>setTab('People & projects')}>View your people <ArrowUpRight size={14}/></button></div></div>
          <div className="integration-row"><span className="integration-dot"/><span><strong>Calendar</strong><small>Manage your schedule</small></span><button onClick={()=>setTab('Calendar')}>Connect <ArrowUpRight size={13}/></button></div>
        </>}
        {tab==='Commitments'&&<><div className="subpage-title"><div><p className="eyebrow">FOLLOW THROUGH, YOUR WAY</p><h1>Your commitments</h1><p className="muted">Every promise, with the context around it.</p></div><button className="primary-button" onClick={()=>setVoiceOpen(true)}><Mic size={16}/> Talk it through</button></div><form className="capture-form" onSubmit={saveDraft}><div className="capture-title"><Sparkles size={16}/><strong>Capture a commitment</strong><small>It won’t save until you review and confirm.</small></div><div className="capture-input"><input id="capture-title" value={draft} onChange={e=>setDraft(e.target.value)} placeholder="What did you promise to do?" maxLength={300}/><input aria-label="Due date and time" title="Optional due date and time" type="datetime-local" value={dueAt} onChange={e=>setDueAt(e.target.value)}/>{people.length>0&&<select aria-label="Link a person" value={selectedPerson} onChange={e=>setSelectedPerson(e.target.value)}><option value="">Person…</option>{people.map(p=><option key={p.id} value={p.id}>{p.display_name}</option>)}</select>}{projects.length>0&&<select aria-label="Link a project" value={selectedProject} onChange={e=>setSelectedProject(e.target.value)}><option value="">Project…</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>}<button className="primary-button" disabled={!draft.trim()||busy}>{busy?<LoaderCircle size={16} className="spin"/>:<ArrowUpRight size={16}/>} Review</button></div></form><div className="list-toolbar"><div className="filter-tabs"><button className={commitmentView==='open'?'selected':''} onClick={()=>setCommitmentView('open')}>Open <span>{open.length}</span></button><button className={commitmentView==='completed'?'selected':''} onClick={()=>setCommitmentView('completed')}>Completed</button></div><label className="search-box"><Search size={15}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Find a commitment"/></label></div><div className="loop-list full-list">{filtered.map(c=><CommitmentRow key={c.id} item={c} onComplete={complete}/>)}</div>{!filtered.length&&<EmptyState onClick={()=>setVoiceOpen(true)}/>}</>}
        {tab==='Calendar'&&<Calendar request={request} incoming={voiceOpen?null:calendarProposal} onDone={()=>setCalendarProposal(null)}/>}{tab==='People & projects'&&<PeopleProjects request={request} people={people} projects={projects} commitments={commitments} reload={reload}/>}

      </section>
    </main>
    <aside className="right-rail"><div className="rail-top"><span>VOWTRAIL NOTES</span><button className="icon-button" aria-label="Settings" onClick={()=>flash('Settings will be available soon.')}><Settings2 size={17}/></button></div><div className="rail-orb"><div><Heart size={18}/></div></div><p className="eyebrow center">YOUR QUIET CORNER</p><h3>A place to put<br/>things down.</h3><p className="rail-copy">Say what’s on your mind. We’ll keep the thread so you don’t have to.</p><button className="rail-talk" onClick={()=>setVoiceOpen(true)}><Mic size={15}/> Start a conversation</button><div className="rail-divider"/><div className="rail-note"><span className="note-icon"><CircleHelp size={15}/></span><span><strong>How does memory work?</strong><small>Conversations stay searchable. Explicit preferences help Vowtrail respond your way.</small><button onClick={()=>setTab('Commitments')}>View commitments <ArrowUpRight size={12}/></button></span></div><div className="rail-footer"><ShieldCheck size={13}/> PRIVATE BY DESIGN</div></aside>
    {pending&&!voiceOpen&&<div className="modal-scrim"><section className="confirm-modal"><button className="icon-button close" onClick={()=>setPending(null)} aria-label="Cancel"><X size={18}/></button><div className="confirm-icon"><Check size={18}/></div><p className="eyebrow center">BEFORE THIS BECOMES A MEMORY</p><h2>Does this feel right?</h2><div className="confirmation-detail"><strong>{pending.summary.title}</strong><small>{pending.summary.due_at?`Due ${new Date(pending.summary.due_at).toLocaleString()}`:'No due date'}{pending.summary.person_name?` · For ${pending.summary.person_name}`:''}{pending.summary.project_name?` · ${pending.summary.project_name}`:''}</small><small>Source: “{pending.summary.source_text}”</small></div><p className="muted center">This will be saved as a confirmed commitment. You can edit or remove it later.</p><div className="confirm-actions"><button className="secondary-button" onClick={()=>setPending(null)}>Not yet</button><button className="primary-button" onClick={confirm} disabled={busy}>{busy?<LoaderCircle className="spin" size={16}/>:<Check size={16}/>} Confirm & save</button></div><small className="secure-note"><ShieldCheck size={13}/> Confirmation expires in 5 minutes.</small></section></div>}
    {voiceOpen&&<VoiceCard onClose={()=>{setVoiceOpen(false);}} onFinished={()=>{setCalendarProposal(null);setProposal(null);setPending(null);reload();}} onDraft={makeDraft} onPending={value=>{if(value.calendar){setCalendarProposal(value.calendar);setTab('Calendar');}else if(value.workspace){setProposal(value.workspace);setTab(Object.keys(modules).find(k=>modules[k]===value.workspace.kind)||'Context & agreements');}else setPending(value);}}/>}{toast&&<div className="toast"><Check size={15}/>{toast}</div>}
  </div>;
}

function CommitmentRow({item,onComplete}) { const completed=item.status==='completed_user_reported'; const overdue=!completed&&item.due_at&&new Date(item.due_at)<new Date(); return <article className="commitment-row"><button className="check-button" disabled={completed} onClick={()=>onComplete(item)} aria-label="Mark complete"><Check size={14}/></button><div className="commitment-detail"><strong>{item.title}</strong><div className="commitment-meta">{item.person_name&&<span><Users size={12}/>{item.person_name}</span>}{item.project_name&&<span><Command size={12}/>{item.project_name}</span>}{item.due_at&&<span className={overdue?'overdue':''}><Clock3 size={12}/>{new Date(item.due_at).toLocaleDateString()}</span>}</div></div><span className="row-status">{completed?'COMPLETED':overdue?'OVERDUE':'OPEN'}</span></article>; }
function EmptyState({onClick}) { return <div className="empty-state"><div><Sparkles size={20}/></div><strong>A little space to breathe.</strong><p>Nothing open right now. Capture the next thing when you’re ready.</p><button className="quiet-link" onClick={onClick}>Start a conversation <ArrowUpRight size={14}/></button></div>; }
