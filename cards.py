"""
Share pictures: the image that shows up when a link to an issue is posted on
Reddit, Facebook, iMessage and so on. Each one carries the issue's headline and
its drawing.

They are drawn on this Mac by Google Chrome, running unseen, while the writing
desk is open. The finished pictures live in assets/cards/ and are published like
any other file. Without Chrome nothing breaks: the issue is shared with the
site's general picture instead.
"""

import html
import os
import re
import shutil
import subprocess
import tempfile
import threading

CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
]
WIDTH, HEIGHT = 1200, 630
BUSY = threading.Lock()

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible+Next:wght@400..700&family=Literata:opsz,wght@7..72,400..700&display=block">
<style>
* { box-sizing: border-box; margin: 0; }
html, body { width: 1200px; height: 630px; overflow: hidden; background: #fcfaf5; color: #17150f; }
body { position: relative; font-family: "Atkinson Hyperlegible Next", Arial, sans-serif; }
.bar { position: absolute; inset: 0 0 auto; height: 10px; background: #2f4560; }
.brand { position: absolute; left: 72px; top: 58px; display: flex; align-items: center; gap: 14px;
  font: 600 34px Literata, Georgia, serif; letter-spacing: -.01em; }
.brand img { width: 46px; height: 46px; }
.head { position: absolute; left: 72px; top: 130px; height: 368px; width: %(text_width)s;
  display: flex; align-items: center; }
h1 { font: 600 70px/1.13 Literata, Georgia, serif; letter-spacing: -.014em; text-wrap: balance; }
.plate { position: absolute; right: 72px; top: 58px; width: 384px; height: 440px; background: #f3f0e7;
  display: grid; place-items: center; }
.plate svg { width: 330px; height: 330px; fill: none; stroke-linecap: round; stroke-linejoin: round; }
.k { stroke: #17150f; } .a { stroke: #2f4560; } .f { fill: #fff; } .s { fill: #e6ebf1; }
.af { fill: #2f4560; } .kf { fill: #17150f; }
.foot { position: absolute; left: 72px; right: 72px; top: 534px; padding-top: 22px;
  border-top: 1px solid #d8d3c5; display: flex; justify-content: space-between;
  font-size: 25px; font-weight: 500; color: #5f5a4d; }
</style></head><body>
<div class="bar"></div>
<div class="brand"><img src="file://%(logo)s" alt="">%(site)s</div>
<div class="head"><h1>%(title)s</h1></div>
%(plate)s
<div class="foot"><span>%(domain)s</span><span>%(byline)s</span></div>
<script>
document.fonts.ready.then(function () {
  var h = document.querySelector("h1"), size = 70;
  while (size > 34 && (h.offsetHeight > 350 || h.scrollWidth > h.parentNode.clientWidth))
    h.style.fontSize = (size -= 2) + "px";
});
</script></body></html>"""


def chrome():
    for path in CHROME:
        if os.path.exists(path):
            return path
    return None


def draw(card):
    """Make one picture. card: title, art (inline SVG or ""), path, site, domain,
    byline, logo. Returns True if the picture was written."""
    browser = chrome()
    if not browser:
        return False
    art = card.get("art") or ""
    page = PAGE % {
        "title": html.escape(card["title"]), "site": html.escape(card["site"]),
        "domain": html.escape(card["domain"]), "byline": html.escape(card["byline"]),
        "logo": html.escape(card["logo"]),
        "plate": '<div class="plate">%s</div>' % art if art else "",
        "text_width": "620px" if art else "1056px",
    }
    work = tempfile.mkdtemp(prefix="pdbrief-card-")
    try:
        source, shot = os.path.join(work, "card.html"), os.path.join(work, "card.png")
        with open(source, "w", encoding="utf-8") as f:
            f.write(page)
        # Its own throwaway profile, so it never touches the Chrome you browse with.
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--allow-file-access-from-files",
             "--user-data-dir=" + os.path.join(work, "profile"),
             "--force-device-scale-factor=1", "--window-size=%d,%d" % (WIDTH, HEIGHT),
             "--virtual-time-budget=8000", "--screenshot=" + shot, "file://" + source],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
        if not os.path.exists(shot) or png_size(shot) != (WIDTH, HEIGHT):
            return False
        os.makedirs(os.path.dirname(card["path"]), exist_ok=True)
        shutil.copyfile(shot, card["path"] + ".part")
        os.replace(card["path"] + ".part", card["path"])
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def refresh(cards):
    """Draw whichever pictures are missing, and clear out the ones they replace.
    The file name holds a fingerprint of the headline and drawing, so a changed
    headline means a new picture."""
    if not BUSY.acquire(False):
        return []
    made = []
    try:
        for card in cards:
            if os.path.exists(card["path"]) or not draw(card):
                continue
            made.append(os.path.basename(card["path"]))
            folder, keep = os.path.split(card["path"])
            old = re.compile(re.escape(card["slug"]) + r"-[0-9a-f]{8}\.png$")
            for name in os.listdir(folder):
                if name != keep and old.match(name):
                    os.remove(os.path.join(folder, name))
    finally:
        BUSY.release()
    return made
