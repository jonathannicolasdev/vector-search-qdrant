const $ = (id) => document.getElementById(id);
let latest = 0;

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`${response.status} ${path}`);
  return response.status === 204 ? null : response.json();
}

function showError(text) {
  $("message").textContent = text;
  $("message").hidden = !text;
}

function row(note) {
  const item = document.createElement("li");
  const text = document.createElement("p");
  const span = document.createElement("span");
  span.textContent = note.text;
  if (note.score !== undefined) span.className = "hit";
  text.append(span);

  const score = document.createElement("span");
  score.className = "score";
  score.textContent = note.score === undefined ? "" : note.score.toFixed(2);

  const topic = document.createElement("span");
  topic.className = "meta";
  topic.textContent = note.topic;

  const remove = document.createElement("button");
  remove.type = "button";
  remove.textContent = "Delete";
  remove.setAttribute("aria-label", `Delete note: ${note.text}`);
  remove.onclick = async () => {
    if (!confirm("Delete this note? This can't be undone.")) return;
    try {
      await api(`/api/notes/${note.id}`, { method: "DELETE" });
      await refresh();
    } catch {
      showError("The note wasn't deleted. Check that Docker is running, then try again.");
    }
  };
  item.append(text, score, topic, remove);
  return item;
}

async function loadTopics() {
  const topics = await api("/api/topics");
  const chosen = $("topic").value;
  $("topic").replaceChildren(new Option("All topics", ""), ...topics.map((t) => new Option(t, t)));
  $("topic").value = topics.includes(chosen) ? chosen : "";
  $("topics").replaceChildren(...topics.map((t) => new Option(t, t)));
}

async function refresh() {
  const id = ++latest;
  const q = $("q").value.trim();
  try {
    await loadTopics();
    const params = new URLSearchParams();
    if ($("topic").value) params.set("topic", $("topic").value);
    if (q) {
      params.set("q", q);
      params.set("min_score", $("min").value);
    }
    const notes = await api(`/api/${q ? "search" : "notes"}?${params}`);
    if (id !== latest) return; // a newer search has started
    showError("");
    $("list").replaceChildren(...notes.map(row));
    $("heading").textContent = q
      ? notes.length ? "Closest matches" : "No close matches. Try a lower minimum match."
      : notes.length ? "All notes" : "No notes yet. Add your first one.";
  } catch (error) {
    console.error(error);
    if (id !== latest) return;
    $("heading").textContent = "Notes unavailable";
    showError("Can't reach the database. Check that Docker is running, then reload this page.");
  }
}

$("search").onsubmit = (event) => { event.preventDefault(); refresh(); };
$("q").oninput = () => { if (!$("q").value) refresh(); };
$("topic").onchange = refresh;
$("min").oninput = () => { $("minOut").textContent = Number($("min").value).toFixed(2); };
$("min").onchange = refresh;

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
    await refresh();
  } catch (error) {
    console.error(error);
    $("added").textContent = "The note wasn't added. Check that Docker is running, then try again.";
  }
  button.disabled = false;
};

refresh();
