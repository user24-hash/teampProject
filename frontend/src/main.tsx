import { createRoot } from 'react-dom/client'
import App from './App'
import { installDragScroll } from './dragScroll'
import './styles.css'

installDragScroll() // drag-to-scroll for every wide table
createRoot(document.getElementById('root')!).render(<App />)
