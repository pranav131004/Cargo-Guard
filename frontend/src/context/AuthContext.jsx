import { createContext, useContext, useEffect, useState } from "react";
import { login as loginApi, getMe } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [officer, setOfficer] = useState(null);
  const [loading, setLoading] = useState(true); // true while we check for an existing session

  // On first load, if a token is already saved (from a previous visit),
  // try to fetch the officer's profile so they don't have to log in again.
  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) {
      setLoading(false);
      return;
    }
    getMe()
      .then((data) => setOfficer(data))
      .catch(() => {
        // token expired or invalid — clear it
        localStorage.removeItem("token");
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email, password) => {
    const data = await loginApi(email, password); // { access_token, token_type, officer }
    localStorage.setItem("token", data.access_token);
    setOfficer(data.officer);
    return data.officer;
  };

  const logout = () => {
    localStorage.removeItem("token");
    setOfficer(null);
  };

  return (
    <AuthContext.Provider value={{ officer, loading, login, logout, isAuthenticated: !!officer }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
