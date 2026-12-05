import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import Home from './pages/Home'
import Solution from './pages/Solution'
import DashboardLayout from './components/dashboard/DashboardLayout'
import Overview from './pages/dashboard/Overview'
import Farmers from './pages/dashboard/Farmers'
import Fields from './pages/dashboard/Fields'
import Fleet from './pages/dashboard/Fleet'
import Buyers from './pages/dashboard/Buyers'
import Satellite from './pages/dashboard/Satellite'
import Weather from './pages/dashboard/Weather'
import Harvest from './pages/dashboard/Harvest'
import Scheduling from './pages/dashboard/Scheduling'
import Rescue from './pages/dashboard/Rescue'
import Analytics from './pages/dashboard/Analytics'
import Settings from './pages/dashboard/Settings'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/solution" element={<Solution />} />
        <Route path="/operations" element={<Navigate to="/dashboard" replace />} />

        <Route path="/dashboard" element={<DashboardLayout />}>
          <Route index element={<Overview />} />
          <Route path="farmers" element={<Farmers />} />
          <Route path="fields" element={<Fields />} />
          <Route path="fleet" element={<Fleet />} />
          <Route path="buyers" element={<Buyers />} />
          <Route path="satellite" element={<Satellite />} />
          <Route path="weather" element={<Weather />} />
          <Route path="harvest" element={<Harvest />} />
          <Route path="scheduling" element={<Scheduling />} />
          <Route path="rescue" element={<Rescue />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="settings" element={<Settings />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
