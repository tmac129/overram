"""Lo schermo di OverRam Code: disegna la conversazione e il campo per scrivere, e legge i tasti.

Il filo principale sta in `giro`: ascolta la tastiera e disegna. Il lavoro vero gira in un altro filo, che usa i metodi sotto "per chi lavora".
Non usa lo schermo alternativo: le righe che escono dall'alto restano nella storia del terminale, quindi rotella, ricerca e copia funzionano come sempre.
"""
import codecs, difflib, functools, os, re, sys, threading, time, types, unicodedata

from lingua import tr

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
CONTROLLI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
BASTA, GRASSETTO, CORSIVO = "\033[0m", "\033[1m", "\033[3m"
COLORI = re.compile(r"\033\[[0-9;]*m")
LEGGIBILE = 110  # oltre questa larghezza una riga di testo si legge male

# Il terminale vecchio di Windows e quello di Linux senza finestre non hanno i segni piu' nuovi
POVERO = os.environ.get("TERM") == "linux" or WINDOWS and not (os.environ.get("WT_SESSION") or os.environ.get("TERM_PROGRAM"))
INVITO, GOMITO, FRECCIA, TACCA, GIRO = (">", "└", "►", "│", "-\\|/") if POVERO else ("❯", "⎿", "⏵", "▎", "▁▂▃▄▅▆▇█▇▆▅▄▃▂")
PUNTO = "⏺" if MAC else "●"
FINITO = "*" if POVERO else "▅"


def pulito(testo):
    """Senza sequenze di controllo: un file o il modello potrebbero usarle per nascondere quello che c'e' sullo schermo."""
    return CONTROLLI.sub("", testo.replace("\r\n", "\n"))


# ---------- colori ----------

@functools.lru_cache(None)
def _vicino(rgb):
    """Il colore piu' simile nella tavolozza da 256, per i terminali che non li hanno tutti."""
    livelli = 0, 95, 135, 175, 215, 255
    tutti = [(r, g, b) for r in livelli for g in livelli for b in livelli] + [(8 + 10 * i,) * 3 for i in range(24)]
    return 16 + min(range(240), key=lambda i: sum((x - y) ** 2 for x, y in zip(tutti[i], rgb)))


class Tema:
    """Ogni colore e' gia' la sequenza da stampare. I nomi che iniziano con fondo_ colorano lo sfondo.
    Dopo la barra c'e' il numero per i terminali da 256 colori, dove il piu' simile non sarebbe ne' verde ne' rosso."""
    SCURO = dict(marchio="f0711f", luce="ffc49b", tenue="999999", riga="888888", verde="4eba65", rosso="ff6b80", ambra="ffc107", blu="b1b9f9", viola="af87ff",
                 fondo_utente="373737", fondo_piu="225c2b/22", fondo_meno="7a2936/52", fondo_piu_forte="2f7d3d/28", fondo_meno_forte="a34255/88")
    CHIARO = dict(marchio="c2410c", luce="f0711f", tenue="666666", riga="999999", verde="2c7a39", rosso="ab2b3f", ambra="8a5a00", blu="4a5bd6", viola="8700ff",
                  fondo_utente="ececec", fondo_piu="d2f4d9/194", fondo_meno="ffe0e3/224", fondo_piu_forte="93dfa5/157", fondo_meno_forte="ffb0b9/217")

    def __init__(self, chiaro=False, tutti=True):
        self.chiaro, self.tutti = chiaro, tutti
        for nome, esa in (self.CHIARO if chiaro else self.SCURO).items():
            setattr(self, nome, self.codice(esa, nome.startswith("fondo")))

    def codice(self, esa, fondo=False):
        esa, _, numero = esa.partition("/")
        rgb = tuple(int(esa[i:i + 2], 16) for i in (0, 2, 4))
        return f"\033[{48 if fondo else 38};" + ("2;%d;%d;%dm" % rgb if self.tutti else f"5;{numero or _vicino(rgb)}m")


# ---------- testo a capo ----------

@functools.lru_cache(4096)
def _colonne(c):
    return 0 if unicodedata.category(c) in ("Mn", "Me", "Cf") else 2 if unicodedata.east_asian_width(c) in "WF" else 1


def largo(testo):
    """Quante colonne occupa sullo schermo, senza contare i colori."""
    testo = COLORI.sub("", testo)
    return len(testo) if testo.isascii() else sum(map(_colonne, testo))


def accorcia(testo, colonne):
    """Una riga sola, con i puntini se non ci sta."""
    testo = testo.replace("\n", " ")
    if largo(testo) <= colonne:
        return testo
    testo = testo[:4 * max(0, colonne)]  # con una riga lunghissima il giro qui sotto durerebbe secondi
    while testo and largo(testo) > colonne - 1:
        testo = testo[:-1]
    return testo.rstrip() + "…" if colonne > 0 else ""


def spezza(testo, colonne, parole=True):
    """Dove andare a capo: [(da, a)], tra le parole quando si puo'. Gli spazi in fondo restano nella loro riga."""
    righe, da, dopo_spazio, usate, colonne = [], 0, 0, 0, max(1, colonne)
    for i, c in enumerate(testo):
        if c == "\n":
            righe.append((da, i))
            da, dopo_spazio, usate = i + 1, i + 1, 0
            continue
        n = _colonne(c)
        if usate + n > colonne and not (parole and c == " "):
            taglio = dopo_spazio if parole and dopo_spazio > da else i
            righe.append((da, taglio))
            da, usate = taglio, largo(testo[taglio:i])
        usate += n
        if c == " ":
            dopo_spazio = i + 1
    return righe + [(da, len(testo))]


def stendi(pezzi, colonne, primo="", altri=None, parole=True, fondo=""):
    """Le righe di un testo a colori, [(stile, testo)]. `primo` e `altri` sono l'inizio della prima riga e delle altre; `fondo` colora fino al margine."""
    altri = " " * largo(primo) if altri is None else altri
    posto, tutto, righe = colonne - largo(primo), "".join(t for _, t in pezzi), []
    for n, (da, a) in enumerate(spezza(tutto, posto, parole)):
        a = da + len(tutto[da:a].rstrip(" ")) if parole else a  # uno spazio oltre il margine coprirebbe l'ultima lettera
        riga, qui = altri if n else primo, 0
        for stile, t in pezzi:
            parte = t[max(0, da - qui):max(0, a - qui)]
            qui += len(t)
            riga += f"{stile}{parte}{BASTA}" if stile and parte else parte
        righe.append(fondo + riga + fondo + " " * (colonne - largo(riga)) + BASTA if fondo else riga)
    return righe


# ---------- il testo del modello ----------

