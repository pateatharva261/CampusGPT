
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { useAuth } from "./context/AuthContext";

import Login from "./pages/Login";
import Register from "./pages/Register";
import Dashboard from "./pages/Dashboard";
import Chat from "./pages/Chat";
import LearningResources from "./pages/LearningResources";

function Home() {
  const { user, loading } = useAuth();

  if (loading) return <p>Loading CampusGPT...</p>;

  return (
    <Navigate
      to={
        user
          ? user.role === "admin"
            ? "/admin"
            : "/dashboard"
          : "/login"
      }
      replace
    />
  );
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/chat" element={<Chat />} />

        {/* Learning Resources */}
        <Route
          path="/learning-resources"
          element={<LearningResources />}
        />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
