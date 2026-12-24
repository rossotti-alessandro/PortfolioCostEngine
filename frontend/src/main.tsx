import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Navigate, RouterProvider, createBrowserRouter } from "react-router-dom";
import { LoadError, page } from "./components/LazyPage";
import { AppShell, ProspectLayout } from "./components/Shell";
import { Spinner } from "./components/ui";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./index.css";
import { allowedRoleList } from "./lib/api";
import { useLang } from "./lib/i18n";
import { RecoveryCodesPage, RequireAuth, TwoStepPage } from "./pages/Login";
import { crmRoutes } from "./pages/crm/routes";

/** Home is the CRM; an account that only manages people (no client-data role) lands on Team & access. */
function Home() {
  const roles = allowedRoleList();
  return <Navigate to={roles.length === 1 && roles[0] === "admin" ? "/admin" : "/crm"} replace />;
}

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 10_000, retry: 1, refetchOnWindowFocus: false } },
});

const router = createBrowserRouter([
  {
    element: <AppShell />,
    errorElement: <LoadError />,
    hydrateFallbackElement: <Spinner />,
    children: [
      { index: true, element: <Home /> },
      { path: "/admin", lazy: page(() => import("./pages/Admin")) },
      { path: "/activity", lazy: page(() => import("./pages/Activity")) },
      { path: "/settings/:section?", lazy: page(() => import("./pages/Settings")) },
      { path: "/account/two-step", element: <TwoStepPage /> },
      { path: "/account/recovery-codes", element: <RecoveryCodesPage /> },
      { path: "/prospects", lazy: page(() => import("./pages/Prospects")) },
      { path: "/catalogue", lazy: page(() => import("./pages/Catalogue")) },
      { path: "/how-it-works", lazy: page(() => import("./pages/HowItWorks")) },
      ...crmRoutes,
      {
        path: "/p/:id",
        element: <ProspectLayout />,
        children: [
          { index: true, element: <Navigate to="costs" replace /> },
          { path: "documents", lazy: page(() => import("./pages/Documents")) },
          { path: "documents/:did", lazy: page(() => import("./pages/Pipeline")) },
          { path: "review", lazy: page(() => import("./pages/Review")) },
          { path: "costs", lazy: page(() => import("./pages/Costs")) },
          { path: "compare", lazy: page(() => import("./pages/Compare")) },
          { path: "internal", lazy: page(() => import("./pages/Internal")) },
          { path: "report", lazy: page(() => import("./pages/Report")) },
        ],
      },
      { path: "*", element: <Navigate to="/crm" replace /> },
    ],
  },
]);

/** Re-mounts the tree when the language changes, so every t() call re-renders. */
function Root() {
  const lang = useLang();
  return (
    <RequireAuth>
      <RouterProvider key={lang} router={router} />
    </RequireAuth>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <Root />
    </QueryClientProvider>
  </StrictMode>,
);
