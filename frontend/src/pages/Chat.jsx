
import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import ReactMarkdown from "react-markdown";

import {
  askQuestion,
  getChatSessions,
  getChatMessages,
} from "../services/chatService";

import {
  Send,
  Plus,
  MessageSquare,
  ArrowLeft,
  FileText,
  LoaderCircle,
  Menu,
  X,
} from "lucide-react";

import "./Chat.css";

function Chat() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const messagesEndRef = useRef(null);

  useEffect(() => {
    loadSessions();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading]);

  const loadSessions = async () => {
    try {
      const data = await getChatSessions();
      setSessions(data.sessions || []);
    } catch (err) {
      console.error("Could not load chat sessions:", err);
    }
  };

  const startNewChat = () => {
    setSessionId(null);
    setMessages([]);
    setQuestion("");
    setError("");
    setMobileMenuOpen(false);
  };

  const openSession = async (id) => {
    setError("");

    try {
      const data = await getChatMessages(id);

      setSessionId(id);
      setMessages(data.messages || []);
      setMobileMenuOpen(false);
    } catch (err) {
      setError("Could not load this conversation.");
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();

    const text = question.trim();

    if (!text || loading) return;

    setError("");
    setQuestion("");

    setMessages((previous) => [
      ...previous,
      {
        role: "user",
        content: text,
      },
    ]);

    setLoading(true);

    try {
      const response = await askQuestion(text, sessionId);

      setSessionId(response.session_id);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: response.answer,
          sources: response.sources || [],
        },
      ]);

      await loadSessions();
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Unable to get an answer. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  const goToDashboard = () => {
    navigate("/dashboard");
    setMobileMenuOpen(false);
  };

  return (
    <div className="chat-layout">

      {/* Mobile Sidebar Overlay */}
      {mobileMenuOpen && (
        <div
          className="chat-sidebar-overlay"
          onClick={() => setMobileMenuOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`chat-sidebar ${
          mobileMenuOpen ? "mobile-open" : ""
        }`}
      >

        <div className="chat-brand">
          Campus<span>GPT</span>

          <button
            className="mobile-close-btn"
            onClick={() => setMobileMenuOpen(false)}
            aria-label="Close menu"
          >
            <X size={22} />
          </button>
        </div>

        <button
          className="chat-new-btn"
          onClick={startNewChat}
        >
          <Plus size={18} /> New Chat
        </button>

        <p className="chat-sidebar-heading">
          Recent Conversations
        </p>

        <div className="chat-session-list">

          {sessions.length === 0 && (
            <p className="empty-sessions">
              No conversations yet
            </p>
          )}

          {sessions.map((session) => (
            <button
              key={session.session_id}
              className={`chat-session-item ${
                sessionId === session.session_id ? "active" : ""
              }`}
              onClick={() => openSession(session.session_id)}
            >
              <MessageSquare size={16} />
              <span>{session.title}</span>
            </button>
          ))}

        </div>

        {/* Student Profile */}
        <div className="chat-sidebar-user">
          <p>{user?.full_name || "Student"}</p>
          <small>{user?.email}</small>

          <button onClick={goToDashboard}>
            <ArrowLeft size={15} /> Dashboard
          </button>
        </div>

      </aside>

      {/* Main Chat */}
      <main className="chat-main">

        {/* Header */}
        <header className="chat-header">

          <button
            className="mobile-menu-btn"
            onClick={() => setMobileMenuOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={23} />
          </button>

          <button
            className="chat-back-btn"
            onClick={goToDashboard}
          >
            <ArrowLeft size={18} />
          </button>

          <div>
            <h2>CampusGPT Assistant</h2>
            <p>University Knowledge Assistant</p>
          </div>

        </header>

        {/* Messages */}
        <section className="chat-messages">

          {messages.length === 0 && (
            <div className="chat-welcome">

              <div className="chat-welcome-icon">
                <MessageSquare size={32} />
              </div>

              <h1>How can I help you today?</h1>

              <p>
                Ask questions about your university's uploaded
                academic documents and policies.
              </p>

              <div className="chat-suggestions">

                <button
                  onClick={() =>
                    setQuestion("What are the attendance requirements?")
                  }
                >
                  What are the attendance requirements?
                </button>

                <button
                  onClick={() =>
                    setQuestion("Explain the examination policy.")
                  }
                >
                  Explain the examination policy.
                </button>

                <button
                  onClick={() =>
                    setQuestion("What is mentioned in the academic calendar?")
                  }
                >
                  What is in the academic calendar?
                </button>

              </div>
            </div>
          )}

          {messages.map((message, index) => (
            <div
              key={index}
              className={`chat-message ${
                message.role === "user"
                  ? "user-message"
                  : "ai-message"
              }`}
            >

              <div className="chat-message-content">

                <strong>
                  {message.role === "user" ? "You" : "CampusGPT"}
                </strong>

                {message.role === "assistant" ? (
                  <div className="markdown-content">
                    <ReactMarkdown>
                      {message.content}
                    </ReactMarkdown>
                  </div>
                ) : (
                  <p>{message.content}</p>
                )}

                {/* Source Documents */}
                {message.sources?.length > 0 && (
                  <div className="chat-sources">

                    <strong>
                      <FileText size={15} /> Sources
                    </strong>

                    {message.sources.map((source, sourceIndex) => (
                      <div key={sourceIndex}>
                        {source.document}, Page {source.page}
                      </div>
                    ))}

                  </div>
                )}

              </div>
            </div>
          ))}

          {loading && (
            <div className="chat-loading">
              <LoaderCircle size={18} />
              CampusGPT is thinking...
            </div>
          )}

          <div ref={messagesEndRef} />

        </section>

        {/* Input Area */}
        <div className="chat-input-area">

          {error && (
            <p className="chat-error">{error}</p>
          )}

          <form
            className="chat-input-form"
            onSubmit={handleSend}
          >

            <textarea
              placeholder="Ask CampusGPT anything about your university..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              rows={1}
              maxLength={2000}
              disabled={loading}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend(e);
                }
              }}
            />

            <button
              type="submit"
              disabled={loading || !question.trim()}
              aria-label="Send message"
            >
              <Send size={19} />
            </button>

          </form>

          <p className="chat-disclaimer">
            CampusGPT answers using uploaded university documents.
            Always verify important information with official sources.
          </p>

        </div>

      </main>
    </div>
  );
}

export default Chat;
