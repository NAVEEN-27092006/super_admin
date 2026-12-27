import {request,login,endSession} from './api.js'
import {el,box,button,form,field,brand,message} from './ui.js'

export const titles = {
  'employee-login':'Employee sign in',employee:'My access',
  login:'Administrator sign in',register:'Create account','forgot-password':'Forgot password',
  'change-password':'Change password','reset-password':'Reset password',
  'verify-email':'Verify email','accept-invite':'Accept invitation'
}

export function account(page,token,notice,go) {
  const employee = page === 'employee-login'
  const signIn = page === 'login' || employee, register = page === 'register', change = page === 'change-password'
  const forgot = page === 'forgot-password', invite = page === 'accept-invite', verify = page === 'verify-email'
  const fields = []
  const add = (label,key,type,autocomplete,options) =>
    fields.push(field(label,key,key === 'token' ? token : '',type,{required:true,autocomplete,...options}))
  if (invite || register) add('Full name','full_name','text','name',{maxLength:120})
  if (register) add('Company name','company_name','text','organization',{maxLength:120})
  if (register || forgot) add('Email','email','email','email')
  if (invite || verify || page === 'reset-password') add('Single-use token','token','password','off')
  if (change) add('Current password','current_password','password','current-password')
  if (signIn) {
    if (employee) {
      add('Work email','email','email','username')
      add('Company name (if invited by multiple companies)','company','text','organization',{required:false,maxLength:120})
    } else add('Email or username','username','text','username')
    add('Password','password','password','current-password')
    if (!employee) fields.push(el('label',Object.assign(el('input'),{type:'checkbox',name:'remember_me'}),'Remember me for 7 days'))
  } else if (!verify && !forgot) {
    add('New password (12–256 characters)','password','password','new-password',{minLength:12,maxLength:256})
    add('Confirm password','confirm_password','password','new-password')
  }

  const feedback = el('div')
  const submit = button(signIn ? 'Sign in' : forgot ? 'Send recovery link' : titles[page],null,'next')
  const links = page === 'login' ? ['register','forgot-password','employee-login'] : change ? ['settings'] : ['login']
  const view = form(async data => {
    if (submit.disabled) return
    if (data.confirm_password && data.confirm_password !== data.password) {
      feedback.replaceChildren(message('Passwords do not match.','alert'))
      return
    }
    submit.disabled = true
    feedback.replaceChildren(message('Please wait…'))
    try {
      if (employee) {
        await login(data,true)
        go('employee')
      } else if (signIn) {
        await login({...data,remember_me:!!data.remember_me})
        go('dashboard')
      } else if (invite) {
        const {full_name,password,token} = data
        await request('invitations/accept','POST',{full_name,password,token})
        go('employee-login','Invitation accepted. Your employee account is active.')
      } else {
        await request('auth/'+page,'POST',data)
        if (change || page === 'reset-password') endSession()
        go('login',register ? 'Account created. Please sign in.' :
          forgot ? 'If the account exists, check your email for the next step.' :
          verify ? 'Email verified. Sign in to continue.' : 'Password updated. Please sign in again.')
      }
    } catch (error) {
      feedback.replaceChildren(message(error.message,'alert'))
    } finally {
      submit.disabled = false
    }
  },brand(),el('h1',titles[page]),notice && message(notice),fields,feedback,submit,
    box('line',links.map(next => button(change ? 'Cancel' : titles[next],() => go(next),null,'plain'))))
  return view
}
