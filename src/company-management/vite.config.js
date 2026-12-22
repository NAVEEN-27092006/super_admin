import {defineConfig, loadEnv} from 'vite'

export default defineConfig(({mode})=>{
  const env=loadEnv(mode,'.','VITE_')
  const api=new URL(env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api')
  return {server:{proxy:{'/api':{target:api.origin,changeOrigin:true}}}}
})
