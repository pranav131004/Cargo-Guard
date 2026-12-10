
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  login as loginApi,
  getMe,
  AUTH_EXPIRED_EVENT,
} from "../services/api";

const AuthContext = createContext(null);

// ==========================================
// SESSION STORAGE HELPERS
// ==========================================

function getSavedToken() {
  try {
    return sessionStorage.getItem("token");
  } catch {
    return null;
  }
}

function saveToken(token) {
  try {
    sessionStorage.setItem("token", token);
  } catch {
    throw new Error("Unable to save login session in this browser.");
  }
}

function clearToken() {
  try {
    sessionStorage.removeItem("token");
  } catch {
    // Storage may be unavailable in restricted browser environments.
  }
}

// ==========================================
// AUTH PROVIDER
// ==========================================

export function AuthProvider({ children }) {
  const [officer, setOfficer] = useState(null);

  const [loading, setLoading] = useState(
    () => !!getSavedToken()
  );

  const [sessionExpired, setSessionExpired] = useState(false);
  const [serverUnreachable, setServerUnreachable] = useState(false);

  // ==========================================
  // RESTORE SESSION AFTER PAGE REFRESH
  // ==========================================

  useEffect(() => {
    const token = getSavedToken();

    if (!token) {
      setLoading(false);
      return;
    }

    getMe()
      .then((data) => {
        setOfficer(data);
        setSessionExpired(false);
        setServerUnreachable(false);
      })
      .catch((err) => {
        setOfficer(null);

        // Only a rejected token ends the session. If the server is
        // down, keep the token so a refresh restores the session.
        if (err?.status === 401 || err?.status === 403) {
          clearToken();
        } else {
          setServerUnreachable(true);
        }
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  // ==========================================
  // LOGIN
  // ==========================================

  const login = useCallback(async (email, password) => {
    const data = await loginApi(email, password);

    if (!data?.access_token || !data?.officer) {
      throw new Error("Invalid login response from server.");
    }

    // Save JWT in sessionStorage.
    // It remains available after refresh but is cleared
    // when the browser tab session ends.
    saveToken(data.access_token);

    setOfficer(data.officer);
    setSessionExpired(false);
    setServerUnreachable(false);

    return data.officer;
  }, []);

  // ==========================================
  // LOGOUT
  // ==========================================

  const logout = useCallback(() => {
    clearToken();
    setOfficer(null);
    setSessionExpired(false);
  }, []);

  // ==========================================
  // HANDLE EXPIRED / INVALID TOKEN
  // ==========================================

  useEffect(() => {
    const handleExpired = () => {
      clearToken();
      setOfficer(null);
      setSessionExpired(true);
    };

    window.addEventListener(AUTH_EXPIRED_EVENT, handleExpired);

    return () => {
      window.removeEventListener(
        AUTH_EXPIRED_EVENT,
        handleExpired
      );
    };
  }, []);

  // ==========================================
  // CONTEXT VALUE
  // ==========================================

  const value = useMemo(
    () => ({
      officer,
      loading,
      login,
      logout,
      sessionExpired,
      serverUnreachable,
      isAuthenticated: !!officer,
    }),
    [
      officer,
      loading,
      login,
      logout,
      sessionExpired,
      serverUnreachable,
    ]
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

// ==========================================
// CUSTOM AUTH HOOK
// ==========================================

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);
