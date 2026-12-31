// Talks to Python, which runs in a Web Worker: a background thread, so the page never freezes.
// The two sides only exchange messages. The page sends a request; the worker answers with
// events: {event: "ready" | "start" | "improvement" | "progress" | "done" | "failed" |
// "checked" | "results" | "file" | "opened" | "rejected" | "error", ...}.

export class Engine {
  #worker = null;   // "#" marks a private field, like a leading underscore in Python
  #onEvent;

  constructor(onEvent) {
    this.#onEvent = onEvent;
  }

  start() {
    // A worker loaded directly from js/worker.js would not follow the security policy written
    // in index.html. One created from a blob (a file in memory) inherits it.
    const code = `import ${JSON.stringify(new URL("worker.js", import.meta.url).href)};`;
    const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
    const worker = new Worker(url, { type: "module" });

    // Ignore anything that arrives from a worker that was already stopped.
    const send = event => { if (worker === this.#worker) this.#onEvent(event); };
    worker.onmessage = message => send(JSON.parse(message.data));
    worker.onerror = error => send({ event: "error", message: error.message || "worker" });
    this.#worker = worker;
  }

  // request.type is one of those in REQUESTS, in py/bridge.py.
  send(request) {
    this.#worker.postMessage(JSON.stringify(request));
  }

  // Python cannot be interrupted halfway, so stopping means closing the worker.
  // The page already has the best design, because it receives every improvement.
  stop() {
    this.#worker?.terminate();
    this.#worker = null;
  }
}
