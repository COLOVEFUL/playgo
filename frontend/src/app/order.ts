import type { SessionView, WsEvent } from "../types";

type Frame = Extract<WsEvent,{type:"state" | "clocks"}>;
type Stamp = {instance_id:string;state_seq:number};

/** revision 只判等。实例切换必须由当前连接首份完整快照确认。 */
export class StateOrder {
  instance = "";
  seq = -1;
  revision = "";
  private wanted = -1;

  accept(frame: Frame, handshake = false): "apply" | "ignore" | "recover" | "restart" {
    const full = frame.type === "state";
    const {instance_id:id,state_seq:seq} = frame;
    if (!id || !Number.isSafeInteger(seq) || seq < 0) return !this.instance && !id ? "apply" : "ignore";
    const restart = !!this.instance && this.instance !== id;
    if (restart && !(handshake && full)) return "ignore";
    if (!restart && seq < this.seq) return "ignore";
    if (!full && (seq === this.seq || (this.instance && id !== this.instance))) return "ignore";
    if (!full && (!this.instance || seq !== this.seq+1 || frame.revision !== this.revision)) {
      this.wanted = Math.max(this.wanted,seq);
      return "recover";
    }
    if (full && !restart && !handshake && seq === this.seq) return "ignore";
    this.instance=id;
    this.seq=seq;
    if (full) this.revision=frame.session?.revision ?? "";
    if (restart || seq>=this.wanted) this.wanted=-1;
    return restart ? "restart" : "apply";
  }

  needsSnapshot() { return this.wanted > this.seq; }

  http(view: Pick<SessionView,"session"> & Stamp):boolean {
    if (!view.instance_id || !view.session) return !this.instance;
    if (!Number.isSafeInteger(view.state_seq) || view.state_seq < 0) return false;
    if (this.instance && this.instance !== view.instance_id) return false;
    if (view.state_seq < this.seq) return false;
    this.instance=view.instance_id;
    this.seq=view.state_seq;
    this.revision=view.session?.revision ?? "";
    return true;
  }
}
