
import { useAuth } from "../context/AuthContext";
import { Navigate, useNavigate } from "react-router-dom";

import {
  MessageSquare,
  Plus,
  BookOpen,
  FileText,
  Clock,
  LogOut,
} from "lucide-react";

import "./Dashboard.css";

function Dashboard() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const role = typeof user?.role === "string" ? user.role.trim().toLowerCase() : "";

  if (role !== "student") {
    return <Navigate to={role === "admin" ? "/admin" : "/login"} replace />;
  }

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const openLearningResources = () => {
    navigate("/learning-resources");
  };

  return (
    <div className="dashboard-layout">

      {/* Sidebar */}
      <aside className="dashboard-sidebar">

        <a className="sidebar-brand" href="/" target="_blank" rel="noopener noreferrer" aria-label="Open CampusGPT Student Dashboard in a new tab">
          Campus<span>GPT</span>
        </a>

        <button
          className="new-chat-btn"
          onClick={() => navigate("/chat")}
        >
          <Plus size={18} /> New Chat
        </button>

        <p className="sidebar-heading">Workspace</p>

        <button
          className="sidebar-link"
          onClick={() => navigate("/chat")}
        >
          <MessageSquare size={17} />
          Chat Assistant
        </button>

        <button
          className="sidebar-link"
          onClick={openLearningResources}
        >
          <BookOpen size={17} />
          Learning Resources
        </button>

        <button
          className="sidebar-link"
          onClick={() => navigate("/learning-resources")}
        >
          <FileText size={17} />
          University Documents
        </button>

        <p className="sidebar-heading">Recent Chats</p>

        <button
          className="sidebar-link"
          onClick={() => navigate("/chat")}
        >
          <Clock size={17} />
          Chat History
        </button>

        {/* Student Profile */}
        <div className="sidebar-profile">

          <p>{user?.full_name || "Student"}</p>
          <small>{user?.email}</small>

          <button
            onClick={handleLogout}
            className="sidebar-link"
          >
            <LogOut size={16} />
            Logout
          </button>

        </div>

      </aside>

      {/* Main Dashboard */}
      <main className="dashboard-main">

        <div className="dashboard-topbar">
          <h2>Student Dashboard</h2>
          <span>University Knowledge Assistant</span>
        </div>

        <section className="dashboard-welcome">

          <h1>
            Hello, <span>{user?.full_name || "Student"}!</span>
          </h1>

          <p>
            Welcome to CampusGPT. Your AI-powered university
            knowledge assistant is ready to help you.
          </p>

          <div className="dashboard-cards">

            {/* Ask CampusGPT */}
            <div
              className="dashboard-card"
              onClick={() => navigate("/chat")}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  navigate("/chat");
                }
              }}
            >
              <MessageSquare size={25} color="#5b55ed" />

              <h3>Ask CampusGPT</h3>

              <p>
                Ask questions about university policies,
                attendance, examinations and academics.
              </p>
            </div>

            {/* Learning Resources */}
            <div
              className="dashboard-card"
              onClick={openLearningResources}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  openLearningResources();
                }
              }}
            >
              <BookOpen size={25} color="#5b55ed" />

              <h3>Learning Resources</h3>

              <p>
                Explore academic information and
                university learning materials.
              </p>
            </div>

            {/* University Documents */}
            <div
              className="dashboard-card"
              onClick={() => navigate("/learning-resources")}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  navigate("/learning-resources");
                }
              }}
            >
              <FileText size={25} color="#5b55ed" />

              <h3>University Documents</h3>

              <p>
                Access information from uploaded university PDF documents.
              </p>
            </div>

            {/* Chat History */}
            <div
              className="dashboard-card"
              onClick={() => navigate("/chat")}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  navigate("/chat");
                }
              }}
            >
              <Clock size={25} color="#5b55ed" />

              <h3>Chat History</h3>

              <p>
                Continue your previous conversations
                with CampusGPT.
              </p>
            </div>

          </div>

        </section>

      </main>

    </div>
  );
}

export default Dashboard;
