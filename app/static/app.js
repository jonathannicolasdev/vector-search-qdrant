const $ = (id) => document.getElementById(id);
const OFFLINE = "Can't reach the app. Check that Docker is running, then try again.";
let latest = 0;
let asking = null; // lets a running answer be stopped

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error(OFFLINE);
  }
  if (response.ok) return response.status === 204 ? null : response.json();
  const body = await response.json().catch(() => ({}));
  throw new Error(typeof body.detail === "string" ? body.detail : OFFLINE);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function deleteButton(label, question, path) {
  const button = element("button", "link", "Delete");
  button.type = "button";
  button.setAttribute("aria-label", `Delete ${label}`);
  button.onclick = async () => {
    if (!confirm(`${question} This can't be undone.`)) return;
    try {
      await api(path, { method: "DELETE" });
      await refresh();
    } catch (error) {
      showProblem(`Not deleted. ${error.message}`);
    }
  };
  return button;
}

// The words are a rough guide for this model. The number is the exact similarity.
function matchLabel(score) {
  const [name, text] =
    score >= 0.5 ? ["strong", "Strong match"] : score >= 0.35 ? ["good", "Good match"] : ["weak", "Weak match"];
  const label = element("span", `match ${name}`);
  const bars = element("i");
  bars.append(element("b"));
  label.append(bars, `${text}, ${score.toFixed(2)}`);
  return label;
}

function passage(note) {
  const text = element("p");
  const start = note.highlight ? note.text.indexOf(note.highlight) : -1;
  if (start < 0) {
    if (note.highlight) text.append(element("mark", "", note.text));
    else text.textContent = note.text;
    return text;
  }
  const end = start + note.highlight.length;
  text.append(note.text.slice(0, start), element("mark", "", note.highlight), note.text.slice(end));
  return text;
}

function resultRow(note, number) {
  const row = element("li");
  const meta = element("div", "meta");
  if (number) {
    row.id = `source-${number}`;
    row.tabIndex = -1;
    meta.append(element("span", "number", number));
  }
  if (note.score !== undefined) meta.append(matchLabel(note.score));
  if (note.file) {
    meta.append(element("span", "", note.page ? `${note.file}, page ${note.page}` : note.file));
  } else {
    meta.append(
      element("span", "", note.topic),
      deleteButton(`note: ${note.text}`, "Delete this note?", `/api/notes/${note.id}`),
    );
  }
  row.append(passage(note), meta);
  return row;
}

function fileRow(file) {
  const row = element("li");
  row.append(
    element("strong", "", file.name),
    deleteButton(file.name, `Remove ${file.name} from the app?`, `/api/files?name=${encodeURIComponent(file.name)}`),
    element("span", "", `${file.passages} ${file.passages === 1 ? "passage" : "passages"}`),
  );
  return row;
}

function showProblem(text) {
  $("message").textContent = text;
  $("message").hidden = !text;
}

async function loadLibrary() {
  const [topics, files] = await Promise.all([api("/api/topics"), api("/api/files")]);
  const chosen = $("topic").value;
  $("topic").replaceChildren(new Option("everything", ""), ...topics.map((t) => new Option(t, t)));
  $("topic").value = topics.includes(chosen) ? chosen : "";
  $("topics").replaceChildren(...topics.filter((t) => t !== "files").map((t) => new Option(t, t)));
  $("files").replaceChildren(...files.map(fileRow));
}

async function refresh() {
  const id = ++latest;
  asking?.abort();
  $("answer").hidden = true;
  const q = $("q").value.trim();
  try {
    await loadLibrary();
    const params = new URLSearchParams();
    const topic = $("topic").value;
    if (topic) params.set("topic", topic);
    if (q) {
      params.set("q", q);
      params.set("min_score", $("min").value);
    }
    const notes = await api(`/api/${q ? "search" : "notes"}?${params}`);
    if (id !== latest) return; // a newer search has started
    showProblem("");
    $("list").replaceChildren(...notes.map((note) => resultRow(note)));
    if (q) {
      $("heading").textContent = notes.length
        ? "Closest matches"
        : Number($("min").value) === 0 ? "No matches. Try different words." : "No close matches. Try a lower minimum match.";
    } else if (topic === "files") {
      $("heading").textContent = "Search to look inside your files";
    } else {
      $("heading").textContent = notes.length ? "Your notes" : "No notes yet. Add a note or a file to start.";
    }
  } catch (error) {
    if (id !== latest) return;
    $("heading").textContent = "Something went wrong";
    showProblem(error.message);
  }
}

// Turn [1] or [1, 2] in the answer into buttons that jump to the source.
function withCitations(text, count) {
  return text.split(/(\[\d+(?:\s*,\s*\d+)*\])/).flatMap((part, i) => {
    if (i % 2 === 0) return [part];
    const numbers = part.match(/\d+/g).map(Number);
    if (numbers.some((n) => n < 1 || n > count)) return [part];
    return numbers.map((n) => {
      const button = element("button", "cite", n);
      button.type = "button";
      button.setAttribute("aria-label", `Go to source ${n}`);
      button.onclick = () => $(`source-${n}`)?.focus();
      return button;
    });
  });
}

