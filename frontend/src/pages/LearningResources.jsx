import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  BookOpen,
  Download,
  FileText,
  GraduationCap,
  Search,
  X,
} from "lucide-react";
import {
  getApiErrorMessage,
  getDocumentPdf,
  getDocumentVersions,
  getDocuments,
  getDownloadFilename,
} from "../services/documentService";
import "./LearningResources.css";

function formatDate(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : date.toLocaleDateString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}

function LearningResources() {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [resources, setResources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyActions, setBusyActions] = useState(() => new Set());
  const [history, setHistory] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const inFlight = useRef(new Set());
  const objectUrls = useRef(new Map());

  const loadResources = useCallback(async () => {
    try {
      const data = await getDocuments();
      setResources(data.documents || []);
    } catch (err) {
      setError(getApiErrorMessage(err, "load learning resources"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    getDocuments()
      .then((data) => {
        if (active) setResources(data.documents || []);
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, "load learning resources"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const retryResources = () => {
    setLoading(true);
    setError("");
    loadResources();
  };

  useEffect(() => () => {
    for (const [url, timers] of objectUrls.current) {
      window.clearTimeout(timers.timeout);
      window.clearInterval(timers.interval);
      URL.revokeObjectURL(url);
    }
    objectUrls.current.clear();
  }, []);

  useEffect(() => {
    if (!history) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setHistory(null);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [history]);

  const filteredResources = useMemo(() => resources.filter((resource) => {
    const searchableText = `${resource.title || ""} ${resource.category || ""} ${resource.academic_year || ""}`;
    return searchableText.toLowerCase().includes(search.toLowerCase().trim());
  }), [resources, search]);

  const beginAction = (key) => {
    if (inFlight.current.has(key)) return false;
    inFlight.current.add(key);
    setBusyActions((previous) => new Set(previous).add(key));
    return true;
  };

  const endAction = (key) => {
    inFlight.current.delete(key);
    setBusyActions((previous) => {
      const next = new Set(previous);
      next.delete(key);
      return next;
    });
  };

  const viewPdf = async (resource) => {
    const key = `${resource.document_id}:view`;
    if (!beginAction(key)) return;

    // Open synchronously from the click so browsers do not block the tab.
    const pdfWindow = window.open("about:blank", "_blank");
    if (!pdfWindow) {
      setError("Your browser blocked the PDF tab. Allow pop-ups and try again.");
      endAction(key);
      return;
    }
    pdfWindow.opener = null;

    try {
      setError("");
      const response = await getDocumentPdf(resource.document_id);
      const url = URL.createObjectURL(response.data);
      pdfWindow.location.href = url;
      const interval = window.setInterval(() => {
        if (pdfWindow.closed) {
          const timers = objectUrls.current.get(url);
          if (timers) {
            window.clearTimeout(timers.timeout);
            window.clearInterval(timers.interval);
            URL.revokeObjectURL(url);
            objectUrls.current.delete(url);
          }
        }
      }, 1000);
      const timeout = window.setTimeout(() => {
        window.clearInterval(interval);
        URL.revokeObjectURL(url);
        objectUrls.current.delete(url);
      }, 5 * 60 * 1000);
      objectUrls.current.set(url, { interval, timeout });
    } catch (err) {
      pdfWindow.close();
      setError(getApiErrorMessage(err, "open this PDF"));
    } finally {
      endAction(key);
    }
  };

  const downloadPdf = async (resource) => {
    const key = `${resource.document_id}:download`;
    if (!beginAction(key)) return;
    try {
      setError("");
      const response = await getDocumentPdf(resource.document_id, true);
      const url = URL.createObjectURL(response.data);
      const link = document.createElement("a");
      link.href = url;
      link.download = getDownloadFilename(
        response,
        `${resource.title || "document"}.pdf`,
      );
      document.body.appendChild(link);
      link.click();
      link.remove();
      const timeout = window.setTimeout(() => {
        URL.revokeObjectURL(url);
        objectUrls.current.delete(url);
      }, 60 * 1000);
      objectUrls.current.set(url, { timeout, interval: null });
    } catch (err) {
      setError(getApiErrorMessage(err, "download this PDF"));
    } finally {
      endAction(key);
    }
  };

  const openVersionHistory = async (resource) => {
    const key = `${resource.document_id}:history`;
    if (!beginAction(key)) return;
    setHistory({ documentId: resource.document_id, title: resource.title, versions: [] });
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const data = await getDocumentVersions(resource.document_id);
      setHistory({ documentId: resource.document_id, title: data.title || resource.title, versions: data.versions || [] });
    } catch (err) {
      setHistoryError(getApiErrorMessage(err, "load version history"));
    } finally {
      setHistoryLoading(false);
      endAction(key);
    }
  };

  return (
    <div className="resources-page">
      <header className="resources-header">
        <button onClick={() => navigate("/dashboard")} aria-label="Back to dashboard">
          <ArrowLeft size={18} />
        </button>
        <div>
          <h2>Learning Resources</h2>
          <p>University Knowledge Assistant</p>
        </div>
      </header>

      <main className="resources-main">
        <section className="resources-welcome">
          <div className="resources-icon"><GraduationCap size={32} /></div>
          <h1>Explore Learning Resources</h1>
          <p>Find academic documents, university policies, examination guidelines and learning materials.</p>
        </section>

        <label className="resources-search">
          <Search size={20} aria-hidden="true" />
          <input
            type="search"
            aria-label="Search learning resources"
            placeholder="Search learning resources..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>

        {error && (
          <div className="resources-alert" role="alert">
            <span>{error}</span>
            <button onClick={retryResources} disabled={loading}>Retry</button>
          </div>
        )}

        {loading ? (
          <p className="resources-state" role="status">Loading learning resources…</p>
        ) : error ? null : resources.length === 0 ? (
          <div className="resources-state">
            <BookOpen size={28} />
            <h2>No learning resources yet</h2>
            <p>There are no documents available for your department.</p>
          </div>
        ) : (
          <>
            <p className="resources-count" aria-live="polite">
              {filteredResources.length} {filteredResources.length === 1 ? "resource" : "resources"} found
            </p>
            {filteredResources.length ? (
              <section className="resources-grid" aria-label="Learning resources">
                {filteredResources.map((resource) => {
                  const viewBusy = busyActions.has(`${resource.document_id}:view`);
                  const downloadBusy = busyActions.has(`${resource.document_id}:download`);
                  const historyBusy = busyActions.has(`${resource.document_id}:history`);
                  return (
                    <article className="resource-card" key={resource.document_id}>
                      <div className="resource-card-heading">
                        <div className="resource-card-icon"><FileText size={23} /></div>
                        <span className="resource-category">{resource.category || "General"}</span>
                      </div>
                      <h2>{resource.title || "Untitled Document"}</h2>
                      <p className="resource-academic-year">Academic Year: {resource.academic_year || "Not specified"}</p>
                      <div className="resource-card-footer">
                        <span><FileText size={15} /> PDF</span>
                        <span>Version {resource.active_version || 1}</span>
                      </div>
                      <div className="resource-actions">
                        <button onClick={() => viewPdf(resource)} disabled={viewBusy}>
                          <FileText size={16} /> {viewBusy ? "Opening…" : "View PDF"}
                        </button>
                        <button onClick={() => downloadPdf(resource)} disabled={downloadBusy}>
                          <Download size={16} /> {downloadBusy ? "Downloading…" : "Download"}
                        </button>
                        <button
                          className="resource-history-button"
                          onClick={() => openVersionHistory(resource)}
                          disabled={historyBusy}
                        >
                          {historyBusy ? "Loading…" : "Version history"}
                        </button>
                      </div>
                    </article>
                  );
                })}
              </section>
            ) : (
              <div className="resources-state">
                <Search size={26} />
                <h2>No matching resources</h2>
                <p>Try another title, category, or academic year.</p>
              </div>
            )}
          </>
        )}
      </main>

      {history && (
        <div className="history-backdrop" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setHistory(null);
        }}>
          <section className="history-modal" role="dialog" aria-modal="true" aria-labelledby="history-title">
            <header>
              <div>
                <span>Document versions</span>
                <h2 id="history-title">{history.title}</h2>
              </div>
              <button onClick={() => setHistory(null)} aria-label="Close version history"><X size={20} /></button>
            </header>
            {historyLoading ? (
              <p className="history-state" role="status">Loading version history…</p>
            ) : historyError ? (
              <div className="history-state" role="alert">
                <p>{historyError}</p>
                <button onClick={() => {
                  const resource = resources.find((item) => item.document_id === history.documentId);
                  if (resource) openVersionHistory(resource);
                }}>Retry</button>
              </div>
            ) : history.versions.length === 0 ? (
              <p className="history-state">No version history is available.</p>
            ) : (
              <ol className="history-list">
                {history.versions.map((version) => (
                  <li key={version.version} className={version.is_active ? "active" : ""}>
                    <div className="history-version-title">
                      <strong>Version {version.version}</strong>
                      {version.is_active && <span className="active-version-badge">Active</span>}
                    </div>
                    <p>Uploaded {formatDate(version.uploaded_at)}</p>
                    {version.uploaded_by && <p>By {version.uploaded_by}</p>}
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

export default LearningResources;
