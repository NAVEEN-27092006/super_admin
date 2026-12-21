import React,{useEffect,useState} from 'react'
import {useSearchParams} from 'react-router-dom'
import {demo,load,request,login,logout} from './api'
import {Table,Field,Select} from './controls'
import {Employees,Groups,Invitations} from './People'
import './theme.css'

const logs=[
  ['Employee','Maya Lee','Operations','Update','Group membership','2026-05-04 14:30','Success','S-31 · active'],
  ['API','Sam Ray','Finance','View','Payments','2026-05-04 13:00','Denied','S-29 · ended'],
  ['Employee','Sam Ray','Finance','Create','Invitation','2026-05-03 08:10','Success','S-29 · ended'],
  ['API','Maya Lee','Operations','View','Orders','2026-05-02 09:11','Success','S-24 · ended']
]
const columns=['Source','Employee','Group','Action','Resource','Date and time (UTC)','Status','Session']
function Monitoring(){
  const [filters,set]=useState({})
  return <><p>Mock activity and sessions · Development sample only</p>
    <div className="line">{[0,1,2,3,6,5].map(i=>{
      const props={label:i===5?'Date':columns[i],value:filters[i]||'',set:v=>set({...filters,[i]:v})}
      return i===5?<Field key={i} {...props} type="date"/>:<Select key={i} {...props} options={[['','All'],...new Set(logs.map(r=>r[i]))]}/>
    })}<button className="plain" onClick={()=>set({})}>Clear</button></div>
    <Table heads={columns} rows={logs.filter(r=>Object.entries(filters).every(([i,v])=>!v||r[i].startsWith(v))).map(r=>[r[5],...r])}/></>
}

function Overview({dashboard:d,go}){
  return <><section><h2>{d.company.name}</h2><p>{d.company.description}</p>{[d.company.email,d.company.address].filter(Boolean).join(' · ')}</section>
    <div className="stats">{[['Employees',d.employees],['Active employees',d.active,'Employees'],['Groups',d.groups],['Pending invitations',d.pending,'Invitations']].map(([label,count,page])=>
      <button key={label} onClick={()=>go(page||label)}>{label}<strong>{count}</strong></button>)}</div>
    <div className="grid"><section><h3>Connected apps · Mock</h3>Inventory, Orders</section>
      <section><h3>Subscription · Mock</h3>Business · Monthly</section></div>
    <h3>Recent administrative activity · Mock</h3>
    <Table heads={['Administrator','Action','Resource','UTC']} rows={logs.filter(r=>r[0]==='Employee').map(r=>[r[5],r[1],r[3],r[4],r[5]])}/>
  </>
}

function Settings({dashboard,save}){
  const [data,set]=useState(dashboard.company)
  const field=key=>({value:data[key],set:v=>set({...data,[key]:v})})
  return <form onSubmit={e=>{e.preventDefault();save('settings','PUT',data)}}>
    <div className="grid">
      <Field label="Company name" required maxLength={120} {...field('name')}/>
      <Field label="Contact email" required type="email" {...field('email')}/>
      <Field label="Address" maxLength={500} {...field('address')}/>
      <Field label="Logo reference" maxLength={500} {...field('logo')}/>
      <label>Description<textarea maxLength={2000} value={data.description} onChange={e=>field('description').set(e.target.value)}/></label>
      <Select label="Date format" options={[['ISO','YYYY-MM-DD'],['UK','DD/MM/YYYY'],['US','MM/DD/YYYY']]} {...field('date_format')}/>
    </div><p>Subscription · Business, monthly (mock)</p><button>Save settings</button>
  </form>
}

export const pages={Overview,Employees,Groups,Invitations,Monitoring,Settings}

export function Feedback({busy,error,retry}){
  if(error)return <p role="alert">{error} <button className="plain" onClick={retry}>Refresh data</button></p>
  return busy?<p role="status">Loading company data…</p>:null
}

export default function CompanyManagement(){
  const [authenticated,setAuthenticated]=useState(demo)
  const [message,setMessage]=useState('')
  const [pending,setPending]=useState(false)
  useEffect(()=>{
    const end=()=>setAuthenticated(false)
    window.addEventListener('admin-logout',end)
    return ()=>window.removeEventListener('admin-logout',end)
  },[])
  async function submit(event){
    event.preventDefault()
    const form=new FormData(event.currentTarget)
    setPending(true)
    setMessage('')
    try{
      await login(form.get('username'),form.get('password'))
      setAuthenticated(true)
    }catch(e){setMessage(e.message)}
    finally{setPending(false)}
  }
  if(authenticated)return <Dashboard signOut={()=>logout().catch(()=>setMessage('Signed out locally. Server revocation could not be confirmed.'))}/>
  return <div className="cm"><form onSubmit={submit} style={{maxWidth:420,margin:'8vh auto'}}>
    <h1>Administrator sign in</h1>
    <label>Username<input name="username" autoComplete="username" required/></label>
    <label>Password<input name="password" type="password" autoComplete="current-password" required/></label>
    {message&&<p role="alert">{message}</p>}
    <button disabled={pending}>{pending?'Signing in…':'Sign in'}</button>
  </form></div>
}

function Dashboard({signOut}){
  const [params,setParams]=useSearchParams()
  const page=Object.hasOwn(pages,params.get('companyTab'))?params.get('companyTab'):'Overview'
  const Page=pages[page]
  const open=params.get('record')||''
  function go(tab,id=''){
    const next=new URLSearchParams(params)
    next.set('companyTab',tab)
    if(id)next.set('record',id)
    else next.delete('record')
    setParams(next)
  }
  const [data,setData]=useState(null)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(true)
  const [revision,reload]=useState(0)
  const refresh=()=>{setData(null);setBusy(true);setError('');reload(n=>n+1)}
  useEffect(()=>{
    let live=true
    load().then(d=>{if(live)setData(d)}).catch(e=>{if(live){setData(null);setError(e.message)}})
      .finally(()=>{if(live)setBusy(false)})
    return ()=>{live=false}
  },[revision])
  async function save(path,method,body,close=false){
    setBusy(true)
    setError('')
    try{
      await request(path,method,body)
      if(close||method==='DELETE')go(page)
      refresh()
    }catch(e){setBusy(false);setError(e.message)}
  }
  function date(value){
    const [y,m,d]=value.slice(0,10).split('-')
    return {ISO:value.slice(0,10),UK:[d,m,y].join('/'),US:[m,d,y].join('/')}[data.dashboard.company.date_format]
  }
  return <div className="cm">
    {import.meta.env.DEV && import.meta.env.VITE_LOCAL_DEMO==='true' && <p>Local demo · SQLite data resets when the API restarts.</p>}
    <nav aria-label="Company management">{Object.keys(pages).map(p=>
      <button key={p} disabled={busy} aria-current={p===page?'page':undefined} onClick={()=>go(p)}>{p}</button>)}
      {!demo&&<button onClick={signOut}>Sign out</button>}</nav>
    <div className="line"><h1>{page}</h1><button disabled={busy} className="plain" onClick={refresh}>Refresh</button></div>
    <Feedback busy={busy} error={error} retry={refresh}/>
    {data&&<fieldset className="content" disabled={busy} key={page+':'+open+':'+revision}>
      <Page {...data} {...{save,go,open,date}} select={id=>go(page,id)}/>
    </fieldset>}
  </div>
}