async function ask() {
  const q = $("q").value.trim();
  if (!q) return $("q").focus();
  const id = ++latest;
  asking?.abort();
  const control = (asking = new AbortController());
  const note = (text, problem) => {
    $("answerNote").textContent = text;
    $("answerNote").className = problem ? "problem" : "";
  };
  let answer = "";
  let sources = [];
  showProblem("");
  $("list").replaceChildren();
  $("heading").textContent = "";
  $("answerText").replaceChildren();
  $("answer").hidden = false;
  $("answer").dataset.state = "busy";
  $("stop").hidden = false;
  note("Finding passages");

  const handle = (event) => {
    if (event.sources) {
      sources = event.sources;
      $("list").replaceChildren(...sources.map((s, i) => resultRow(s, i + 1)));
      $("heading").textContent = sources.length ? "Sources" : "";
      note(sources.length
        ? "Reading the sources. The first answer can take a minute."
        : "Nothing close enough to answer from. Try a lower minimum match or different words.");
    } else if (event.text) {
      answer += event.text;
      $("answerText").textContent = answer;
      note("Writing");
    } else if (event.error) {
      throw new Error(event.error);
    } else if (event.done && sources.length) {
      if (!answer.trim()) throw new Error("The AI didn't write anything. Try again.");
      note("Written by a small AI on this computer. It can be wrong, so check the sources.");
    }
  };

  try {
    const response = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ q, topic: $("topic").value || null, min_score: Number($("min").value) }),
      signal: control.signal,
    }).catch((error) => { throw error.name === "AbortError" ? error : new Error(OFFLINE); });
    if (!response.ok) throw new Error(OFFLINE);
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let waiting = "";
    let finished = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (id !== latest) return;
      if (done) break;
      const lines = (waiting + value).split("\n");
      waiting = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        handle(event);
        finished ||= Boolean(event.done);
      }
    }
    if (!finished) throw new Error("The answer was cut off. Try again.");
  } catch (error) {
    if (id !== latest) return;
    if (error.name === "AbortError") note("Stopped.");
    else note(error instanceof TypeError ? "The answer was cut off. Try again." : error.message, true);
  }
  $("answerText").replaceChildren(...withCitations(answer.trim(), sources.length));
  $("stop").hidden = true;
  $("answer").dataset.state = "done";
}

async function upload(files) {
  if (!files.length || $("drop").classList.contains("busy")) return;
  const status = $("uploaded");
  const problems = [];
  let added = 0;
  $("drop").classList.add("busy");
  $("file").disabled = true;
  status.className = "";
  for (const file of files) {
    status.textContent = `Reading ${file.name}`;
    const body = new FormData();
    body.append("file", file);
    try {
      await api("/api/files", { method: "POST", body });
      added += 1;
    } catch (error) {
      problems.push(`${file.name}: ${error.message}`);
    }
  }
  $("drop").classList.remove("busy");
  $("file").disabled = false;
  $("file").value = "";
  const done = added ? `${added} ${added === 1 ? "file" : "files"} added.` : "";
  status.textContent = [done, ...problems].filter(Boolean).join(" ");
  status.className = problems.length ? "problem" : "";
  if (added) await refresh();
}

$("search").onsubmit = (event) => { event.preventDefault(); refresh(); };
$("ask").onclick = ask;
$("stop").onclick = () => asking?.abort();
$("q").oninput = () => { if (!$("q").value) refresh(); };
$("topic").onchange = refresh;
$("min").oninput = () => { $("minOut").textContent = Number($("min").value).toFixed(2); };
$("min").onchange = refresh;

$("file").onchange = () => upload([...$("file").files]);
// Handle drops anywhere, so a near miss doesn't open the file and leave the page.
window.addEventListener("dragover", (event) => {
  event.preventDefault();
  $("drop").classList.toggle("over", $("drop").contains(event.target));
});
window.addEventListener("dragleave", (event) => { if (!event.relatedTarget) $("drop").classList.remove("over"); });
window.addEventListener("drop", (event) => {
  event.preventDefault();
  $("drop").classList.remove("over");
  if ($("drop").contains(event.target)) upload([...event.dataTransfer.files]);
});

$("add").onsubmit = async (event) => {
  event.preventDefault();
  const text = $("text").value.trim();
  if (!text) return;
  const button = $("add").querySelector("button");
  button.disabled = true;
  try {
    await api("/api/notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, topic: $("newTopic").value.trim() || "general" }),
    });
    $("text").value = "";
    $("added").textContent = "Note added.";
    $("added").className = "";
    await refresh();
  } catch (error) {
    $("added").textContent = `Not added. ${error.message}`;
    $("added").className = "problem";
  }
  button.disabled = false;
};

refresh();
