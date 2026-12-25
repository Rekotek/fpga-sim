// Status bar (spec section 9.3): simulation state, simulation time, clock cycle number, build result,
// a permanent note on limits with a link to the explanation. Time and clock cycle are read from the last
// frame, bypassing React.
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { t } from "../i18n";
import { currentSimulation } from "./actions";
import { formatInteger, formatSeconds, simSeconds } from "./format";
import { LimitsButton } from "./LimitsDialog";
import { useApp, type BuildState } from "./state";
import { SyncIndicator } from "./SyncUi";
import { useFrame } from "./useFrame";

function buildText(build: BuildState): string {
  switch (build.status) {
    case "none":
      return t("status.build.none");
    case "building": // BuildCounter shows the seconds
      return t("status.build.building", { seconds: formatSeconds(0) });
    case "ok":
      return build.cached
        ? t("status.build.cached")
        : t("status.build.ok", { seconds: formatSeconds(build.durationMs ?? 0) });
    case "failed":
      return t("status.build.failed");
    case "error":
      // errorText is already in the interface language (failureText, decision 183).
      return t("status.build.error", { text: build.errorText ?? "" });
  }
}

// The seconds of a running build. It is mounted for one build only, so its first `now` is never earlier than
// the start: a `now` kept between builds showed the idle time with a minus until the first tick.
function BuildCounter({ startedAt }: { startedAt: number }) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(performance.now());
    }, 100);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return t("status.build.building", { seconds: formatSeconds(now - startedAt) });
}

function BuildStatus() {
  const build = useApp((s) => s.build);
  const bad = build.status === "failed" || build.status === "error";
  return (
    <span className={cn("truncate", bad && "text-destructive")} data-testid="build-status">
      {build.status === "building" && build.startedAt !== null ? (
        <BuildCounter key={build.startedAt} startedAt={build.startedAt} />
      ) : (
        buildText(build)
      )}
    </span>
  );
}

const DOT: Record<string, string> = {
  running: "bg-success",
  paused: "bg-warning",
  finished: "bg-muted-foreground",
  idle: "bg-muted-foreground/50",
};

export function StatusBar() {
  const runState = useApp((s) => s.sim.run);
  const loaded = useApp((s) => s.sim.loaded);
  const live = useRef<HTMLSpanElement>(null);
  useFrame(() => {
    const data = currentSimulation()?.live;
    if (!live.current) return;
    const text = data ? t("status.sim", { seconds: simSeconds(data.timePs), cycle: formatInteger(data.cycle) }) : "";
    if (live.current.textContent !== text) live.current.textContent = text;
  });
  return (
    <footer className="flex items-center gap-4 border-t bg-panel px-2.5 py-1 text-xs text-muted-foreground">
      {loaded ? (
        <span className="flex items-center gap-1.5 whitespace-nowrap" data-state={runState} data-testid="run-state">
          <span className={cn("size-1.5 rounded-full", DOT[runState])} />
          {t(`status.run.${runState}`)}
        </span>
      ) : (
        <span className="flex items-center gap-1.5 whitespace-nowrap">
          <span className={cn("size-1.5 rounded-full", DOT.idle)} />
          {t("status.sim.none")}
        </span>
      )}
      <span className="font-mono whitespace-nowrap tabular-nums" ref={live} />
      <BuildStatus />
      <SyncIndicator />
      <span className="ml-auto flex items-center gap-1 whitespace-nowrap">
        {t("status.limits")}
        <LimitsButton />
      </span>
    </footer>
  );
}
