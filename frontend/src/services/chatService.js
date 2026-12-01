
import API from "./api";

export const askQuestion = async (question, sessionId = null) => {
  const response = await API.post("/api/chat/ask", {
    question,
    session_id: sessionId,
  });

  return response.data;
};

export const getChatSessions = async () => {
  const response = await API.get("/api/chat/sessions");
  return response.data;
};

export const getChatMessages = async (sessionId) => {
  const response = await API.get(
    `/api/chat/sessions/${sessionId}/messages`
  );

  return response.data;
};

export const renameChatSession = async (sessionId, title) => {
  const response = await API.patch(
    `/api/chat/sessions/${sessionId}`,
    { title }
  );

  return response.data;
};
