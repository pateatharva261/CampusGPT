import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, FileText, LogOut, Trash2, Upload, UserCheck, UserX, Users } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  deleteDocument,
  getApiErrorMessage,
  getDocumentPdf,
  getDocuments,
  getDownloadFilename,
  uploadDocument,
  uploadDocumentVersion,
} from "../services/documentService";
import { getManagedStudents, setManagedStudentStatus } from "../services/adminService";
import "./Admin.css";

const ACADEMIC_YEARS = [
  "2025-2026",
  "2026-2027",
  "2027-2028",
  "2028-2029",
  "2029-2030",
  "2030-2031",
];

function Admin() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ title: "", category: "", academic_year: "2026-2027" });
  const [uploadFile, setUploadFile] = useState(null);
  const [versionFiles, setVersionFiles] = useState({});
  const [versionAcademicYears, setVersionAcademicYears] = useState({});
  const [students, setStudents] = useState([]);
  const [usersLoading, setUsersLoading] = useState(true);
  const [usersError, setUsersError] = useState("");
  const [userAction, setUserAction] = useState("");
  const objectUrls = useRef(new Map());
  const uploadFormRef = useRef(null);
  const [versionInputKeys, setVersionInputKeys] = useState({});

  const loadDocuments = useCallback(async () => {
    try {
      const data = await getDocuments();
      setDocuments(data.documents || []);
    } catch (err) {
      setError(getApiErrorMessage(err, "load department documents"));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadStudents = useCallback(async () => {
    try {
      const data = await getManagedStudents();
      setStudents(data.users || []);
      setUsersError("");
    } catch (err) {
      setUsersError(getApiErrorMessage(err, "load organization users"));
    } finally {
      setUsersLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    getDocuments()
      .then((data) => {
        if (active) setDocuments(data.documents || []);
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, "load department documents"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    getManagedStudents()
      .then((data) => {
        if (active) {
          setStudents(data.users || []);
          setUsersError("");
        }
      })
      .catch((err) => {
        if (active) setUsersError(getApiErrorMessage(err, "load organization users"));
      })
      .finally(() => {
        if (active) setUsersLoading(false);
      });
    return () => { active = false; };
  }, []);

  const refreshDocuments = () => {
    setLoading(true);
    setError("");
    loadDocuments();
  };

  useEffect(() => () => {
    for (const [url, timer] of objectUrls.current) {
      window.clearTimeout(timer);
      URL.revokeObjectURL(url);
    }
    objectUrls.current.clear();
  }, []);

  const checkPdf = (file) => {
    if (!file) return "Choose a PDF file first.";
    if (!file.name.toLowerCase().endsWith(".pdf")) return "Only PDF files are allowed.";
    return "";
  };

  const handleUpload = async (event) => {
    event.preventDefault();
    if (busy) return;
    const validation = checkPdf(uploadFile);
    if (validation) {
      setError(validation);
      return;
    }
    setBusy("upload");
    setError("");
    setNotice("");
    const formData = new FormData();
    formData.append("file", uploadFile);
    formData.append("title", form.title.trim());
    formData.append("category", form.category.trim());
    formData.append("academic_year", form.academic_year.trim());
    try {
      await uploadDocument(formData);
      setForm({ title: "", category: "", academic_year: "2026-2027" });
      setUploadFile(null);
      uploadFormRef.current?.reset();
      setNotice("Document uploaded and indexed successfully.");
      await loadDocuments();
    } catch (err) {
      setError(getApiErrorMessage(err, "upload this document"));
    } finally {
      setBusy("");
    }
  };

  const handleVersion = async (document) => {
    if (busy) return;
    const file = versionFiles[document.document_id];
    const validation = checkPdf(file);
    if (validation) {
      setError(validation);
      return;
    }
    const key = `version:${document.document_id}`;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      const academicYear = versionAcademicYears[document.document_id]
        || document.academic_year
        || "2026-2027";
      await uploadDocumentVersion(document.document_id, file, academicYear);
      setVersionFiles((previous) => ({ ...previous, [document.document_id]: null }));
      setVersionInputKeys((previous) => ({ ...previous, [document.document_id]: (previous[document.document_id] || 0) + 1 }));
      setNotice(`A new version of “${document.title}” is active.`);
      await loadDocuments();
    } catch (err) {
      setError(getApiErrorMessage(err, "replace this document"));
    } finally {
      setBusy("");
    }
  };

  const handleDelete = async (document) => {
    if (busy) return;
    if (!window.confirm(`Delete “${document.title}” and all its stored versions?`)) return;
    const key = `delete:${document.document_id}`;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await deleteDocument(document.document_id);
      setNotice(`“${document.title}” was deleted.`);
      await loadDocuments();
    } catch (err) {
      setError(getApiErrorMessage(err, "delete this document"));
    } finally {
      setBusy("");
    }
  };

  const toggleStudentStatus = async (student) => {
    if (userAction) return;
    const nextActive = student.account_status !== "active";
    setUserAction(student.user_id);
    setUsersError("");
    setNotice("");
    try {
      await setManagedStudentStatus(student.user_id, nextActive);
      setNotice(`${student.full_name || student.email} was ${nextActive ? "activated" : "deactivated"}.`);
      await loadStudents();
    } catch (err) {
      setUsersError(getApiErrorMessage(err, "update this student account"));
    } finally {
      setUserAction("");
    }
  };

  const viewPdf = async (document) => {
    if (busy) return;
    const pdfWindow = window.open("about:blank", "_blank");
    if (!pdfWindow) {
      setError("Your browser blocked the PDF tab. Allow pop-ups and try again.");
      return;
    }
    pdfWindow.opener = null;
    const key = `view:${document.document_id}`;
    setBusy(key);
    setError("");
    try {
      const response = await getDocumentPdf(document.document_id);
      const url = URL.createObjectURL(response.data);
      pdfWindow.location.href = url;
      const timer = window.setTimeout(() => {
        URL.revokeObjectURL(url);
        objectUrls.current.delete(url);
      }, 5 * 60 * 1000);
      objectUrls.current.set(url, timer);
    } catch (err) {
      pdfWindow.close();
      setError(getApiErrorMessage(err, "open this PDF"));
    } finally {
      setBusy("");
    }
  };

  const downloadPdf = async (document) => {
    if (busy) return;
    const key = `download:${document.document_id}`;
    setBusy(key);
    setError("");
    try {
      const response = await getDocumentPdf(document.document_id, true);
      const url = URL.createObjectURL(response.data);
      const link = window.document.createElement("a");
      link.href = url;
      link.download = getDownloadFilename(response, `${document.title || "document"}.pdf`);
      link.click();
      const timer = window.setTimeout(() => {
        URL.revokeObjectURL(url);
        objectUrls.current.delete(url);
      }, 60 * 1000);
      objectUrls.current.set(url, timer);
    } catch (err) {
      setError(getApiErrorMessage(err, "download this PDF"));
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="admin-page">
      <header className="admin-header">
        <a className="admin-brand" href="/" target="_blank" rel="noopener noreferrer" aria-label="Open CampusGPT Admin Dashboard in a new tab">
          Campus<span>GPT</span><small>Administration</small>
        </a>
        <nav aria-label="Admin navigation">
          <button onClick={() => window.document.getElementById("admin-users")?.scrollIntoView({ behavior: "smooth" })}><Users size={17} /> User Management</button>
          <button onClick={() => { logout(); navigate("/login"); }}><LogOut size={17} /> Sign out</button>
        </nav>
      </header>

      <main className="admin-main">
        <section className="admin-intro">
          <div>
            <p>Department workspace</p>
            <h1>Admin Dashboard</h1>
            <span className="admin-intro-description">Manage department documents and student accounts.</span>
            <span>{user?.university_id} · {user?.college_id} · {user?.department_id}</span>
          </div>
        </section>

        {error && <div className="admin-alert" role="alert"><span>{error}</span><button onClick={refreshDocuments} disabled={loading}>Retry list</button></div>}
        {notice && <p className="admin-notice" role="status">{notice}</p>}

        <section className="admin-panel">
          <div className="admin-section-title"><Upload size={19} /><div><h2>Upload a document</h2><p>PDF documents are indexed for CampusGPT answers.</p></div></div>
          <form ref={uploadFormRef} className="admin-upload-form" onSubmit={handleUpload}>
            <label>Document title<input required maxLength={160} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></label>
            <label>Category<input required maxLength={80} value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} /></label>
            <label>Academic year
              <select
                name="academic_year"
                required
                value={form.academic_year}
                onChange={(event) => setForm({ ...form, academic_year: event.target.value })}
              >
                {ACADEMIC_YEARS.map((year) => (
                  <option key={year} value={year}>{year}</option>
                ))}
              </select>
            </label>
            <label className="admin-file-field">PDF file<input required type="file" accept="application/pdf,.pdf" onChange={(event) => setUploadFile(event.target.files?.[0] || null)} /></label>
            <button className="admin-primary-button" type="submit" disabled={Boolean(busy)}>
              {busy === "upload" ? "Uploading and indexing…" : "Upload"}
            </button>
          </form>
        </section>

        <section className="admin-documents-section">
          <div className="admin-documents-heading"><div><h2>Department documents</h2><p>Only documents for your assigned organization are listed.</p></div><button onClick={refreshDocuments} disabled={loading}>Refresh</button></div>
          {loading ? <p className="admin-empty" role="status">Loading documents…</p> : documents.length === 0 ? (
            <div className="admin-empty"><FileText size={28} /><h3>No documents uploaded</h3><p>Use the form above to add the first department resource.</p></div>
          ) : (
            <div className="admin-document-list">
              {documents.map((document) => {
                const versionKey = `version:${document.document_id}`;
                const deleteKey = `delete:${document.document_id}`;
                const currentAcademicYear = versionAcademicYears[document.document_id]
                  || document.academic_year
                  || "2026-2027";
                const versionYearOptions = ACADEMIC_YEARS.includes(currentAcademicYear)
                  ? ACADEMIC_YEARS
                  : [currentAcademicYear, ...ACADEMIC_YEARS];
                return (
                  <article className="admin-document-card" key={document.document_id}>
                    <div className="admin-document-top"><div className="admin-document-icon"><FileText size={22} /></div><div className="admin-document-info"><span>{document.category || "General"}</span><h3>{document.title || "Untitled Document"}</h3><p>Academic Year: {document.academic_year || "Not specified"} · Active version {document.active_version || 1}</p></div></div>
                    <div className="admin-document-actions">
                      <button onClick={() => viewPdf(document)} disabled={Boolean(busy)}><FileText size={16} /> View</button>
                      <button onClick={() => downloadPdf(document)} disabled={Boolean(busy)}><Download size={16} /> Download</button>
                      <label className="admin-version-file">Replace with PDF<input key={versionInputKeys[document.document_id] || 0} type="file" accept="application/pdf,.pdf" onChange={(event) => setVersionFiles((previous) => ({ ...previous, [document.document_id]: event.target.files?.[0] || null }))} /></label>
                      <label className="admin-version-year">Academic year<select
                        aria-label={`Academic year for ${document.title || "document"} replacement`}
                        value={currentAcademicYear}
                        onChange={(event) => setVersionAcademicYears((previous) => ({ ...previous, [document.document_id]: event.target.value }))}
                      >
                        {versionYearOptions.map((year) => <option key={year} value={year}>{year}</option>)}
                      </select></label>
                      <button className="admin-primary-button" onClick={() => handleVersion(document)} disabled={Boolean(busy) || !versionFiles[document.document_id]}>
                        <Upload size={16} /> {busy === versionKey ? "Updating…" : "Upload new version"}
                      </button>
                      <button className="admin-delete-button" onClick={() => handleDelete(document)} disabled={Boolean(busy)}><Trash2 size={16} /> {busy === deleteKey ? "Deleting…" : "Delete"}</button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>

        <section className="admin-users-section" id="admin-users">
          <div className="admin-documents-heading">
            <div><h2>User Management</h2><p>Only student accounts in your assigned organization are shown. Admin accounts cannot be changed here.</p></div>
            <button onClick={() => { setUsersLoading(true); loadStudents(); }} disabled={usersLoading || Boolean(userAction)}>Refresh users</button>
          </div>
          {usersError && <div className="admin-alert" role="alert"><span>{usersError}</span><button onClick={() => { setUsersLoading(true); loadStudents(); }} disabled={usersLoading}>Retry</button></div>}
          {usersLoading ? (
            <p className="admin-empty" role="status">Loading users…</p>
          ) : students.length === 0 ? (
            <div className="admin-empty"><Users size={28} /><h3>No student accounts found</h3><p>Student accounts assigned to this department will appear here.</p></div>
          ) : (
            <div className="admin-user-list">
              {students.map((student) => {
                const isActive = student.account_status === "active";
                return (
                  <article className="admin-user-card" key={student.user_id}>
                    <div className="admin-user-details">
                      <div className="admin-user-avatar"><Users size={19} /></div>
                      <div><h3>{student.full_name || "Student"}</h3><p>{student.email}</p><span>Student · {isActive ? "Active" : "Inactive"}</span></div>
                    </div>
                    <button
                      className={isActive ? "admin-user-deactivate" : "admin-user-activate"}
                      onClick={() => toggleStudentStatus(student)}
                      disabled={Boolean(userAction)}
                    >
                      {isActive ? <UserX size={16} /> : <UserCheck size={16} />}
                      {userAction === student.user_id ? "Updating…" : isActive ? "Deactivate" : "Activate"}
                    </button>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

export default Admin;
