import { lazy, Suspense } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { LeadProvider } from "@/components/site/LeadModal";
import { AuthProvider, useAuth } from "@/auth/AuthContext";
import HomePage from "@/pages/HomePage";
import { FEATURE_PAGES } from "@/data/site";

const FeaturePage = lazy(() => import("@/pages/FeaturePage"));
const DemoPage = lazy(() => import("@/pages/FeaturePage").then((m) => ({ default: m.DemoPage })));
const WorkspacePage = lazy(() => import("@/pages/FeaturePage").then((m) => ({ default: m.WorkspacePage })));
const LegalPage = lazy(() => import("@/pages/FeaturePage").then((m) => ({ default: m.LegalPage })));
const NotFound = lazy(() => import("@/pages/FeaturePage").then((m) => ({ default: m.NotFound })));
const LoginPage = lazy(() => import("@/pages/AuthPages").then((m) => ({ default: m.LoginPage })));
const SignupPage = lazy(() => import("@/pages/AuthPages").then((m) => ({ default: m.SignupPage })));

const Fallback = () => <div className="min-h-screen bg-[var(--bg)]" />;

const Root = () => {
  const { user, loading } = useAuth();
  if (loading) return <Fallback />;
  return user ? <WorkspacePage /> : <HomePage />;
};

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
      <LeadProvider>
        <Suspense fallback={<Fallback />}>
          <Routes>
            <Route path="/" element={<Root />} />
            <Route path="/demo" element={<DemoPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />
            {Object.keys(FEATURE_PAGES).map((p) => <Route key={p} path={p} element={<FeaturePage />} />)}
            <Route path="/legal/:doc" element={<LegalPage />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </LeadProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

export default App;
