import { page } from "@/components/LazyPage";
import type { RouteObject } from "react-router-dom";

/** CRM routes, spread into the AppShell children in main.tsx. */
export const crmRoutes: RouteObject[] = [
  { path: "/crm", lazy: page(() => import("./Board")) },
  { path: "/crm/list", lazy: page(async () => ({ default: (await import("./Board")).ContactsPage })) },
  { path: "/crm/funnel", lazy: page(() => import("./Funnel")) },
  { path: "/crm/c/:id", lazy: page(() => import("./Contact")) },
];
