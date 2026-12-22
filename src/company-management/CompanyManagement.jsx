import React,{useEffect,useState} from 'react'
import {useSearchParams} from 'react-router'
import {demo,load,request,logout} from './api'
import Account,{linkData} from './Account'
import {Table,Field,Select} from './controls'
import {Employees,Groups,Invitations} from './People'
import './theme.css'

function Monitoring({employees,groups,recent=false}){
  const [filters,set]=useState({})
  const [offset,move]=useState(0)
  const [rows,update]=useState(null)
  const [error,fail]=useState('')
  const limit=recent?5:50
  useEffect(()=>{
    let active=true
    update(null)
    fail('')
    const params=new URLSearchParams({limit,offset})
    for(const [k,v] of Object.entries(filters))if(v)params.set(k,v)
    request('monitoring?'+params).then(data=>{if(active)update(data)})
      .catch(e=>{if(active)fail(e.message)})
    return ()=>{active=false}
  },[filters,offset,limit])
  const control=k=>({value:filters[k]||'',set:v=>{move(0);set({...filters,[k]:v})}})
  const options=items=>[['','All'],...items.map(i=>[i.id,i.name])]
  const label=(items,id)=>items.find(i=>i.id===id)?.name||id||'—'
  const actions=['register','verify-email','login','logout','logout-all','password-reset','password-changed',
    'list','read','create','update','delete','assign','permissions','accept','cancel','expire']
  return <>{!recent&&<div className="line">
    <Select label="Employee" options={options(employees)} {...control('employee')}/>
    <Select label="Group" options={options(groups)} {...control('group')}/>
    <Select label="Action" options={[['','All'],...actions]} {...control('action')}/>
    <Select label="Status" options={[['','All'],'success','denied','failed']} {...control('status')}/>
    <Field label="Date (UTC)" type="date" {...control('date')}/>
    <button className="plain" onClick={()=>{move(0);set({})}}>Clear</button>
  </div>}
  {error?<p role="alert">{error}</p>:!rows?<p role="status">Loading activity…</p>:
    <Table heads={['Actor','Employee','Groups','Operation','Status','UTC']} rows={rows.map(r=>[
      r.id,label(employees,r.actor_id),label(employees,r.employee_id),
      r.group_ids.map(id=>label(groups,id)).join(', ')||'—',r.operation_id||r.action,r.status,
      r.created_at.slice(0,19).replace('T',' ')])}/>}
  {!recent&&rows&&<div className="line">
    <button disabled={!offset} onClick={()=>move(offset-limit)}>Previous</button>
    <button disabled={rows.length<limit} onClick={()=>move(offset+limit)}>Next</button>
  </div>}</>
}

function Overview({dashboard:d,go,employees,groups}){
  return <><section><h2>{d.company.name}</h2><p>{d.company.description}</p>{[d.company.email,d.company.address].filter(Boolean).join(' · ')}</section>
    <div className="stats">{[['Employees',d.employees],['Active employees',d.active,'Employees'],['Groups',d.groups],['Pending invitations',d.pending,'Invitations']].map(([label,count,page])=>
      <button key={label} onClick={()=>go(page||label)}>{label}<strong>{count}</strong></button>)}</div>
    <div className="grid"><section><h3>Connected apps · Mock</h3>Inventory, Orders</section>
      <section><h3>Subscription · Mock</h3>Business · Monthly</section></div>
    <h3>Recent administrative activity</h3>
    <Monitoring employees={employees} groups={groups} recent/>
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
  const [initial]=useState(linkData)
  const [state,setState]=useState(demo?'in':initial.page==='login'?'checking':'out')
  const [error,setError]=useState('')
  useEffect(()=>{
    const end=()=>setState('out')
    window.addEventListener('admin-logout',end)
    if(state==='checking')request('auth/session').then(()=>setState('in')).catch(e=>{
      if(e.message!=='Administrator login required')setError(e.message)
      end()
    })
    return ()=>window.removeEventListener('admin-logout',end)
  },[])
  if(state==='checking')return <p role="status">Checking session…</p>
  async function signOut(all=false){
    try{await logout(all);setError('')}
    catch(e){setError('Sign out failed. Please retry.')}
  }
  return <>{error&&<p role="alert">{error}</p>}
    {state==='in'?<Dashboard signOut={signOut} change={()=>setState('change')}/>:
      <Account initial={state==='change'?{page:'change-password'}:initial}
        onLogin={()=>{setError('');setState('in')}} onChange={()=>setState('out')} onCancel={()=>setState('in')}/>}
  </>
}

function Dashboard({signOut,change}){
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
      {!demo&&<button onClick={()=>signOut()}>Sign out</button>}</nav>
    <div className="line"><h1>{page}</h1><button disabled={busy} className="plain" onClick={refresh}>Refresh</button></div>
    <Feedback busy={busy} error={error} retry={refresh}/>
    {data&&<fieldset className="content" disabled={busy} key={page+':'+open+':'+revision}>
      {page==='Settings'&&!demo&&<div className="line"><button onClick={change}>Change password</button>
        <button className="plain" onClick={()=>signOut(true)}>Sign out everywhere</button></div>}
      <Page {...data} {...{save,go,open,date}} select={id=>go(page,id)}/>
    </fieldset>}
  </div>
}
