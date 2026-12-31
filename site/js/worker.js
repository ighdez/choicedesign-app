// Runs in the background thread: loads Python and passes requests to py/bridge.py.

const site = new URL("../", import.meta.url).href;
const send = text => postMessage(text);

async function get(path) {
  const response = await fetch(site + path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response;
}

async function load() {
  const { loadPyodide } = await import(`${site}vendor/pyodide.mjs`);
  const python = await loadPyodide({ indexURL: `${site}vendor/` });

  // pandas (and what it needs) comes with Pyodide. The other wheels are listed in the lock file.
  const lock = await (await get("vendor.lock.json")).json();
  const wheels = lock.files.filter(file => file.install).map(file => `${site}vendor/${file.name}`);
  await python.loadPackage(["pandas", ...wheels], { errorCallback: text => { throw new Error(text); } });

  for (const name of ["model.py", "optimise.py", "results.py", "files.py", "bridge.py"]) {
    python.FS.writeFile(`/home/pyodide/${name}`, await (await get(`py/${name}`)).text());
  }
  return python.pyimport("bridge");
}

const loading = load();
loading.then(
  bridge => bridge.ready(send),
  error => send(JSON.stringify({ event: "error", message: String(error) })),
);

onmessage = async message => (await loading).handle(message.data, send);
