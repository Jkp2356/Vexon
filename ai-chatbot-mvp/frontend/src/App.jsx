import { AuthProvider, useAuth } from "./context/AuthContext.jsx";
import { ThemeProvider } from "./context/ThemeContext.jsx";
import AuthScreen from "./components/AuthScreen.jsx";
import ChatShell from "./components/ChatShell.jsx";
import SharedView from "./components/SharedView.jsx";

function AppRoutes() {
  const { user, loading } = useAuth();
  const path = window.location.pathname;

  // Public, unauthenticated read-only view for shared conversation links.
  if (path.startsWith("/share/")) {
    const shareToken = path.replace("/share/", "");
    return <SharedView shareToken={shareToken} />;
  }

  if (loading) {
    return (
      <div className="h-[100dvh] w-screen bg-base flex items-center justify-center">
        <p className="text-subtext text-sm">Loading…</p>
      </div>
    );
  }

  return user ? <ChatShell /> : <AuthScreen />;
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </ThemeProvider>
  );
}
