/// <reference types="vite/client" />

const build = import.meta.env.VITE_PLAYGO_BUILD || "source";
import { protocol } from "./generated/protocol";
export const versionHeaders = { "X-PlayGo-Build": build + "/" + protocol };

export async function matchesBuild(): Promise<boolean> {
  try {
    const reply = await fetch("/api/build", {cache:"no-store"});
    if (!reply.ok) return false;
    const data = await reply.json();
    return data.app === "PlayGo" && data.build === build && data.protocol === protocol;
  } catch {
    return false;
  }
}
