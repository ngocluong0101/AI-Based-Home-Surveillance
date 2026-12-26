/*
 * @author: Ngoc Luong <ngocluongg0101@gmail.com>
 */

import { useEffect, useRef } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Camera as CameraIcon, CircleAlert, Clock, UserRound } from "lucide-react";
import { EventItem } from "../components/EventItem";
import { LiveChips } from "../components/LiveChips";
import { VideoPlayer } from "../components/VideoPlayer";
import { Badge } from "../components/ui/Badge";
import { Skeleton } from "../components/ui/Skeleton";
import { StatCard } from "../components/ui/StatCard";
import { StatusDot } from "../components/ui/StatusDot";
import { EmptyState, ErrorState } from "../components/ui/States";
import { useCameraName, useCameras, useEvents, useEventsToday, useFleet, type FleetItem } from "../hooks/queries";
import { useOpenEvent } from "../hooks/useEventDrawer";
import { useNow } from "../hooks/useNow";
import { clockTime, relativeTime, seconds } from "../utils/format";
import { useHighlighted } from "../websocket/recentEvents";

function CameraList({ fleet, selectedId, onSelect }: { fleet: FleetItem[]; selectedId: number; onSelect: (id: number) => void }) {
  const selected = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const button = selected.current;
    const list = button?.parentElement;
    if (!button || !list) return;

    // Keep the selection visible when the vertical list becomes a horizontal strip.
    // Scroll only the list so an orientation change never moves the video off screen.
    const observer = new ResizeObserver(() => {
      list.scrollTo({
        left: button.offsetLeft + (button.offsetWidth - list.clientWidth) / 2,
        top: button.offsetTop + (button.offsetHeight - list.clientHeight) / 2,
      });
    });
    observer.observe(list);
    return () => observer.disconnect();
  }, [selectedId]);

  return (
    <nav className="card cam-list" aria-label="Cameras">
      {fleet.map(({ camera, health, stream }) => (
        <button
          key={camera.id}
          ref={camera.id === selectedId ? selected : undefined}
          className={`cam-item ${camera.id === selectedId ? "selected" : ""}`}
          onClick={() => onSelect(camera.id)}
          aria-current={camera.id === selectedId}
        >
          <StatusDot tone={health.tone} />
          <span className="grow">
            <span className="name" style={{ display: "block" }}>
              {camera.name}
            </span>
            <span className="sub">
              {health.label}
              {stream?.reporting && stream.fps !== null ? ` · ${stream.fps.toFixed(0)} fps` : ""}
            </span>
          </span>
        </button>
      ))}
    </nav>
  );
}

function LatestEvents({ events }: { events: ReturnType<typeof useEvents> }) {
  const cameraName = useCameraName();
  const open = useOpenEvent();
  const highlighted = useHighlighted();
  const now = useNow();
  return (
    <section className="card panel">
      <div className="panel-title">
        Latest events <a href={`#/events`}>View all</a>
      </div>
      {events.isPending ? (
        <Skeleton height={60} />
      ) : !events.data ? (
        <ErrorState title="Failed to load events" message={events.error.message} onRetry={() => void events.refetch()} compact />
      ) : events.data.items.length === 0 ? (
        <EmptyState icon={UserRound} title="No events yet" hint="Nobody has been detected on this camera." compact />
      ) : (
        <ul className="event-list">
          {events.data.items.map((e) => (
            <li key={e.event_id}>
              <EventItem event={e} cameraName={cameraName(e.camera_id)} now={now} highlighted={highlighted.has(e.event_id)} onOpen={open} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Stage({ item }: { item: FleetItem }) {
  const { camera, stream, status, health, lastError, updatedAt } = item;
  const today = useEventsToday(camera.id);
  const latest = useEvents({ cameraId: camera.id, limit: 5, offset: 0 });
  const now = useNow();
  const engine = status?.engine;
  const shouldRun = status?.should_run ?? camera.desired_state === "running";
  const last = latest.data?.items[0];

  return (
    <div className="stage">
      <div className="stage-head">
        <h2>
          {camera.name}
          <Badge tone={health.tone}>{health.label}</Badge>
        </h2>
        <span className="updated muted">
          <Clock size={14} /> Updated {updatedAt ? clockTime(updatedAt) : "never"}
        </span>
      </div>

      <VideoPlayer key={camera.id} cameraId={camera.id} shouldRun={shouldRun} health={health} chips={<LiveChips stream={stream} />} />

      {lastError && (
        <div className="errbox" role="alert" style={{ marginTop: 0 }}>
          <CircleAlert size={18} style={{ flex: "none" }} />
          <div>
            <strong>Problem</strong>
            <div>{lastError}</div>
          </div>
        </div>
      )}

      <div className="strip">
        <StatCard icon={UserRound} label="Events today" value={today.data} loading={today.isPending} />
        <StatCard
          icon={Clock}
          label="Last detection"
          value={latest.isPending ? undefined : last ? relativeTime(last.timestamp, now) : "None yet"}
          hint={last ? clockTime(new Date(last.timestamp).getTime()) : undefined}
          tone={last ? "accent" : "idle"}
          loading={latest.isPending}
        />
      </div>

      <LatestEvents events={latest} />

      <details className="card panel diag">
        <summary>Diagnostics</summary>
        <dl>
          <dt>Engine</dt>
          <dd>{engine ? (engine.manager === "reachable" ? engine.state : engine.manager.replace("_", " ")) : "-"}</dd>
          <dt>Last frame</dt>
          <dd>{stream?.reporting ? `${seconds(stream.last_frame_age)} ago` : "-"}</dd>
          <dt>Heartbeat</dt>
          <dd>{stream?.heartbeat_age != null ? `${seconds(stream.heartbeat_age)} ago` : "never"}</dd>
          <dt>Starts</dt>
          <dd>{engine?.starts ?? "-"}</dd>
          <dt>Config applied</dt>
          <dd>{engine?.applied == null ? "-" : engine.applied ? "yes" : "pending"}</dd>
        </dl>
      </details>
    </div>
  );
}

export function MonitoringPage({ cameraId, onSelect }: { cameraId: number | null; onSelect: (id: number) => void }) {
  const cameras = useCameras();
  const fleet = useFleet(cameras.data);

  let content;
  if (cameras.isPending) {
    content = (
      <div className="monitor">
        <div className="card cam-list">
          <Skeleton height={44} />
          <Skeleton height={44} />
        </div>
        <Skeleton height={420} style={{ borderRadius: 12 }} />
      </div>
    );
  } else if (!cameras.data) {
    content = <ErrorState title="Failed to load cameras" message={cameras.error.message} onRetry={() => void cameras.refetch()} />;
  } else if (cameras.data.length === 0) {
    content = <EmptyState icon={CameraIcon} title="No cameras found" hint="Add a camera to watch it here.">
        <a className="btn btn-primary" href="#/cameras">Add a camera</a>
      </EmptyState>;
  } else {
    const selected = fleet.find((f) => f.camera.id === cameraId) ?? fleet[0];
    if (selected) {
      content = (
        <div className="monitor">
          <CameraList fleet={fleet} selectedId={selected.camera.id} onSelect={onSelect} />
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={selected.camera.id} initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }}>
              <Stage item={selected} />
            </motion.div>
          </AnimatePresence>
        </div>
      );
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Monitoring</h1>
          <p>Select a camera to inspect its live feed and diagnostics.</p>
        </div>
      </div>
      {content}
    </div>
  );
}
