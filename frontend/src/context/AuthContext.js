// src/context/AuthContext.js
import { createContext, useContext, useState, useEffect } from "react";
import { getMe } from "../api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user,    setUser]    = useState(null);
  const [loading, setLoading] = useState(true);  // checking token on startup

  // On mount: if token exists, fetch user profile
  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) { setLoading(false); return; }

    getMe()
      .then(data => setUser(data.user))
      .catch(() => {
        localStorage.removeItem("token");  // token expired or invalid
      })
      .finally(() => setLoading(false));
  }, []);

  const loginSuccess = (token, userData) => {
    localStorage.setItem("token", token);
    setUser(userData);
  };

  const logout = () => {
    localStorage.removeItem("token");
    setUser(null);
  };

  // Update wallet balance after a trade without re-fetching full profile
  const updateBalance = (newBalance) => {
    setUser(prev => prev ? { ...prev, wallet_balance: newBalance } : prev);
  };

  return (
    <AuthContext.Provider value={{ user, loading, loginSuccess, logout, updateBalance }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
