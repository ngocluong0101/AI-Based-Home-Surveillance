/*
 * @author: Ngoc Luong <ngocluongg0101@gmail.com>
 */

import { lazy, Suspense } from "react";
import { Skeleton } from "./components/ui/Skeleton";
import { AppLayout } from "./layouts/AppLayout";
import { useHashRoute } from "./hooks/useHashRoute";
import { DashboardPage } from "./pages/DashboardPage";

const CamerasPage = lazy(() => import("./pages/CamerasPage").then((m) => ({ default: m.CamerasPage })));
const EventsPage = lazy(() => import("./pages/EventsPage").then((m) => ({ default: m.EventsPage })));
const MonitoringPage = lazy(() => import("./pages/MonitoringPage").then((m) => ({ default: m.MonitoringPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const WallPage = lazy(() => import("./pages/WallPage").then((m) => ({ default: m.WallPage })));

export function App() {
  const [route, go] = useHashRoute();
  return (
    <AppLayout page={route.page} routeKey={`${route.page}/${route.cameraId ?? ""}`} go={go}>
      <Suspense fallback={<div className="page" role="status"><span className="sr-only">Loading page</span><Skeleton height={180} /></div>}>
        {route.page === "dashboard" && <DashboardPage onOpenCamera={(id) => go("monitoring", id)} />}
        {route.page === "wall" && <WallPage focusId={route.cameraId} onFocus={(id) => go("wall", id)} />}
        {route.page === "monitoring" && <MonitoringPage cameraId={route.cameraId} onSelect={(id) => go("monitoring", id)} />}
        {route.page === "events" && <EventsPage />}
        {route.page === "cameras" && <CamerasPage />}
        {route.page === "settings" && <SettingsPage />}
      </Suspense>
    </AppLayout>
  );
}