IN_LINEA = re.compile(r"`([^`\n]+)`|\*\*(?=\S)(.+?)(?<=\S)\*\*|(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?![\w*])|\[([^\]\n]+)\]\((https?://[^)\s]+)\)")


def in_linea(testo, tema, stile=""):
    """Grassetto, corsivo, codice e collegamenti dentro una riga."""
    pezzi, da = [], 0
    for m in IN_LINEA.finditer(testo):
        pezzi.append((stile, testo[da:m.start()]))
        da, (codice, forte, corsivo, nome, indirizzo) = m.end(), m.groups()
        if codice:
            pezzi.append((stile + tema.blu, codice))
        elif forte or corsivo:
            pezzi += in_linea(forte or corsivo, tema, stile + (GRASSETTO if forte else CORSIVO))
        else:
            pezzi += [(stile, nome), (stile + tema.tenue, f" ({indirizzo})" if nome != indirizzo else "")]
    return pezzi + [(stile, testo[da:])]


def _a_meta(r):
    """L'ultima riga mentre arriva: i segni ancora aperti valgono come chiusi, cosi' il testo non salta quando si chiudono."""
    r = re.sub(r"(?<!^)[*`]+$|^`{1,2}$", "", r)
    if r.count("`") % 2:
        return r + "`"
    return r + "**" if re.search(r"\*\*(?=\S)", re.sub(r"`[^`]*`|\*\*(?=\S).+?(?<=\S)\*\*", "", r)) else r


