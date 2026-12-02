
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useEffect, useState } from "react";
import { useAuth } from "./context/AuthContext";
import Admin from "./pages/Admin";

import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import Chat from "./pages/Chat";
import LearningResources from "./pages/LearningResources";

function normalizeRole(role) {
  return typeof role === "string" ? role.trim().toLowerCase() : "";
}

function homeForRole(role) {
  if (role === "admin") return "/admin";
  if (role === "student") return "/dashboard";
  return "/login";
}

function Home() {
  const { user, loading } = useAuth();

  if (loading) return <p>Loading CampusGPT...</p>;
  return <Navigate to={user ? homeForRole(normalizeRole(user.role)) : "/login"} replace />;
}

function ProtectedRoute({ children, role }) {
  const { user, loading, refreshUser } = useAuth();
  const [roleValidated, setRoleValidated] = useState(false);

  useEffect(() => {
    let active = true;
    refreshUser()
      .catch(() => {
        // refreshUser clears invalid sessions; the route below sends them to login.
      })
      .finally(() => {
        if (active) setRoleValidated(true);
      });

    return () => { active = false; };
  }, [refreshUser]);

  if (loading || !roleValidated) return <p>Loading CampusGPT...</p>;
  if (!user) return <Navigate to="/login" replace />;
  const currentRole = normalizeRole(user.role);
  if (!(["admin", "student"].includes(currentRole))) {
    return <Navigate to="/login" replace />;
  }
  if (role && currentRole !== role) {
    return <Navigate to={homeForRole(currentRole)} replace />;
  }
  return children;
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<ProtectedRoute role="student"><Dashboard /></ProtectedRoute>} />
        <Route path="/admin" element={<ProtectedRoute role="admin"><Admin /></ProtectedRoute>} />
        <Route path="/chat" element={<ProtectedRoute role="student"><Chat /></ProtectedRoute>} />

        {/* Learning Resources */}
        <Route
          path="/learning-resources"
          element={<ProtectedRoute role="student"><LearningResources /></ProtectedRoute>}
        />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
