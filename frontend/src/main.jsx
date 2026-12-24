import { createRoot } from 'react-dom/client'
import '@fontsource-variable/geist'
import '@fontsource/newsreader/latin-400-italic.css'
import './index.css'
import { AuthProvider } from './context/AuthContext'
import App from './App'

createRoot(document.getElementById('root')).render(
  <AuthProvider>
    <App />
  </AuthProvider>,
)
