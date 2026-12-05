
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  Link,
} from 'react-router-dom'

import Home from './pages/Home'
import Solution from './pages/Solution'
import Operations from './Operations'

import './styles/landing.css'

function App() {
  return (
    <BrowserRouter>
      <Routes>

        <Route
          path="/"
          element={<Home />}
        />

        <Route
          path="/solution"
          element={<Solution />}
        />

        <Route
          path="/operations"
          element={
            <div className="operations-route">
              <header className="operations-navigation">
                <Link to="/">Sasyachakra — Home</Link>
                <Link to="/solution">Our Solution</Link>
              </header>

              <Operations />
            </div>
          }
        />

        <Route
          path="*"
          element={<Navigate to="/" replace />}
        />

      </Routes>
    </BrowserRouter>
  )
}

export default App
