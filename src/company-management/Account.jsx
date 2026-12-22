import React,{useState} from 'react'
import {login,request} from './api'
import {ArrowRight, Building2} from 'lucide-react'

const titles={
  'accept-invite':'Accept invitation',
  login:'Administrator sign in',register:'Create account','verify-email':'Verify email',
  'forgot-password':'Forgot password','reset-password':'Reset password','change-password':'Change password'
}

export function linkData(){
  const [page,query]=location.hash.slice(2).split('?')
  const search=new URLSearchParams(location.search)
  const invite=page==='accept-invite'||location.pathname==='/accept-invite'
  if(!invite&&!['verify-email','reset-password'].includes(page))return {page:'login'}
  const token=new URLSearchParams(query).get('token')||search.get('token')
  search.delete('token')
  history.replaceState(null,'','/'+(search.size?'?'+search:'')+'#/')
  if(invite)return {page:'accept-invite',token}
  return {page,token}
}

export default function Account({initial,onLogin,onChange,onCancel}){
  const [page,setPage]=useState(initial.page)
  const [message,setMessage]=useState('')
  const [error,setError]=useState('')
  const [pending,setPending]=useState(false)
  const signIn=page==='login',register=page==='register',forgot=page==='forgot-password'
  const invite=page==='accept-invite'
  const verify=page==='verify-email',reset=page==='reset-password',change=page==='change-password'
  function go(next,notice=''){
    setError('')
    setMessage(notice)
    setPage(next)
  }
  async function submit(e){
    e.preventDefault()
    const data=Object.fromEntries(new FormData(e.currentTarget))
    if(data.confirm_password && data.password!==data.confirm_password){
      setError('Passwords do not match.')
      return
    }
    setPending(true)
    setError('')
    try{
      if(signIn){
        await login(data.username,data.password,!!data.remember_me)
        onLogin()
      }else if(invite){
        await request('invitations/accept','POST',{token:data.token,full_name:data.full_name,password:data.password})
        go('accepted','Invitation accepted. Your employee account is active.')
      }else{
        await request('auth/'+page,'POST',data)
        if(change||reset)onChange()
        go('login',register?'Account created. Please sign in.':
          forgot?'If the account exists, check your email for the next step.':
          verify?'Email verified. Sign in to continue.':'Password updated. Please sign in again.')
      }
    }catch(err){setError(err.message)}
    finally{setPending(false)}
  }
  if(page==='accepted')return <div className="cm"><p role="status">{message}</p></div>
  return <div className="cm account"><form key={page} onSubmit={submit}>
    <div className="brand"><Building2/>Super Admin</div>
    <h1>{titles[page]}</h1>
    {message&&<p role="status">{message}</p>}
    {invite&&<label>Full name<input name="full_name" autoComplete="name" maxLength={120} required/></label>}
    {register&&<>
      <label>Full name<input name="full_name" autoComplete="name" maxLength={120} required/></label>
      <label>Company name<input name="company_name" autoComplete="organization" maxLength={120} required/></label>
    </>}
    {signIn&&<label>Email or username<input name="username" autoComplete="username" required/></label>}
    {(register||forgot)&&<label>Email<input type="email" name="email" autoComplete="email" required/></label>}
    {(verify||reset||invite)&&<label>Single-use token<input name="token" type="password" defaultValue={initial.token||''} autoComplete="off" required/></label>}
    {change&&<label>Current password<input name="current_password" type="password" autoComplete="current-password" required/></label>}
    {signIn?<><label>Password<input name="password" type="password" autoComplete="current-password" required/></label>
      <label><input type="checkbox" name="remember_me"/>Remember me for 7 days</label></>:
      !verify&&!forgot&&<>
        <label>New password (12–256 characters)<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={256} required/></label>
        <label>Confirm password<input name="confirm_password" type="password" autoComplete="new-password" required/></label>
      </>}
    {error&&<p role="alert">{error}</p>}
    <button disabled={pending}>{pending?'Please wait…':signIn?'Sign in':forgot?'Send recovery link':titles[page]}<ArrowRight/></button>
    <div className="line">
      {change?<button disabled={pending} type="button" className="plain" onClick={onCancel}>Cancel</button>:
        (signIn?['register','forgot-password']:['login']).map(next=>
          <button disabled={pending} type="button" className="plain" key={next} onClick={()=>go(next)}>{titles[next]}</button>)}
    </div>
  </form></div>
}
