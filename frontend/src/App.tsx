import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useParams } from "react-router-dom";
import { getHealth } from "./api";
import PrepPackPage from "./pages/PrepPack";
import Profile from "./pages/Profile";
import Slots from "./pages/Slots";
import TaskDetail from "./pages/TaskDetail";
import TaskList from "./pages/TaskList";
import TodaysPlan from "./pages/TodaysPlan";

// The old task-level prep URL no longer exists; send people to the task without generating anything.
function OldPrepRedirect() {
  const { id } = useParams();
  return <Navigate to={`/tasks/${id}`} replace />;
}

type Health = "checking" | "ok" | "unavailable";

export default function App() {
  const [health, setHealth] = useState<Health>("checking");

  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((h) => !cancelled && setHealth(h.status === "ok" ? "ok" : "unavailable"))
      .catch(() => !cancelled && setHealth("unavailable"));
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="app">
      <nav className="main-nav" aria-label="Main">
        <NavLink to="/" end>
          Today's Plan
        </NavLink>
        <NavLink to="/tasks" end>
          All Tasks
        </NavLink>
        <NavLink to="/profile">About Me</NavLink>
        <NavLink to="/settings/slots">Time Slots</NavLink>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<TodaysPlan />} />
          <Route path="/tasks" element={<TaskList />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/settings/slots" element={<Slots />} />
          <Route path="/tasks/:id" element={<TaskDetail />} />
          <Route path="/tasks/:taskId/steps/:stepId/prep" element={<PrepPackPage />} />
          <Route path="/tasks/:id/prep" element={<OldPrepRedirect />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="muted">Backend: {health === "checking" ? "checking…" : health}</footer>
    </div>
  );
}
