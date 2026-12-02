import API from "./api";

export const getManagedStudents = async () => {
  const response = await API.get("/api/admin/users");
  return response.data;
};

export const setManagedStudentStatus = async (userId, active) => {
  const response = await API.patch(`/api/admin/users/${userId}/status`, { active });
  return response.data;
};
