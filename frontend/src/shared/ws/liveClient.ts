export type WsStatus = "CONNECTED" | "RECONNECTING" | "DISCONNECTED";

export interface LiveWsOptions {
  url: string;
  onMessage: (data: unknown) => void;
  onStatusChange: (status: WsStatus) => void;
  maxBackoffMs?: number;
}

export function createLiveWsClient(opts: LiveWsOptions): { close: () => void } {
  let ws: WebSocket | null = null;
  let closed = false;
  let attempt = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const maxBackoff = opts.maxBackoffMs ?? 10_000;

  const connect = () => {
    if (closed) return;
    ws = new WebSocket(opts.url);
    ws.onopen = () => {
      attempt = 0;
      opts.onStatusChange("CONNECTED");
    };
    ws.onmessage = (evt) => {
      try {
        opts.onMessage(JSON.parse(String(evt.data)));
      } catch {
        // Ignore malformed frames
      }
    };
    ws.onclose = () => {
      if (closed) {
        opts.onStatusChange("DISCONNECTED");
        return;
      }
      opts.onStatusChange("RECONNECTING");
      const delay = Math.min(maxBackoff, 500 * 2 ** attempt);
      attempt += 1;
      timer = setTimeout(connect, delay);
    };
  };

  connect();

  return {
    close: () => {
      closed = true;
      if (timer) clearTimeout(timer);
      ws?.close();
      opts.onStatusChange("DISCONNECTED");
    },
  };
}
