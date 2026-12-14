import React from 'react'
import ReactDOM from 'react-dom/client'

import App from './App'
import './index.css'
import './lib/i18n'

// The boot placeholder lives in index.html so the page is never white while the
// bundle parses; it is only removed once React has committed.
const boot = document.getElementById('boot')
if (boot) {
  boot.style.opacity = '0'
  window.setTimeout(() => boot.remove(), 200)
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