@functools.lru_cache(4000)
def _riga(r, colonne, tema):
    if not r.strip():
        return [""]
    if m := re.match(r"\s{0,3}#{1,6}\s+(.*?)\s*#*$", r):
        return stendi(in_linea(m[1], tema, GRASSETTO), colonne)
    if re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", r):
        return [f"{tema.riga}{'─' * colonne}{BASTA}"]
    if m := re.match(r"(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)", r):
        rientro = min(len(m[1].expandtabs(4)), colonne // 3)
        return stendi(in_linea(m[3], tema), colonne, f"{' ' * rientro}{m[2] if m[2][0].isdigit() else '-'} ")
    if m := re.match(r"\s*>\s?(.*)", r):
        inizio = f"{tema.tenue}{TACCA}{BASTA} "
        return stendi(in_linea(m[1], tema, tema.tenue), colonne, inizio, inizio)
    return stendi(in_linea(r.strip(), tema), colonne)


@functools.lru_cache(4000)
def _codice(r, colonne, tema):
    return stendi([(tema.blu, r.expandtabs(4))], colonne, "  ", parole=False)


@functools.lru_cache(200)
def _tabella(righe, colonne, tema):
    celle = [[c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", r.strip()[1:].rstrip("| "))] for r in righe]
    testa = len(celle) > 1 and all(re.fullmatch(r":?-+:?", c) for c in celle[1] if c)
    celle = [[in_linea(c, tema, GRASSETTO if testa and not i else "") for c in r] for i, r in enumerate(celle) if not (testa and i == 1)]
    n = max(map(len, celle))
    celle = [r + [[("", "")]] * (n - len(r)) for r in celle]
    larghe = [max(1, *(largo("".join(t for _, t in r[k])) for r in celle)) for k in range(n)]
    while sum(larghe) + 3 * n + 1 > colonne and max(larghe) > 4:  # si stringe sempre la piu' larga
        larghe[larghe.index(max(larghe))] -= 1
    bordo = [f"{tema.riga}{a}{b.join('─' * (x + 2) for x in larghe)}{c}{BASTA}" for a, b, c in ("┌┬┐", "├┼┤", "└┴┘")]
    fuori, barra = [bordo[0]], f"{tema.riga}│{BASTA}"
    for i, r in enumerate(celle):
        alte = [stendi(c, x) for c, x in zip(r, larghe)]
        for y in range(max(map(len, alte))):
            fuori.append(barra + barra.join(f" {c[y] if y < len(c) else ''}{' ' * (x - largo(c[y] if y < len(c) else ''))} " for c, x in zip(alte, larghe)) + barra)
        fuori.append(bordo[1 if i < len(celle) - 1 else 2])
    return fuori


def markdown(testo, colonne, tema, arriva=False):
    """Le righe di un testo scritto dal modello: titoli, elenchi, citazioni, tabelle e codice. Con `arriva` l'ultima riga e' ancora a meta'."""
    fuori, codice, tabella, tutte = [], None, [], testo.split("\n")
    for i, r in enumerate(tutte):
        recinto = re.match(r"(\s*)(```|~~~)", r)
        if codice is not None:
            if recinto:
                codice = None
            else:
                fuori += _codice(r[len(codice):] if r.startswith(codice) else r, colonne, tema)
            continue
        if re.match(r"\s*\|.*\|", r):
            tabella.append(r)
            continue
        if tabella:
            fuori += _tabella(tuple(tabella), colonne, tema)
            tabella = []
        if recinto:
            codice = recinto[1]
        elif r.strip() or fuori and fuori[-1]:  # mai due righe vuote di fila
            fuori += _riga(_a_meta(r) if arriva and i == len(tutte) - 1 else r, colonne, tema)
    if tabella:
        fuori += _tabella(tuple(tabella), colonne, tema)
    while fuori and not fuori[-1]:
        fuori.pop()
    return fuori


# ---------- le differenze di un file ----------

def differenze(prima, dopo, massimo=300):
    """([(segno, numero, [(cambiato, testo)])], aggiunte, tolte, righe non mostrate). Il segno e' '+', '-', ' ' oppure '…' tra due parti lontane."""
    a, b = (pulito(x or "").expandtabs(4).splitlines() for x in (prima, dopo))
    righe, piu, meno = [], 0, 0
    for gruppo in difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(3) if len(a) * len(b) < 4e6 else [[("replace", 0, len(a), 0, len(b))]]:
        if righe:
            righe.append(("…", None, []))
        for tipo, i1, i2, j1, j2 in gruppo:
            if tipo == "equal":
                righe += [(" ", j + 1, [(False, b[j])]) for j in range(j1, j2)]
                continue
            piu, meno = piu + j2 - j1, meno + i2 - i1
            coppie = [_parole(x, y) for x, y in zip(a[i1:i2], b[j1:j2])] if i2 - i1 == j2 - j1 <= 20 else []
            righe += [("-", i1 + n + 1, coppie[n][0] if coppie else [(False, r)]) for n, r in enumerate(a[i1:i2])]
            righe += [("+", j1 + n + 1, coppie[n][1] if coppie else [(False, r)]) for n, r in enumerate(b[j1:j2])]
    return righe[:massimo], piu, meno, max(0, len(righe) - massimo)


def _parole(x, y):
    """Le stesse due righe divise in pezzi (cambiato, testo), se si somigliano abbastanza."""
    p, q = (re.findall(r"\w+|\s+|.", r) for r in (x[:2000], y[:2000]))
    s = difflib.SequenceMatcher(None, p, q, autojunk=False)
    if len(p) * len(q) > 40_000 or s.ratio() < .5:
        return [(False, x)], [(False, y)]
    passi = s.get_opcodes()
    return ([(t != "equal", "".join(p[i1:i2])) for t, i1, i2, _, _ in passi] + [(False, x[2000:])],
            [(t != "equal", "".join(q[j1:j2])) for t, _, _, j1, j2 in passi] + [(False, y[2000:])])


# ---------- la tastiera ----------

TASTI = {"\r": "invio", "\n": "a-capo", "\t": "tab", "\x7f": "indietro", "\x08": "indietro", "\x03": "ctrl-c", "\x04": "ctrl-d", "\x01": "inizio", "\x05": "fine",
         "\x0b": "ctrl-k", "\x15": "ctrl-u", "\x17": "via-parola", "\x0c": "ctrl-l", "\x19": "ctrl-y", "\x02": "sinistra", "\x06": "destra", "\x10": "su", "\x0e": "giu",
         **{f"\x1b{a}{c}": n for a in "[O" for c, n in dict(A="su", B="giu", C="destra", D="sinistra", H="inizio", F="fine").items()},
         "\x1b[Z": "shift-tab", "\x1b[3~": "canc", "\x1b[1~": "inizio", "\x1b[7~": "inizio", "\x1b[4~": "fine", "\x1b[8~": "fine",
         **{f"\x1b[1;{m}{c}": n for m in "359" for c, n in dict(C="parola-dopo", D="parola-prima").items()}, "\x1bf": "parola-dopo", "\x1bb": "parola-prima",
         "\x1b\x7f": "via-parola", "\x1b\x08": "via-parola", **{s: "a-capo" for s in ("\x1b\r", "\x1b\n", "\x1b[13;2u", "\x1b[27;2;13~")}}
SEQUENZA = re.compile(r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|P[^\x1b]*\x1b\\|\[[0-?]*[ -/]*[@-~]|O.|[^\[\]OP\x1b])", re.S)
INCOLLA, INCOLLATO = "\x1b[200~", "\x1b[201~"


def eventi(dati, scaduto=False):
    """Divide quello che arriva dal terminale in ('tasto', nome), ('testo', lettere) e ('incolla', testo).
    Restituisce anche il resto: una sequenza a meta', che da sola vale il tasto Esc solo se dopo un momento (`scaduto`) non arriva altro."""
    trovati = []
    while dati:
        if dati.startswith(INCOLLA):
            dentro, fine, dopo = dati[len(INCOLLA):].partition(INCOLLATO)
            if not fine and not scaduto:
                return trovati, dati
            trovati.append(("incolla", dentro))
            dati = dopo
        elif dati[0] == "\x1b":
            m = SEQUENZA.match(dati)
            if not m and not scaduto:
                return trovati, dati
            s = m[0] if m else "\x1b"
            if s == "\x1b" or s in TASTI:
                trovati.append(("tasto", TASTI.get(s, "esc")))
            dati = dati[len(s):]
        elif dati[0] < " " or dati[0] == "\x7f":
            if dati[0] in TASTI:
                trovati.append(("tasto", TASTI[dati[0]]))
            dati = dati[1:]
        else:
            testo = re.match(r"[^\x00-\x1f\x7f]+", dati)[0]
            # un Invio con altro testo subito dietro e' testo incollato in un terminale che non lo dice: resta una richiesta sola
            if m := re.match(r"[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", dati):
                if re.search(r"[\r\n][^\r\n]", m[0]):
                    trovati.append(("incolla", m[0]))
                    dati = dati[len(m[0]):]
                    continue
            trovati.append(("testo", testo))
            dati = dati[len(testo):]
    return trovati, ""


class Tastiera:
    """Mac e Linux: i byte della tastiera cosi' come arrivano, senza aspettare Invio e senza che il sistema li stampi."""

    def __init__(self):
        import signal, termios
        self.fd, self.termios, self.signal = sys.stdin.fileno(), termios, signal
        self.prima = termios.tcgetattr(self.fd)
        modi = termios.tcgetattr(self.fd)
        modi[0] &= ~(termios.IXON | termios.ICRNL | termios.INLCR | termios.ISTRIP)
        modi[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG | termios.IEXTEN)
        modi[6][termios.VMIN], modi[6][termios.VTIME] = 1, 0
        termios.tcsetattr(self.fd, termios.TCSANOW, modi)
        self.lettore = codecs.getincrementaldecoder("utf-8")("ignore")
        self.legge, self.scrive = os.pipe()
        os.set_blocking(self.legge, False)
        os.set_blocking(self.scrive, False)
        signal.signal(signal.SIGWINCH, lambda *_: None)  # basta che svegli l'attesa: la misura si rilegge a ogni giro
        signal.set_wakeup_fd(self.scrive, warn_on_full_buffer=False)

    def leggi(self, attesa):
        import select
        pronti = select.select([self.fd, self.legge], [], [], attesa)[0]
        if self.legge in pronti:
            os.read(self.legge, 4096)
        if self.fd not in pronti:
            return ""
        dati = os.read(self.fd, 65536)
        if not dati:
            raise EOFError
        return self.lettore.decode(dati)

    def sveglia(self):
        try:
            os.write(self.scrive, b"x")
        except OSError:
            pass

    def chiudi(self):
        self.signal.set_wakeup_fd(-1)
        self.termios.tcsetattr(self.fd, self.termios.TCSANOW, self.prima)


class TastieraWindows:
    """Windows: gli eventi della finestra. I tasti speciali arrivano gia' come sequenze, oppure solo con il loro codice nei terminali vecchi."""
    CODICI = {0x26: "\x1b[A", 0x28: "\x1b[B", 0x27: "\x1b[C", 0x25: "\x1b[D", 0x24: "\x1b[H", 0x23: "\x1b[F", 0x2E: "\x1b[3~"}

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w

        class Tasto(ctypes.Structure):
            _fields_ = [("giu", w.BOOL), ("volte", w.WORD), ("codice", w.WORD), ("scansione", w.WORD), ("lettera", w.WCHAR), ("stato", w.DWORD)]

        class Dentro(ctypes.Union):
            _fields_ = [("tasto", Tasto), ("altro", ctypes.c_byte * 16)]

        class Evento(ctypes.Structure):
            _fields_ = [("tipo", w.WORD), ("dentro", Dentro)]
        self.ctypes, self.w, self.Evento = ctypes, w, Evento
        self.k = k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetStdHandle.restype = k.CreateEventW.restype = w.HANDLE
        k.GetStdHandle.argtypes, k.SetEvent.argtypes, k.CreateEventW.argtypes = [w.DWORD], [w.HANDLE], [w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR]
        k.GetConsoleMode.argtypes, k.SetConsoleMode.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)], [w.HANDLE, w.DWORD]
        k.ReadConsoleInputW.argtypes = [w.HANDLE, ctypes.POINTER(Evento), w.DWORD, ctypes.POINTER(w.DWORD)]
        k.WaitForMultipleObjects.argtypes = [w.DWORD, ctypes.POINTER(w.HANDLE), w.BOOL, w.DWORD]
        self.entrata, self.uscita, self.evento = k.GetStdHandle(0xFFFFFFF6), k.GetStdHandle(0xFFFFFFF5), k.CreateEventW(None, False, False, None)
        self.prima = []
        for dove, modo in ((self.entrata, lambda m: m & 0x40 | 0x80 | 0x200 | 0x8), (self.uscita, lambda m: m | 0x1 | 0x4 | 0x8)):
            m = w.DWORD()
            k.GetConsoleMode(dove, ctypes.byref(m))
            self.prima.append((dove, m.value))
            k.SetConsoleMode(dove, modo(m.value)) or k.SetConsoleMode(dove, modo(m.value) & ~0x208)

    def leggi(self, attesa):
        aspetta = (self.w.HANDLE * 2)(self.entrata, self.evento)
        if self.k.WaitForMultipleObjects(2, aspetta, False, min(int(attesa * 1000) + 1, 60_000)) != 0:
            return ""
        eventi, n = (self.Evento * 256)(), self.w.DWORD()
        if not self.k.ReadConsoleInputW(self.entrata, eventi, 256, self.ctypes.byref(n)):
            raise EOFError
        dati = ""
        for e in eventi[:n.value]:
            t = e.dentro.tasto
            if e.tipo != 1 or not t.giu and t.codice != 0x12:  # Alt con i numeri scrive la lettera quando si lascia
                continue
            lettera = "" if t.lettera == "\0" else t.lettera
            if t.codice == 0x09 and t.stato & 0x10:
                lettera = "\x1b[Z"
            elif t.codice == 0x0D and t.stato & 0x1F:  # con Shift, Ctrl o Alt va a capo
                lettera = "\n"
            dati += (lettera or self.CODICI.get(t.codice, "") if t.giu else lettera) * max(1, t.volte)
        return dati.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")

    def sveglia(self):
        self.k.SetEvent(self.evento)

    def chiudi(self):
        for dove, modo in self.prima:
            self.k.SetConsoleMode(dove, modo)


# ---------- il campo per scrivere ----------

class Campo:
    def __init__(self):
        self.testo, self.qui, self.tagliato = "", 0, ""
        self.storia, self.posto, self.bozza = [], 0, ""

    def cambia(self, testo, qui=None):
        self.testo, self.qui = testo, len(testo) if qui is None else qui

    def metti(self, t):
        self.cambia(self.testo[:self.qui] + t + self.testo[self.qui:], self.qui + len(t))

    def togli(self, da, a, tieni=False):
        if tieni:
            self.tagliato = self.testo[da:a]
        self.cambia(self.testo[:da] + self.testo[a:], da)

    def svuota(self):
        if self.testo.strip() and self.testo != (self.storia or [None])[-1]:
            self.storia.append(self.testo)
        self.cambia("")
        self.posto = len(self.storia)

    def dove(self, tagli):
        """Riga e colonna del cursore, date le righe di `spezza`."""
        y = max(i for i, (da, _) in enumerate(tagli) if da <= self.qui)
        return y, largo(self.testo[tagli[y][0]:self.qui])

    def tasto(self, k, colonne):
        t, q, tagli = self.testo, self.qui, spezza(self.testo, colonne)
        y, x = self.dove(tagli)
        riga = tagli[y]
        prima = q - len(re.match(r"\W*\w*", t[:q][::-1])[0])  # al contrario: cercando la fine da ogni lettera, un testo lungo senza spazi bloccava il campo
        if k == "a-capo":
            self.metti("\n")
        elif k in ("indietro", "canc"):
            da, a = (q - 1, q) if k == "indietro" else (q, q + 1)
            while 0 < da < len(t) and _colonne(t[da]) == 0:  # accenti e varianti vanno via con la loro lettera
                da -= 1
            self.togli(max(0, da), a)
        elif k == "via-parola":
            self.togli(prima, q, tieni=True)
        elif k == "ctrl-u":
            self.togli(riga[0], q, tieni=True)
        elif k == "ctrl-k":
            self.togli(q, riga[1] if riga[1] > q else q + 1, tieni=True)
        elif k == "ctrl-y":
            self.metti(self.tagliato)
        elif k == "sinistra":
            self.qui = max(0, q - 1)
        elif k == "destra":
            self.qui = min(len(t), q + 1)
        elif k == "parola-prima":
            self.qui = prima
        elif k == "parola-dopo":
            self.qui = q + len(re.match(r"\W*\w*", t[q:])[0])
        elif k == "inizio":
            self.qui = riga[0]
        elif k == "fine":
            self.qui = riga[1] - (y < len(tagli) - 1 and t[riga[1]:riga[1] + 1] != "\n")
        elif k in ("su", "giu"):
            verso = -1 if k == "su" else 1
            if 0 <= y + verso < len(tagli):
                da, a = tagli[y + verso]
                self.qui = da
                while self.qui < a and largo(t[da:self.qui + 1]) <= x:
                    self.qui += 1
                self.qui -= self.qui == a and y + verso < len(tagli) - 1 and t[a:a + 1] != "\n" and a > da
            elif 0 <= self.posto + verso <= len(self.storia):  # oltre la prima o l'ultima riga: le richieste di prima
                if self.posto == len(self.storia):
                    self.bozza = t
                self.posto += verso
                self.cambia((self.storia + [self.bozza])[self.posto])


# ---------- lo schermo ----------

class Blocco:
    """Un pezzo della conversazione. `fai(colonne)` da' le sue righe; si rifa' solo quando cambia."""

    def __init__(self, fai, attaccato=False):
        self.fai, self.attaccato, self.pronte, self.lampeggia = fai, attaccato, None, False

    def righe(self, colonne):
        if self.lampeggia or not self.pronte or self.pronte[0] != colonne:
            self.pronte = colonne, self.fai(colonne)
        return self.pronte[1]


class Schermo:
    tr = staticmethod(tr)  # la pagina traduce da se': vedi SchermoPagina

    def __init__(self, uscita=None, tastiera=None, misure=None):
        self.uscita, self.tastiera, self.misure = uscita or sys.stdout, tastiera, misure or self._misure
        self.tema, self.lucchetto = Tema(), threading.RLock()
        self.cambiato = threading.Condition(self.lucchetto)
        self.blocchi, self.campo, self.coda = [], Campo(), []
        self.comandi, self.subito, self.su_fermo, self.esempio, self.titolo = {}, {}, lambda: None, "", "OverRam Code"
        self.lavoro = self.dialogo = self.menu = None
        self.libere = self.scorciatoie = self.finito = self.aperto = False
        self.fermo, self.memoria = threading.Event(), 0
        self.avviso, self.conferma = ("", 0), ""
        self.quadro, self.spinte, self.alta, self.misura = [], 0, 0, (0, 0)  # alta: quante righe dello schermo sono della conversazione
        self.sporco, self.disegnato, self.prossimo, self.ultimo_tasto, self.scritto = True, 0, 0, 0, None

    @staticmethod
    def _misure():
        try:
            c = os.get_terminal_size(sys.__stdout__.fileno())
            return (max(20, c.columns), max(4, c.lines)) if c.columns and c.lines else (80, 24)
        except (OSError, ValueError):
            return 80, 24

    # ---------- per chi lavora ----------

    def sveglia(self):
        """Qualcosa e' cambiato: il filo principale ridisegna appena puo'."""
        with self.lucchetto:
            if not self.sporco:
                self.sporco = True
                if self.tastiera:
                    self.tastiera.sveglia()

    def aggiungi(self, fai, attaccato=False):
        with self.lucchetto:
            self.blocchi.append(b := Blocco(fai, attaccato))
            self.sveglia()
        return b

    def aggiorna(self, blocco):
        with self.lucchetto:
            blocco.pronte = None
            self.sveglia()

    def testata(self, righe):
        """`righe()` da' per ogni riga i pezzi [(stile, testo)]."""
        def fai(w):
            fuori = []
            for pezzi in righe():
                r = "  "
                for stile, testo in pezzi:
                    r += f"{stile}{accorcia(tr(testo), w - largo(r))}{BASTA}"
                fuori.append(r)
            return fuori
        return self.aggiungi(fai)

    def nota(self, testo, colore="tenue", davanti="  ", attaccato=False):
        """Una riga dell'app, non del modello. Con `attaccato` non lascia la riga vuota sopra."""
        testo = pulito(tr(testo))
        return self.aggiungi(lambda w: stendi([(getattr(self.tema, colore), testo)], min(w, LEGGIBILE), f"{self.tema.tenue}{davanti}{BASTA}"), attaccato)

    def avviso_iniziale(self, testo, colore="tenue"):
        return self.nota(testo, colore, f"{TACCA} ")

    def utente(self, testo):
        testo = pulito(testo).expandtabs(4)

        def fai(w):
            righe = stendi([("", testo)], w - 1, f"{INVITO} ")
            fondo, n = self.tema.fondo_utente, max(map(largo, righe)) + 1
            return [f"{fondo}{r}{' ' * (n - largo(r))}{BASTA}" for r in righe]
        with self.lucchetto:
            return self.aggiungi(fai)

    def risposta(self):
        """Il testo del modello mentre arriva: `scrivi` riceve sempre tutto quello arrivato finora."""
        r = types.SimpleNamespace(testo="", arriva=True)

        def fai(w):
            righe = markdown(pulito(r.testo).strip("\n"), min(w, LEGGIBILE) - 2, self.tema, r.arriva)
            return [(f"{PUNTO} " if not i else "  ") + x if x else "" for i, x in enumerate(righe)]
        blocco = self.aggiungi(fai)

        def scrivi(testo, arriva=True):
            with self.lucchetto:
                r.testo, r.arriva = testo, arriva
                self.aggiorna(blocco)
        r.scrivi = scrivi
        return r

    def azione(self, nome, oggetto):
        """Una riga come «● Legge(conti.py)». `esito` la chiude, con quello che e' successo e le righe da mostrare sotto."""
        a = types.SimpleNamespace(bene=None, testo="", corpo=lambda w: [])
        nome, oggetto = tr(nome), pulito(tr(oggetto) if oggetto in ("tutto il progetto", "senza nome") else oggetto).expandtabs(4)  # percorsi e comandi si mostrano come sono

        def fai(w):
            t, w = self.tema, min(w, LEGGIBILE)
            acceso = a.bene is not None or self.dialogo or int(time.monotonic() * 1.8) % 2
            punto = f"{t.tenue if a.bene is None else t.verde if a.bene else t.rosso}{PUNTO if acceso else ' '}{BASTA} "
            righe = stendi([(GRASSETTO, nome), ("", f"({oggetto})")], w, punto, "    ")
            corpo, segno = a.corpo(w), f"  {t.tenue}{GOMITO}{BASTA}  "
            if a.testo:
                righe += stendi([(t.tenue if a.bene is not False else t.rosso, a.testo)], w, segno)
            elif corpo:
                corpo = [segno + corpo[0][5:], *corpo[1:]]
            return righe + corpo
        blocco = self.aggiungi(fai)
        blocco.lampeggia = True

        def esito(testo, bene=True, corpo=None):
            with self.lucchetto:
                a.bene, a.testo, a.corpo = bene, pulito(tr(testo)), corpo or a.corpo
                blocco.lampeggia = bene is None
                self.aggiorna(blocco)
        a.esito = esito
        return a

    def righe_differenze(self, righe, altre=0):
        """Il corpo di un'azione che cambia un file."""
        cifre = max([len(str(n)) for _, n, _ in righe if n] + [1])

        def fai(w):
            t, fuori = self.tema, []
            for segno, numero, pezzi in righe:
                fondo, forte = {"+": (t.fondo_piu, t.fondo_piu_forte), "-": (t.fondo_meno, t.fondo_meno_forte)}.get(segno, ("", ""))
                if segno == "…":
                    fuori.append(f"     {t.tenue}{'…':>{cifre}}{BASTA}")
                    continue
                inizio = f"{'' if fondo else t.tenue}{numero:>{cifre}} {segno} {'' if fondo else BASTA}"
                fuori += ["     " + r for r in stendi([(forte if c else fondo, x) for c, x in pezzi], w - 5, inizio, parole=False, fondo=fondo)]
            return fuori + ([f"     {t.ambra}{tr(f'Altre {altre} righe non mostrate qui.')}{BASTA}"] if altre else [])
        return fai

    def righe_uscita(self, testo, massimo=12):
        """Il corpo di un comando: le ultime righe, perche' gli errori di solito sono in fondo."""
        righe = pulito(testo).expandtabs(4).splitlines()
        sopra = len(righe) - massimo

        def fai(w):
            t = self.tema.tenue
            return ([f"     {t}{tr(f'… {sopra} righe sopra')}{BASTA}"] if sopra > 0 else []) + [f"     {t}{accorcia(r, w - 5)}{BASTA}" for r in righe[-massimo:]]
        return fai

    def lavora(self, testo, token=0):
        """La riga animata sopra il campo. Senza testo sparisce."""
        with self.lucchetto:
            if not testo:
                self.lavoro = None
            elif self.lavoro:
                self.lavoro.testo, self.lavoro.token = self.tr(testo), self.lavoro.token + token
            else:
                self.lavoro = types.SimpleNamespace(testo=self.tr(testo), token=token, inizio=time.monotonic())
            self.sveglia()

    def tempo(self):
        """Secondi di lavoro, senza quelli passati ad aspettare una risposta dell'utente."""
        return time.monotonic() - self.lavoro.inizio if self.lavoro else 0

    def controlla(self):
        if self.fermo.is_set():
            raise KeyboardInterrupt

    def scegli(self, titolo, domanda, voci, nota="", rapida=None, partenza=0, aiuto="Esc per fermare"):
        """Aspetta una scelta tra le voci. Restituisce la posizione, o None con Esc. `rapida` e' la voce che si prende anche con shift+tab."""
        with self.cambiato:
            inizio = time.monotonic()
            self.dialogo = d = types.SimpleNamespace(titolo=pulito(self.tr(titolo)), domanda=pulito(self.tr(domanda)), voci=[pulito(self.tr(v)) for v in voci], nota=pulito(self.tr(nota)), rapida=rapida, aiuto=self.tr(aiuto),
                                                     n=partenza, scelta=None, fatto=False, pronto=False, aperto=inizio)
            if inizio - self.ultimo_tasto > 20:
                self._stampa("\a")  # chi non sta guardando deve sapere che lo aspettiamo
            self.sveglia()
            self.cambiato.wait_for(lambda: d.fatto or self.finito)
            self.dialogo = None
            if self.lavoro:
                self.lavoro.inizio += time.monotonic() - inizio
            self.sveglia()
            return d.scelta

    def prossima(self):
        """La prossima richiesta dell'utente, o None quando si esce."""
        with self.cambiato:
            self.cambiato.wait_for(lambda: self.coda or self.finito)
            if self.finito:
                return None
            self.fermo.clear()
            self.sveglia()
            return self.coda.pop(0)

    def fine(self):
        """Il lavoro e' finito: se nessuno guarda suona."""
        with self.lucchetto:
            if self.lavoro and self.tempo() > 20 and time.monotonic() - self.ultimo_tasto > 20:
                self._stampa("\a")
            self.lavora(None)

    def ricomincia(self):
        """Schermo pulito. Quello che c'era resta nella storia del terminale."""
        with self.lucchetto:
            if self.aperto:
                piene = max((i + 1 for i, r in enumerate(self.quadro[:self.alta]) if r), default=0)
                self._stampa(f"\033[{self.misura[1]};1H" + "\n" * piene)
            self.blocchi, self.spinte, self.misura = [], 0, (0, 0)
            self.sveglia()

    def avvisa(self, testo, secondi=2.5):
        """Un messaggio breve sotto il campo."""
        with self.lucchetto:
            self.avviso = tr(testo), time.monotonic() + secondi
            self.sveglia()

    def esci(self):
        with self.cambiato:
            self.finito = True
            self.fermo.set()
            self.cambiato.notify_all()
            self.sveglia()

    # ---------- i tasti ----------

    def premi(self, tipo, valore):
        with self.lucchetto:
            self._premi(tipo, valore)

    def _premi(self, tipo, valore):
        ora, prima = time.monotonic(), self.ultimo_tasto
        self.ultimo_tasto = ora
        if self.dialogo and not (d := self.dialogo).pronto:
            # chi stava scrivendo quando si e' aperta la domanda non deve rispondere per sbaglio
            d.pronto = ora - max(d.aperto, prima) > .4 or tipo == "tasto" and valore in ("esc", "ctrl-c")
            if not d.pronto:
                return self._scrivi(tipo, valore) if tipo != "tasto" else None
        if self.dialogo:
            return self._rispondi(tipo, valore)
        conferma, self.conferma = self.conferma if ora < self.avviso[1] else "", ""
        if tipo != "tasto":
            return self._scrivi(tipo, valore)
        t, menu = self.campo.testo, self._menu()
        if valore == "ctrl-c" and self.lavoro or valore == "esc" and self.lavoro and not menu:
            self._ferma()
        elif valore == "ctrl-c" and t:
            self.campo.svuota()
        elif valore in ("ctrl-c", "ctrl-d") and not t:
            if conferma == valore:
                return self.esci()
            self.conferma = valore
            self.avvisa(f"Premi ancora Ctrl+{valore[-1].upper()} per uscire")
        elif valore == "esc":
            if menu:
                self.menu = False
            elif self.scorciatoie:
                self.scorciatoie = False
            elif t and conferma == "esc":
                self.campo.svuota()
            elif t:
                self.conferma = "esc"
                self.avvisa("Premi ancora Esc per cancellare il testo")
        elif valore == "shift-tab":
            self.libere = not self.libere
        elif valore == "ctrl-l":
            self.misura = 0, 0
        elif menu and valore in ("su", "giu"):
            self.menu = (self.menu + (1 if valore == "giu" else -1)) % len(menu)
        elif menu and valore in ("tab", "invio"):
            self.campo.cambia(menu[self.menu] + (" " if valore == "tab" else ""))
            if valore == "invio":
                self._invia()
        elif valore == "invio":
            if t[:self.campo.qui].endswith("\\"):
                self.campo.togli(self.campo.qui - 1, self.campo.qui)
                self.campo.metti("\n")
            else:
                self._invia()
        elif valore == "su" and not t and self.coda:
            self.campo.cambia(self.coda.pop())
        elif valore == "ctrl-d":
            self.campo.tasto("canc", self._posto())
        else:
            if valore == "indietro" and not t:
                self.scorciatoie = False
            self.campo.tasto(valore, self._posto())
            self._apri_menu(t)

    def _scrivi(self, tipo, valore):
        t = self.campo.testo
        if valore == "?" and not t and tipo == "testo":
            self.scorciatoie = not self.scorciatoie
            return
        self.scorciatoie = False
        self.campo.metti(pulito(valore.replace("\r\n", "\n").replace("\r", "\n")).expandtabs(4))
        self._apri_menu(t)

    def _apri_menu(self, prima):
        if self.campo.testo != prima:
            self.menu = 0

    def _menu(self):
        """I comandi che iniziano come quello che si sta scrivendo."""
        t = self.campo.testo
        if self.menu is False or not t.startswith("/") or re.search(r"\s", t):
            return []
        trovati = [c for c in self.comandi if c.startswith(t.lower())]
        self.menu = min(self.menu or 0, max(0, len(trovati) - 1))
        return trovati

    def _invia(self):
        testo = self.campo.testo.strip()
        if not testo:
            return
        self.campo.svuota()
        self.menu, self.scorciatoie = 0, False
        if testo.lower() in self.subito:
            return self.subito[testo.lower()]()
        self.coda.append(testo)
        self.cambiato.notify_all()

    def _ferma(self):
        if self.fermo.is_set():
            return
        self.fermo.set()
        self.lavoro.testo = "Mi fermo"
        if self.coda:  # quello che era in attesa torna nel campo, da rileggere
            self.campo.cambia("\n".join(self.coda + [self.campo.testo] * bool(self.campo.testo)))
            self.coda.clear()
        self.su_fermo()

    def _rispondi(self, tipo, valore):
        d, scelta = self.dialogo, None
        if tipo != "tasto":  # la parola "invio" incollata qui non e' il tasto Invio
            if tipo == "incolla" or not valore.isdecimal() or not 0 < int(valore) <= len(d.voci):
                return
            scelta = int(valore) - 1
        elif valore in ("su", "giu"):
            d.n = (d.n + (1 if valore == "giu" else -1)) % len(d.voci)
        elif valore == "invio":
            scelta = d.n
        elif valore == "shift-tab" and d.rapida is not None:
            scelta = d.rapida
        if scelta is not None or valore in ("esc", "ctrl-c"):
            d.scelta, d.fatto = scelta, True
            self.cambiato.notify_all()

    # ---------- il disegno ----------

    def _stampa(self, testo):
        try:
            self.uscita.write(testo)
            self.uscita.flush()
        except OSError:  # la finestra non c'e' piu'
            self.finito = True

    def _posto(self):
        return self.misura[0] - 3

    def _righe(self, w):
        """Tutta la conversazione, dalla prima riga."""
        righe = []
        for b in self.blocchi:
            righe += b.righe(w) if b.attaccato else ["", *b.righe(w)]
        return righe

    def _lavoro(self, w):
        t, l, ora = self.tema, self.lavoro, time.monotonic()
        testo, passo = l.testo + "…", int(ora * 12)
        secondi = int(ora - l.inizio)
        coda = f"({durata(secondi)}{f' · ↓ {l.token} token' if l.token else ''}{tr(' · esc per fermare') if not self.fermo.is_set() else ''})"
        testo = accorcia(testo, max(8, w - 3 - len(coda)))
        luce = passo % (len(testo) + 14) - 4  # un riflesso che passa sulla scritta
        lettere = "".join((t.luce if abs(i - luce) < 2 else t.marchio) + c for i, c in enumerate(testo))
        return f"{t.marchio}{GIRO[passo * 2 // 3 % len(GIRO)]} {lettere} {t.tenue}{accorcia(coda, w - 3 - largo(testo))}{BASTA}"

    def _dialogo(self, w):
        t, d = self.tema, self.dialogo
        righe = [f"{t.blu}{'─' * w}{BASTA}", *stendi([(t.blu + GRASSETTO, d.titolo)], w, " ")]
        righe += stendi([(t.ambra, d.nota)], min(w, LEGGIBILE), " ") if d.nota else []
        righe += ["", *stendi([("", d.domanda)], min(w, LEGGIBILE), " ")]
        for i, v in enumerate(d.voci):
            qui = i == d.n
            righe += stendi([(t.blu if qui else "", v)], w, f" {t.blu if qui else ''}{INVITO if qui else ' '} {i + 1}.{BASTA} ")
        return righe + ["", f" {t.tenue}{accorcia(d.aiuto, w - 1)}{BASTA}"]

    def _sotto(self, w):
        """Le righe sotto il campo: il menu dei comandi, le scorciatoie, un avviso, oppure la modalita'."""
        t = self.tema
        if menu := self._menu():
            n, da = max(map(len, self.comandi)) + 2, max(0, self.menu - 7)
            return [f"  {t.blu if da + i == self.menu else t.tenue}{accorcia(c.ljust(n) + tr(self.comandi[c]), w - 2)}{BASTA}" for i, c in enumerate(menu[da:da + 8])]
        if self.scorciatoie:
            voci = ("/ per i comandi", "shift+tab per le modifiche automatiche", "\\ e Invio per andare a capo", "esc per fermare", "freccia su per le richieste di prima", "ctrl+c due volte per uscire")
            colonne = max(1, min(3, (w - 2) // 42))
            return [f"  {t.tenue}{accorcia(''.join(tr(v).ljust(42) for v in voci[i:i + colonne]).rstrip(), w - 2)}{BASTA}" for i in range(0, len(voci), colonne)]
        if time.monotonic() < self.avviso[1]:
            return [f"  {t.tenue}{accorcia(self.avviso[0], w - 2)}{BASTA}"]
        colore, segno, modo = (t.viola, FRECCIA * 2, tr("modifiche automatiche")) if self.libere else (t.ambra, FRECCIA, tr("chiedo prima di ogni modifica"))
        riga = f"  {colore}{segno} {modo}{BASTA}"
        for coda in (tr(" (shift+tab per cambiare)"), " (shift+tab)", ""):
            if largo(riga) + len(coda) <= w:
                riga += f"{t.tenue}{coda}{BASTA}"
                break
        pieno = tr(f"memoria della conversazione: {self.memoria}%")
        if self.memoria >= 60 and largo(riga) + len(pieno) + 3 <= w:
            riga += " " * (w - largo(riga) - len(pieno)) + f"{t.ambra if self.memoria >= 90 else t.tenue}{pieno}{BASTA}"
        return [riga if largo(riga) <= w else f"  {colore}{accorcia(segno + ' ' + modo, w - 2)}{BASTA}"]

    def _pannello(self, w, h):
        """Le righe in fondo, e dove sta il cursore (riga, colonna) o None."""
        t, righe, attesa = self.tema, [""], self.dialogo is None
        if self.lavoro and attesa:
            righe += [self._lavoro(w), ""]
            if self.coda:
                righe += [f"  {t.tenue}{tr('In coda')}: {accorcia(c, w - 12)}{BASTA}" for c in self.coda[-3:]] + [""]
        if not attesa:
            return righe + self._dialogo(w), None
        riga = f"{t.viola if self.libere else t.riga}{'─' * w}{BASTA}"
        testo, tagli = self.campo.testo, spezza(self.campo.testo, w - 3)
        y, x = self.campo.dove(tagli)
        alte = min(len(tagli), max(3, h // 3))
        da = min(max(0, y - alte + 1), len(tagli) - alte)
        dentro = [("  " if da + i else f"{INVITO} ") + testo[a:b].rstrip() for i, (a, b) in enumerate(tagli[da:da + alte])]
        if not testo:
            dentro = [f"{INVITO} {t.tenue}{accorcia(tr(self.esempio), w - 3)}{BASTA}"]
        cursore = len(righe) + 1 + y - da, min(x + 2, w - 1)
        righe += [riga, *dentro, riga, *self._sotto(w)]
        return righe, cursore

    def disegna(self):
        w, h = misura = self.misure()
        nuova, self.misura = misura != self.misura, misura
        if nuova:
            self.quadro = [None] * h
        pannello, cursore = self._pannello(w, h)
        if (tolte := max(0, len(pannello) - h)) and cursore:
            cursore = max(0, cursore[0] - tolte), cursore[1]
        pannello, righe = pannello[tolte:], self._righe(w)
        v = self.alta = h - len(pannello)
        if nuova and self.spinte:
            self.spinte = max(0, len(righe) - v)
        cose = ["\033[?2026h\033[?25l"]
        while (fuori := len(righe) - self.spinte - v) > 0:  # le righe di troppo escono dall'alto, nella storia del terminale
            fuori = min(fuori, h)
            self._confronta(righe[self.spinte:self.spinte + fuori], cose)  # prima devono essere quelle giuste
            cose.append(f"\033[{h};1H" + "\n" * fuori)
            self.quadro = self.quadro[fuori:] + [""] * fuori
            self.spinte += fuori
        viste = righe[self.spinte:]
        viste += [""] * (v - len(viste))
        self._confronta(viste + pannello, cose)
        if cursore:
            cose.append(f"\033[{v + cursore[0] + 1};{cursore[1] + 1}H\033[?25h")
        titolo = f"{'● ' if self.lavoro else ''}{self.titolo}"
        if titolo != self.scritto:
            self.scritto = titolo
            cose.append(f"\033]0;{pulito(titolo)}\007")
        self._stampa("".join(cose) + "\033[?2026l")
        ora = time.monotonic()
        self.sporco, self.disegnato = False, ora
        # la prossima volta anche se non succede niente: animazioni e avvisi che scadono
        self.prossimo = min([ora + .1] * bool(self.lavoro) + [self.avviso[1]] * (self.avviso[1] > ora) + [ora + 60])

    def _confronta(self, righe, cose):
        """Riscrive solo le righe diverse da quelle gia' sullo schermo."""
        for i, r in enumerate(righe):
            if self.quadro[i] != r:
                self.quadro[i] = r
                cose.append(f"\033[{i + 1};1H\033[2K{r}")

    # ---------- aprire, girare, chiudere ----------

    def apri(self):
        """Prepara il terminale e gli chiede di che colore e' lo sfondo e a che riga siamo."""
        self.tastiera = self.tastiera or (TastieraWindows if WINDOWS else Tastiera)()
        self.aperto = True
        self._stampa("\033]11;?\007\033[6n\033[c")
        dati, fine = "", time.monotonic() + .4
        while not re.search(r"\x1b\[\?[\d;]*c", dati) and time.monotonic() < fine:
            dati += self.tastiera.leggi(max(0, fine - time.monotonic()))
        sfondo = re.search(r"\x1b\]11;rgba?:([0-9a-fA-F]{2})[0-9a-fA-F]*/([0-9a-fA-F]{2})[0-9a-fA-F]*/([0-9a-fA-F]{2})", dati)
        chiaro = bool(sfondo) and sum(int(x, 16) * k for x, k in zip(sfondo.groups(), (.299, .587, .114))) > 128
        self.tema = Tema(chiaro, WINDOWS or os.environ.get("COLORTERM") in ("truecolor", "24bit"))
        riga = re.search(r"\x1b\[(\d+);(\d+)R", dati)
        _, h = self.misure()
        prima = min(h, int(riga[1]) - (riga[2] == "1")) if riga else h
        self._stampa(f"\033[?2004h\033[?7l\033[{h};1H" + "\n" * prima)  # quello che c'era sale nella storia
        return re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[\d;?]*[cR]", "", dati)

    def giro(self):
        """Ascolta e disegna finche' non si esce."""
        resto, scade = self.apri(), 0
        self.ultimo_tasto = time.monotonic()
        try:
            while not self.finito:
                with self.lucchetto:
                    ora = time.monotonic()
                    self.sporco = self.sporco or self.misure() != self.misura
                    if self.sporco and ora >= self.disegnato + .04 or ora >= self.prossimo:
                        self.disegna()
                    fine = min(self.disegnato + .04 if self.sporco else self.prossimo, scade if resto else self.prossimo)
                dati = self.tastiera.leggi(max(0, fine - time.monotonic()))
                if not dati and not resto:
                    continue
                tasti, resto = eventi(resto + dati, not dati and time.monotonic() >= scade)
                scade = time.monotonic() + .05 if dati else scade
                if tasti:
                    with self.lucchetto:
                        for t in tasti:
                            self._premi(*t)
                        self.disegna()
        except (EOFError, OSError):  # la finestra e' stata chiusa
            pass
        finally:
            self.esci()
            self.chiudi()

    def chiudi(self):
        """Toglie il campo e rimette il terminale com'era. La conversazione resta."""
        if not self.aperto:
            return
        self.aperto = False
        with self.lucchetto:
            righe = self._righe(self.misura[0])[self.spinte:]
            riga = min(len(righe), max(0, self.misura[1] - 2)) + 2 if self.misura[1] else 1
            self._stampa(f"\033[0m\033[{riga};1H\033[J\033[?7h\033[?2004l\033[?25h\033]0;\007")
            try:
                self.tastiera.chiudi()
            except Exception:  # il terminale potrebbe non esserci piu'
                pass


def durata(secondi):
    secondi = int(secondi)
    return f"{secondi}s" if secondi < 60 else f"{secondi // 60} min {secondi % 60} s" if secondi < 3600 else f"{secondi // 3600} h {secondi % 3600 // 60} min"
