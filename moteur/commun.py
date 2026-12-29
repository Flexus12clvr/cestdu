"""Chemins, palette et navigateur partagés par tous les outils."""
import base64, io, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path
from PIL import Image

RACINE = Path(__file__).resolve().parent.parent
PUBS, REELS, SORTIES = RACINE/"contenu/publications", RACINE/"contenu/reels", RACINE/"sorties"
ENCRE, TAMPON, BLANC = "#1D1A6B", "#E0301E", "#FFFFFF"
# Une couleur de feuillet par rubrique, comme dans une liasse autocopiante
FEUILLETS = {"logement": "#F6B8C6", "achats": "#FFD84D", "transports": "#9FE0C0",
             "argent": "#A9C8FF", "contrats": "#FFB27A"}
MENTION = "Média indépendant, sans lien avec l’administration. Information générale, pas un conseil juridique."

def charger(dossier=PUBS):
    return [json.loads(p.read_text("utf8")) for p in sorted(dossier.glob("*.json"))]

def chrome():
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if os.path.exists(p): return p
    raise SystemExit("Chrome ou Edge introuvable")

class Navigateur:
    """Un seul Chrome sans fenêtre, à profil jetable, gardé ouvert : le démarrage est l'étape la plus lente."""
    def __enter__(self):
        import urllib.request
        from websockets.sync.client import connect
        self.dos = Path(tempfile.mkdtemp(prefix="cestdu_")); self.n = 0
        self.p = subprocess.Popen([chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--disable-extensions",
            "--disable-background-networking", "--disable-component-update", "--disable-sync", "--no-default-browser-check", "--mute-audio",
            "--allow-file-access-from-files", "--remote-debugging-port=0", f"--user-data-dir={self.dos/'profil'}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        f = self.dos/"profil/DevToolsActivePort"; fin = time.time() + 90
        while time.time() < fin:
            try:
                port = f.read_text().split()[0]
                cibles = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=30))
                self.ws = connect([c for c in cibles if c["type"] == "page"][0]["webSocketDebuggerUrl"], max_size=None); break
            except (OSError, IndexError): time.sleep(.2)
        else: self.__exit__(); raise SystemExit("Chrome n'a pas démarré")
        return self

    def __exit__(self, *_):
        try: self.cmd("Browser.close")
        except Exception: self.p.terminate()
        try: self.p.wait(20)
        except subprocess.TimeoutExpired: self.p.kill()
        shutil.rmtree(self.dos, ignore_errors=True)

    def cmd(self, methode, **params):
        self.n += 1; self.ws.send(json.dumps({"id": self.n, "method": methode, "params": params}))
        while True:
            m = json.loads(self.ws.recv(timeout=90))
            if m.get("id") == self.n:
                if "error" in m: raise RuntimeError(m["error"])
                return m["result"]

    def ouvrir(self, html, l=1080, h=1350, attendre="true"):
        """Charge la page, attend polices et images ; renvoie le titre (il contient le contrôle de débordement)."""
        f = self.dos/"page.html"; f.write_text(html, "utf8")
        self.cmd("Emulation.setDeviceMetricsOverride", width=l, height=h, deviceScaleFactor=1, mobile=False)
        self.cmd("Page.navigate", url=f.as_uri())
        r = self.cmd("Runtime.evaluate", awaitPromise=True, returnByValue=True, expression="""new Promise(async ok=>{
          for(;;){if(document.readyState=='complete'&&location.href!='about:blank'&&(%s))break;await new Promise(r=>setTimeout(r,25))}
          await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()));ok(document.title)})""" % attendre)
        return r["result"].get("value", "")

    def image(self, l, h, y=0, transparent=False):
        self.cmd("Emulation.setDefaultBackgroundColorOverride", **({"color": {"r": 0, "g": 0, "b": 0, "a": 0}} if transparent else {}))
        d = self.cmd("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip={"x": 0, "y": y, "width": l, "height": h, "scale": 1})
        im = Image.open(io.BytesIO(base64.b64decode(d["data"]))); im.load()
        return im if transparent else im.convert("RGB")

    def feuillets(self, html, n, h):
        """Images des n feuillets empilés, et la liste de ceux qui débordent (chaîne vide = tout va bien)."""
        titre = self.ouvrir(html, 1080, h, "document.title.startsWith('DEBORD')")
        return [self.image(1080, h, h * i) for i in range(n)], re.search(r"DEBORD:([\d,]*);", titre)[1]

    def pdf(self, html, dest):
        self.ouvrir(html, 794, 1123)
        d = self.cmd("Page.printToPDF", printBackground=True, preferCSSPageSize=True)
        Path(dest).write_bytes(base64.b64decode(d["data"]))
