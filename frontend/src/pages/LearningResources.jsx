
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Search,
  ArrowLeft,
  FileText,
  GraduationCap,
} from "lucide-react";

import API from "../services/api";
import "./LearningResources.css";

function LearningResources() {
  const navigate = useNavigate();

  const [search, setSearch] = useState("");
  const [resources, setResources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const fetchResources = async () => {
      try {
        setLoading(true);
        setError("");

        const response = await API.get("/api/documents/");

        setResources(response.data.documents || []);
      } catch (err) {
        console.error("Error fetching resources:", err);

        setError(
          err.response?.status === 401
            ? "Your session has expired. Please log in again."
            : "Unable to load learning resources. Please try again."
        );
      } finally {
        setLoading(false);
      }
    };

    fetchResources();
  }, []);

  const filteredResources = resources.filter((resource) => {
    const searchableText = `
      ${resource.title || ""}
      ${resource.category || ""}
      ${resource.academic_year || ""}
    `.toLowerCase();

    return searchableText.includes(search.toLowerCase());
  });

  return (
    <div className="resources-page">
      <header className="resources-header">
        <button onClick={() => navigate("/dashboard")}>
          <ArrowLeft size={18} />
        </button>

        <div>
          <h2>Learning Resources</h2>
          <p>University Knowledge Assistant</p>
        </div>
      </header>

      <main className="resources-main">
        <section className="resources-welcome">
          <div className="resources-icon">
            <GraduationCap size={32} />
          </div>

          <h1>Explore Learning Resources</h1>

          <p>
            Find academic documents, university policies,
            examination guidelines and learning materials.
          </p>
        </section>

        <div className="resources-search">
          <Search size={20} />

          <input
            type="text"
            placeholder="Search learning resources..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {loading ? (
          <p className="resources-empty">Loading resources...</p>
        ) : error ? (
          <p className="resources-empty">{error}</p>
        ) : (
          <>
            <p className="resources-count">
              {filteredResources.length} resources found
            </p>

            <section className="resources-grid">
              {filteredResources.length > 0 ? (
                filteredResources.map((resource) => (
                  <div
                    className="resource-card"
                    key={resource.document_id}
                  >
                    <div className="resource-card-icon">
                      <FileText size={25} />
                    </div>

                    <span className="resource-category">
                      {resource.category || "General"}
                    </span>

                    <h3>{resource.title || "Untitled Document"}</h3>

                    <p>
                      Academic Year:{" "}
                      {resource.academic_year || "Not specified"}
                    </p>

                    <div className="resource-card-footer">
                      <span>
                        <FileText size={15} />
                        PDF
                      </span>

                      <span>
                        Version {resource.active_version || 1}
                      </span>
                    </div>
                  </div>
                ))
              ) : (
                <p className="resources-empty">
                  No learning resources found.
                </p>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  );
}

export default LearningResources;
