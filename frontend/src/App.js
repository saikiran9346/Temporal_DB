// src/App.js
import { AuthProvider, useAuth } from "./context/AuthContext";
import AuthPage   from "./pages/AuthPage";
import Dashboard  from "./pages/Dashboard";

function AppContent() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div style={{
        minHeight: "100vh",
        background: "#0a1520",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        color: "#4fc3f7",
        fontFamily: "Segoe UI, sans-serif",
        fontSize: 16,
      }}>
        Loading...
      </div>
    );
  }

  return user ? <Dashboard /> : <AuthPage />;
}

export default function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}
