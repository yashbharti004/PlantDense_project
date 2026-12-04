import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Toaster } from 'react-hot-toast'
import './index.css'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Toaster
      position="top-right"
      toastOptions={{
        duration: 4000,
        style: {
          background: 'rgba(15, 23, 42, 0.95)',
          color: '#e2e8f0',
          border: '1px solid rgba(45, 138, 78, 0.3)',
          backdropFilter: 'blur(12px)',
          borderRadius: '12px',
          fontFamily: 'Inter, sans-serif',
        },
        success: { iconTheme: { primary: '#2d8a4e', secondary: '#e2e8f0' } },
        error: { iconTheme: { primary: '#ef4444', secondary: '#e2e8f0' } },
      }}
    />
    <App />
  </StrictMode>,
)
