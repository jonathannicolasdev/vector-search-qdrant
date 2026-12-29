"""Take the README screenshots from the real app, using your installed Google Chrome.

Runs a temporary copy of the app with demo notes, so your own notes are never
shown or changed. From the project folder, with Docker Desktop open:

    python -m pip install playwright
    python scripts/take_screenshots.py
"""
import json
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "screenshots"
URL = "http://localhost:8001"
COLLECTION = "readme-demo"
CONTAINER = "notes-readme-demo"
NOTES = [
    ("No coffee after 2 pm. I fall asleep much faster.", "health"),
    ("Stretch for ten minutes after every run.", "health"),
    ("Tomato pasta: garlic, olive oil, basil, ready in 20 minutes.", "recipes"),
    ("Banana pancakes need only eggs, oats and a ripe banana.", "recipes"),
    ("Kyoto is quietest early in the morning, before the tour buses.", "travel"),
    ("Pack a power adapter and a light rain jacket.", "travel"),
    ("Water the basil every two days and keep it near the window.", "home"),
]


def request(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read()


def wait_for_app(process):
    for _ in range(600):
        if process.poll() is not None:
            raise SystemExit("The demo app stopped early. See the Docker messages above.")
        try:
            return request(f"{URL}/api/topics")
        except OSError:
            time.sleep(1)
    raise SystemExit("The demo app did not start in time.")


def search(page, question, topic=""):
    page.fill("#q", question)
    if topic:
        page.select_option("#topic", topic)
    # Start at the app's usual minimum match, and lower it only if nothing is found.
    for minimum in ("0.3", "0.2", "0.1", "0"):
        page.fill("#min", minimum)
        with page.expect_response(
            lambda r: "/api/search?" in r.url and f"min_score={minimum}" in r.url
        ) as response:
            page.click("#search button")
        results = response.value.json()
        if results:
            break
    page.wait_for_timeout(500)
    print(f"\n{question}" + (f" (topic: {topic})" if topic else "") + f", minimum match {minimum}")
    for note in results:
        print(f"  {note['score']:.2f}  {note['text']}")


def save(page, name, **options):
    page.evaluate("document.activeElement?.blur()")
    page.mouse.move(0, 0)
    page.screenshot(path=OUT / name, **options)
    print(f"  Saved screenshots/{name}")


OUT.mkdir(exist_ok=True)
print("Starting a temporary copy of the app...")
app = subprocess.Popen(
    ["docker", "compose", "run", "--rm", "--build", "--name", CONTAINER,
     "-e", f"COLLECTION={COLLECTION}", "-p", "127.0.0.1:8001:8000", "app"],
    cwd=ROOT,
    stdin=subprocess.DEVNULL,
)
try:
    wait_for_app(app)
    for text, topic in NOTES:
        request(f"{URL}/api/notes", "POST", {"text": text, "topic": topic})

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1200, "height": 700}, device_scale_factor=2)
        page.goto(URL)
        page.wait_for_selector("#list li")

        search(page, "What animals make good pets?")
        save(page, "search.png")

        page.set_viewport_size({"width": 390, "height": 760})
        save(page, "phone.png")
        page.set_viewport_size({"width": 1200, "height": 700})

        search(page, "a quick dinner", topic="recipes")
        save(page, "topic.png")

        page.goto(URL)
        page.wait_for_selector("#list li")
        page.fill("#text", "The train to the airport takes 50 minutes. Book a seat the day before.")
        page.fill("#newTopic", "travel")
        page.click("#add button")
        page.wait_for_selector("text=Note added.")
        page.wait_for_timeout(400)
        print("\nAdding a note")
        save(page, "add-note.png")
        browser.close()
finally:
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    try:
        request(f"http://localhost:6333/collections/{COLLECTION}", "DELETE")
    except OSError:
        pass
print("\nDone. The demo notes were removed.")
