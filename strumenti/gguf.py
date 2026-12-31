"""Legge da internet solo l'inizio di un file GGUF: basta per sapere com'e' fatto il modello senza scaricarlo."""
import functools, pathlib, struct, urllib.request

HF = "https://huggingface.co"
CHI = {"User-Agent": "Mozilla/5.0"}  # un nome generico: non serve dire chi sta chiedendo
NUMERI = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}


class Lontano:
    """Un file su internet letto a pezzi, dall'inizio."""

    def __init__(self, indirizzo, passo=2**21):
        self.indirizzo, self.passo, self.dati, self.qui = indirizzo, passo, b"", 0

    def leggi(self, n):
        while len(self.dati) < self.qui + n:
            da = len(self.dati)
            r = urllib.request.Request(self.indirizzo, headers={"Range": f"bytes={da}-{da + max(self.passo, n) - 1}", **CHI})
            with urllib.request.urlopen(r, timeout=60) as x:
                if x.status != 206:
                    raise OSError("il server non sa mandare solo un pezzo del file")
                nuovi = x.read()
            if not nuovi:
                raise OSError("il file finisce prima del previsto")
            self.dati += nuovi
            self.passo = min(self.passo * 2, 2**24)
        self.qui += n
        return self.dati[self.qui - n:self.qui]

    def numero(self, tipo):
        return struct.unpack("<" + tipo, self.leggi(struct.calcsize(tipo)))[0]

    def testo(self):
        return self.leggi(self.numero("Q")).decode("utf-8", "replace")

    def valore(self, tipo):
        if tipo == 8:
            return self.testo()
        if tipo == 9:
            sotto, n = self.numero("I"), self.numero("Q")
            if sotto in NUMERI:
                dati = self.leggi(n * struct.calcsize(NUMERI[sotto]))
                return struct.unpack(f"<{n}{NUMERI[sotto]}", dati)
            return [self.valore(sotto) for _ in range(n)]
        return self.numero(NUMERI[tipo])


@functools.lru_cache(None)
def intestazione(repo, revisione, percorso, byte):
    """(dati del modello, {nome del tensore: byte}, quanti byte occupa l'intestazione)"""
    f = Lontano(f"{HF}/{repo}/resolve/{revisione}/{percorso}")
    if f.leggi(4) != b"GGUF":
        raise ValueError(f"{percorso} non e' un file GGUF")
    f.numero("I")
    quanti, voci = f.numero("Q"), f.numero("Q")
    dati = {}
    for _ in range(voci):
        chiave = f.testo()
        dati[chiave] = f.valore(f.numero("I"))
    tensori = []
    for _ in range(quanti):
        nome = f.testo()
        for _ in range(f.numero("I")):
            f.numero("Q")
        f.numero("I")
        tensori.append((f.numero("Q"), nome))
    passo = dati.get("general.alignment", 32)
    inizio = (f.qui + passo - 1) // passo * passo
    tensori.sort()
    fine = [o for o, _ in tensori[1:]] + [byte - inizio]
    return dati, {nome: b - a for (a, nome), b in zip(tensori, fine)}, inizio
