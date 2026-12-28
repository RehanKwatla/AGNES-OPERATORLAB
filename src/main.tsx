import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles.css'
import './styles-extra.css'
import './landing.css'
import './dashboard.css'
import './chrome.css'
import './onboarding/onboarding.css'
import './fonts.css'

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
