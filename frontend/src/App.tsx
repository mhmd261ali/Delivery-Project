import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./lib/auth";
import { AdminLayout } from "./components/layout/AdminLayout";
import { DashboardPage } from "./pages/admin/DashboardPage";
import { MapPage } from "./pages/admin/MapPage";
import { OrdersPage, RegisterOrderPage } from "./pages/admin/OrdersPage";
import { CustomerPage, OrderDetailPage } from "./pages/admin/OrderDetailPage";
import { AgentProfilePage as AdminAgentProfile, AgentsPage } from "./pages/admin/AgentsPage";
import { IncomePage, OutcomePage } from "./pages/admin/FinancePages";
import { AgentPayrollPage, PayrollPage } from "./pages/admin/PayrollPage";
import { LoginPage, SettingsPage } from "./pages/admin/SettingsPage";
import { AgentDeliveredPage, AgentHomePage, AgentLayout, AgentOrderPage, AgentOrdersPage, AgentProfilePage, PendingPage, RegisterPage } from "./pages/agent/AgentPortal";

function Gate({ role, children }: { role: "admin" | "agent"; children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="grid min-h-screen place-items-center text-sm text-slate-500">Loading</div>;
  if (!user) return <Navigate to={role === "admin" ? "/admin/login" : "/agent/login"} replace />;
  if (user.role !== role) return <Navigate to={user.role === "admin" ? "/admin" : "/agent"} replace />;
  return children;
}

export function App() {
  const { settings } = useAuth();
  return (
    <Routes>
      <Route path="/" element={<HomeChooser name={settings?.company_name || "SwiftDeliver"} />} />
      <Route path="/admin/login" element={<LoginPage portal="admin" />} />
      <Route path="/agent/login" element={<LoginPage portal="agent" />} />
      <Route path="/agent/register" element={<RegisterPage />} />
      <Route path="/agent/pending" element={<PendingPage />} />
      <Route path="/admin" element={<Gate role="admin"><AdminLayout /></Gate>}>
        <Route index element={<DashboardPage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="register" element={<RegisterOrderPage />} />
        <Route path="orders/:id" element={<OrderDetailPage />} />
        <Route path="agents" element={<AgentsPage />} />
        <Route path="agents/:id" element={<AdminAgentProfile />} />
        <Route path="income" element={<IncomePage />} />
        <Route path="payroll" element={<PayrollPage />} />
        <Route path="outcome" element={<OutcomePage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="customers/:id" element={<CustomerPage />} />
      </Route>
      <Route path="/agent" element={<Gate role="agent"><AgentLayout /></Gate>}>
        <Route index element={<AgentHomePage />} />
        <Route path="orders" element={<AgentOrdersPage />} />
        <Route path="orders/:id" element={<AgentOrderPage />} />
        <Route path="delivered" element={<AgentDeliveredPage />} />
        <Route path="payroll" element={<AgentPayrollPage />} />
        <Route path="map" element={<Navigate to="/agent" replace />} />
        <Route path="profile" element={<AgentProfilePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

function HomeChooser({ name }: { name: string }) {
  return (
    <div className="grid min-h-screen place-items-center bg-slate-100 p-6 dark:bg-slate-950">
      <div className="w-full max-w-lg rounded-2xl bg-white p-8 dark:bg-slate-900">
        <div className="text-sm text-slate-500">Bazourieh · البازورية</div>
        <h1 className="mt-1 text-3xl font-semibold">{name}</h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">Local delivery operations for Tyre district.</p>
        <div className="mt-6 grid gap-3 sm:grid-cols-2">
          <a className="rounded-xl bg-navy px-4 py-4 text-center text-white" href="/admin/login">Administrator</a>
          <a className="rounded-xl bg-brand px-4 py-4 text-center text-white" href="/agent/login">Delivery agent</a>
        </div>
      </div>
    </div>
  );
}
