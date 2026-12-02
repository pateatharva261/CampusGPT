import API from "./api";

export const getDocuments = async () => {
  const response = await API.get("/api/documents/");
  return response.data;
};

export const getDocumentVersions = async (documentId) => {
  const response = await API.get(`/api/documents/${documentId}/versions`);
  return response.data;
};

export const getDocumentPdf = async (documentId, download = false) => {
  const endpoint = download ? "download" : "pdf";
  const response = await API.get(
    `/api/documents/${documentId}/${endpoint}`,
    { responseType: "blob" },
  );
  return response;
};

export const uploadDocument = async (formData) => {
  const response = await API.post("/api/documents/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
};

export const uploadDocumentVersion = async (documentId, file, academicYear) => {
  const formData = new FormData();
  formData.append("file", file);
  if (academicYear) formData.append("academic_year", academicYear);
  const response = await API.post(
    `/api/documents/${documentId}/versions`,
    formData,
    { headers: { "Content-Type": "multipart/form-data" } },
  );
  return response.data;
};

export const deleteDocument = async (documentId) => {
  const response = await API.delete(`/api/documents/${documentId}`);
  return response.data;
};

export const getApiErrorMessage = (error, action = "complete this action") => {
  const status = error.response?.status;
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have permission to perform this action.";
  if (status === 404) return "The requested item could not be found.";
  return error.response?.data?.detail || `Unable to ${action}. Please try again.`;
};

export const getDownloadFilename = (response, fallback = "document.pdf") => {
  const disposition = response.headers?.["content-disposition"] || "";
  const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  if (encodedName) {
    try {
      return decodeURIComponent(encodedName);
    } catch {
      return fallback;
    }
  }
  return disposition.match(/filename="?([^";]+)"?/i)?.[1] || fallback;
};
