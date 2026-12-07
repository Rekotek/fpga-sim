// The "Agent lab" tab (decision 219): the agents' chat of the agentic web runtime. The chat lives outside React
// (chat.ts); the tab only lends it a place on the screen.
import { useEffect, useRef } from "react";
import { showLabChat } from "./chat";

export function LabPanel() {
  const place = useRef<HTMLDivElement>(null);
  useEffect(() => (place.current ? showLabChat(place.current) : undefined), []);
  return <div ref={place} className="grid min-h-0 min-w-0 overflow-hidden" data-testid="lab-panel" />;
}
