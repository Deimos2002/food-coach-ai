import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/archivo/wdth.css'
import App from '../src/App'
import '../src/index.css'
import { setTokenProvider } from '../src/lib/auth'
import { answer, type Saved } from './answers'
import './demo.css'
import { DemoDate } from './today'

// The app itself is unchanged: only its clock, its sign-in and its server are replaced, before it starts.
const load = window.fetch.bind(window)
const file = (name: string) => load(`${import.meta.env.BASE_URL}data/${name}.json`)
const saved = await (await file('saved')).json() as Saved
setTokenProvider({ getToken: async () => 'none' }) // no one signs in, and no request leaves the page
window.Date = DemoDate as DateConstructor
window.fetch = async (input, init) => {
  const url = new URL(input instanceof Request ? input.url : input)
  if (url.pathname === '/api/export') return file('export')
  const { status, body } = answer(saved, init?.method ?? 'GET', url, init?.body ? JSON.parse(init.body as string) : undefined)
  return Response.json(body, { status })
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
