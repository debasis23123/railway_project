const API_BASE_URL = "/api";

async function apiRequest(endpoint, method = "GET", body = null) {
  const publicEndpoints = ["/trains/", "/pnr/", "/chat/", "/register/", "/token/"];
  const isPublic = publicEndpoints.some(path => endpoint.startsWith(path));

  const token = localStorage.getItem("access_token");
  const headers = {
    "Content-Type": "application/json",
  };

  if (token && !isPublic) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const options = { method, headers };
  if (body) {
    options.body = JSON.stringify(body);
  }

  try {
    const response = await fetch(`${API_BASE_URL}${endpoint}`, options);

    if (response.status === 401 && !isPublic) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("username");
      window.location.href = "login.html";
      return null;
    }

    return await response.json();
  } catch (error) {
    console.error("API Connection Error:", error);
    return { error: "Unable to connect to RailFlow backend server on port 8000." };
  }
}
