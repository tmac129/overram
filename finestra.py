"""OverRam in una finestra sua anche senza l'app per Mac: su Windows la apre Edge, che c'e' sempre, senza schede ne' indirizzo.

La chiave passa alla pagina dopo il «#», che i browser non mandano mai in rete. La finestra tiene aperta una richiesta: quando sparisce, OverRam si spegne.
"""
import base64, ctypes, io, os, pathlib, subprocess, sys, threading, time, webbrowser, zipfile
import xml.etree.ElementTree as ET

from lingua import tr

BROWSER = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe", "BraveSoftware/Brave-Browser/Application/brave.exe")
MESSAGGIO = "Scegli la cartella del progetto su cui lavorare"
SCEGLI = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.Form -Property @{TopMost = $true}; "
          "$d = New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description = 'Scegli la cartella del progetto su cui lavorare'; if ($d.ShowDialog($f) -eq 'OK') { $d.SelectedPath }")
MASSIMO = 28_000_000  # byte di una richiesta: un file da 20 MB scritto in base64
APERTO = 50_000_000  # byte di testo che puo' uscire da un documento


def trova_browser():
    for base in filter(None, map(os.environ.get, ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"))):
        for b in BROWSER:
            if (p := pathlib.Path(base) / b).is_file():
                return p


def avvisa(testo):
    """La finestra nera del programma parte ridotta: gli errori vanno mostrati a parte."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, testo, "OverRam", 0x10)


def documento(dati, parte, paragrafi):
    """Il testo di un file fatto di XML dentro uno ZIP: Word e LibreOffice."""
    with zipfile.ZipFile(io.BytesIO(dati)) as z:
        if z.getinfo(parte).file_size > APERTO:
            raise ValueError
        radice = ET.fromstring(z.read(parte))
    nome = lambda e: e.tag.rsplit("}", 1)[-1]

    def testo(e):
        if nome(e) in ("tab", "br", "line-break"):
            return "\t" if nome(e) == "tab" else "\n"
        if nome(e) in ("delText", "instrText"):  # parole cancellate e comandi dei campi
            return ""
        proprio = "" if parte.startswith("word/") and nome(e) != "t" else e.text or ""
        return proprio + "".join(testo(f) + ("" if parte.startswith("word/") else f.tail or "") for f in e if nome(f) not in paragrafi)
    return "\n".join(testo(p) for p in radice.iter() if nome(p) in paragrafi)


def leggi(nome, dati):
    """Un allegato come testo, con gli stessi messaggi dell'app per Mac."""
    tipo = pathlib.PurePath(nome).suffix.lower()
    try:
        if tipo == ".pdf" or dati.startswith(b"%PDF"):
            return {"nome": nome, "errore": f"Su questo sistema non leggo i PDF. Apri {nome}, copia il testo e incollalo qui."}
        if tipo == ".docx":
            testo = documento(dati, "word/document.xml", ("p",))
        elif tipo == ".odt":
            testo = documento(dati, "content.xml", ("p", "h"))
        elif tipo in (".doc", ".rtf"):
            return {"nome": nome, "errore": f"{nome} è in un formato vecchio: aprilo, salvalo come .docx e riprova."}
        elif dati[:2] in (b"\xff\xfe", b"\xfe\xff"):
            testo = dati.decode("utf-16")
        elif b"\0" in dati:
            raise ValueError
        else:
            try:
                testo = dati.decode("utf-8-sig")
            except UnicodeDecodeError:
                testo = dati.decode("cp1252", "replace")
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        return {"nome": nome, "errore": f"Non riesco a leggere {nome}: vanno bene testi, codice e Word."}
    return {"nome": nome, "testo": testo} if testo.strip() else {"nome": nome, "errore": f"In {nome} non c'è testo."}


class Finestra:
    def __init__(self, chiudi):
        self.chiudi, self.browser = chiudi, None
        self.lucchetto, self.aperte, self.ultima = threading.Lock(), 0, None  # quante pagine ci tengono aperti, e quando e' sparita l'ultima

    def apri(self, indirizzo, cartella):
        b = trova_browser()
        if b:
            # un profilo solo suo: cosi' il processo e' questa finestra e basta, e non si mescola con le schede dell'utente
            self.browser = subprocess.Popen([str(b), f"--app={indirizzo}", f"--user-data-dir={cartella}", "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--window-size=1100,780"],
                                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(indirizzo)
        threading.Thread(target=self.guarda, daemon=True).start()

    def guarda(self, passo=1):
        """Quando la finestra e' chiusa spegne tutto. Una ricarica dura un attimo; se Edge e' ancora vivo si aspetta di piu', la pagina puo' tornare."""
        while True:
            time.sleep(passo)
            with self.lucchetto:
                viva = self.browser and self.browser.poll() is None
                if self.browser and not viva and not self.aperte and not self.ultima:  # chiuso prima di mostrare la pagina
                    self.ultima = time.monotonic() + 25 * passo
                if not self.aperte and self.ultima and time.monotonic() - self.ultima > (30 if viva else 5) * passo:
                    return self.chiudi()

    def tieni(self, scrivi):
        """Resta qui finche' la pagina e' aperta."""
        with self.lucchetto:
            self.aperte += 1
        try:
            while True:
                scrivi(b"\n")
                time.sleep(1)
        finally:
            with self.lucchetto:
                self.aperte -= 1
                self.ultima = time.monotonic()

    def esegui(self, d):
        fai = d.get("fai")
        if fai == "cartella":
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", SCEGLI.replace(MESSAGGIO, tr(MESSAGGIO).replace("'", "''"))], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            return {"percorso": r.stdout.decode("utf-8", "replace").strip("\ufeff\r\n") or None}
        if fai == "file":
            return leggi(str(d["nome"]), base64.b64decode(d["dati"]))
        if fai == "detta":  # Win+H, la dettatura di Windows: scrive dove sta il cursore
            tasti = ctypes.windll.user32.keybd_event
            for tasto, su in ((0x5B, 0), (0x48, 0), (0x48, 2), (0x5B, 2)):
                tasti(tasto, 0, su, 0)
            return {"ok": True}
        if fai == "esci":
            threading.Timer(.3, self.chiudi).start()  # prima si risponde alla pagina
            return {"ok": True}
        raise ValueError("Richiesta non valida.")

    def finisci(self):
        if self.browser and self.browser.poll() is None:
            self.browser.terminate()
