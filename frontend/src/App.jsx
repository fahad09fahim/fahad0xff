import { Routes, Route } from 'react-router-dom'
import Sidebar from './components/Sidebar.jsx'
import { ToastProvider } from './components/ui.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Platform from './pages/Platform.jsx'
import Programs from './pages/Programs.jsx'
import ProgramDetail from './pages/ProgramDetail.jsx'
import Discovery from './pages/Discovery.jsx'
import ReconTargets from './pages/ReconTargets.jsx'
import ReconTarget from './pages/ReconTarget.jsx'
import Changes from './pages/Changes.jsx'
import Review from './pages/Review.jsx'
import Settings from './pages/Settings.jsx'

export default function App() {
  return (
    <ToastProvider>
      <div className="flex h-screen overflow-hidden">
        <Sidebar />
        <main className="flex-1 overflow-y-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/platform" element={<Platform />} />
            <Route path="/programs" element={<Programs />} />
            <Route path="/programs/:id" element={<ProgramDetail />} />
            <Route path="/discovery" element={<Discovery />} />
            <Route path="/recon" element={<ReconTargets />} />
            <Route path="/recon/:id" element={<ReconTarget />} />
            <Route path="/changes" element={<Changes />} />
            <Route path="/review" element={<Review />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>
      </div>
    </ToastProvider>
  )
}
