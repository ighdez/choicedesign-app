// Saves files on the user's computer and reads the ones the user chooses.

export const MAX_FILE = 5_000_000;   // the same as in py/files.py

const TYPES = {
  excel: ["choicedesign-design.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"],
  script: ["choicedesign-design.py", "text/x-python"],
  project: ["choicedesign-project.json", "application/json"],
};

// content: text or bytes. A link to a file in memory, clicked by the page, starts the download.
export function download(kind, content) {
  const [name, type] = TYPES[kind];
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

// Python sends the bytes of a file as text (base64), because messages are text.
export const bytes = base64 => Uint8Array.from(atob(base64), letter => letter.charCodeAt(0));

// Text of a project file. Only what has to be kept: Python can calculate the rest again.
export function projectText(project, result) {
  const kept = result?.ended && result.design ? {
    project: result.project, ended: result.ended, initial: result.initial, current: result.current,
    iteration: result.iteration, elapsed: result.elapsed, trace: result.trace, design: result.design,
  } : null;
  return JSON.stringify({ app: "choicedesign", format: 1, project, result: kept }, null, 1);
}
