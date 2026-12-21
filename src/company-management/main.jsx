import React from 'react'
import { createRoot } from 'react-dom/client'
import { HashRouter } from 'react-router-dom'
import CompanyManagement from './CompanyManagement'
createRoot(document.getElementById('root')).render(<HashRouter><CompanyManagement /></HashRouter>)
