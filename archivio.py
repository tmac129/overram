"""Le conversazioni, i progetti e le impostazioni dell'app: un file JSON ciascuno nella cartella `conversazioni`.

Ci arriva solo chi ha la chiave dell'app (vedi app.py): sono cose private, e la pagina la possono aprire anche gli altri utenti del computer.
"""
import contextlib, json, os, pathlib, re, threading, time, uuid

import documenti

TIPI = ("chat", "code", "progetto")
LIBERE = {"titolo": str, "fissata": bool, "progetto": (str, type(None)), "messaggi": list, "istruzioni": str, "file": list}  # quello che puo' scrivere la pagina
MASSIMO = 20_000_000  # byte in una richiesta: una conversazione lunga con i suoi allegati
DOCUMENTO = re.compile(r'"doc": "([0-9a-f]{32})"')  # come una conversazione nomina un documento lungo


class Archivio:
    def __init__(self, cartella):
        self.cartella, self.lucchetto, self.visti = pathlib.Path(cartella), threading.RLock(), {}

    def _file(self, id):
        if not isinstance(id, str) or not re.fullmatch(r"[0-9a-f]{32}|impostazioni", id):
            raise ValueError("Questa conversazione non esiste.")
        return self.cartella / f"{id}.json"

    def _documento(self, id):
        return self.cartella / "documenti" / self._file(id).name  # in una cartella loro: non sono conversazioni

    def leggi(self, id):
        try:
            return json.loads(self._file(id).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ValueError("Questa conversazione non c'è più.") from None
        except json.JSONDecodeError:
            raise ValueError("Il file di questa conversazione è rovinato: non riesco ad aprirlo.") from None

    @staticmethod
    def _scrivi(f, dati):
        f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        provvisorio = f.with_suffix(".parte")
        with os.fdopen(os.open(provvisorio, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as uscita:
            json.dump(dati, uscita, ensure_ascii=False)
        os.replace(provvisorio, f)

    def salva(self, id, tipo, tocca=True, **cose):
        """Crea o aggiorna: cambia solo le voci indicate, cosi' un nome dato mentre il modello scrive non si perde."""
        if tipo not in TIPI:
            raise ValueError("Richiesta non valida.")
        with self.lucchetto:
            id = id or uuid.uuid4().hex
            adesso = time.time()
            dati = self.leggi(id) if self._file(id).exists() else {"id": id, "tipo": tipo, "titolo": "Senza titolo", "creata": adesso, "cambiata": adesso, "fissata": False, "progetto": None}
            if dati["tipo"] != tipo:
                raise ValueError("Richiesta non valida.")
            if "titolo" in cose:
                cose["titolo"] = " ".join(cose["titolo"].split())[:120] or dati["titolo"]
            dati.update(cose)
            if tocca:
                dati["cambiata"] = adesso
            prima = self._nominati(self._file(id))
            self._scrivi(self._file(id), dati)
            self._butta(prima)
        return self._scheda(dati)

    def elimina(self, id):
        with self.lucchetto:
            prima = self._nominati(self._file(id))
            self._file(id).unlink(missing_ok=True)
            self._butta(prima)

    @staticmethod
    def _nominati(f):
        try:
            return set(DOCUMENTO.findall(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return set()

    def _butta(self, ids):
        """Cancella questi documenti, se nessuna conversazione e nessun progetto li nomina piu'."""
        if ids:
            usati = set().union(*map(self._nominati, self.cartella.glob("*.json")))
            for id in ids - usati:
                self._documento(id).unlink(missing_ok=True)

    def riordina(self):
        """All'apertura: toglie i documenti allegati e mai mandati. Quelli dell'ultimo giorno restano, possono essere in una domanda ancora da scrivere."""
        with self.lucchetto:
            self._butta({f.stem for f in self.cartella.glob("documenti/*.json") if time.time() - f.stat().st_mtime > 86400})

    def documento(self, nome, testo):
        id = uuid.uuid4().hex
        self._scrivi(self._documento(id), {"nome": nome, "testo": testo})
        return {"doc": id, "pagine": testo.count("\f") + 1 if "\f" in testo else 0}

    def _letti(self, ids):
        letti = []
        for id in dict.fromkeys(ids):
            try:
                d = json.loads(self._documento(id).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raise ValueError("Uno dei documenti di questa chat non c'è più: allegalo di nuovo.") from None
            letti.append((d["nome"], d["testo"]))
        return letti

    def brani(self, ids, domanda, prima="", posto=documenti.POSTO, altre=""):
        """I pezzi che servono per questa domanda. `pezzi`: quanti ne leggerebbe il modello per il documento intero, se la domanda lo riguarda tutto."""
        letti = self._letti(ids)
        trovati, come = documenti.cerca(domanda, letti, prima, max(1500, min(int(posto), documenti.POSTO)), altre)
        return {"brani": trovati, "come": come, "letto": round(100 * sum(len(b["testo"]) for b in trovati) / max(1, sum(len(t) for _, t in letti))),
                "pezzi": len(self.parti(ids)) if come == "sparsi" and documenti.TUTTO.search(domanda) else 0}

    def ovunque(self, parole, domanda, tranne=""):
        """I brani di tutte le altre chat e di tutti i documenti che riguardano la domanda. Niente se nessuna parola si trova."""
        # shortcut: rilegge e indicizza tutto a ogni domanda, da cambiare quando le chat passano le decine di MB
        with self.lucchetto:
            fonti = []
            for s, testi in self._tutte():
                if s["tipo"] == "chat" and s["id"] != tranne:
                    ruoli = [m["role"] for m in self.leggi(s["id"]).get("messaggi", []) if m.get("role") in ("user", "assistant") and (m.get("testo") or m.get("content"))]
                    testo = "\n".join(f"{'Tu' if r == 'user' else 'Risposta'}: {t}" for r, t in zip(ruoli, testi[-len(ruoli):])) if ruoli else ""
                    fonti.append((f"{s['titolo']}\n#chat/{s['id']}\n{time.strftime('%d/%m/%Y', time.localtime(s['cambiata']))}", testo))
            for f in self.cartella.glob("documenti/*.json"):
                with contextlib.suppress(OSError, ValueError, KeyError):
                    d = json.loads(f.read_text(encoding="utf-8"))
                    fonti.append((d["nome"], d["testo"]))
        trovati, come = documenti.cerca(domanda, fonti, altre=parole)
        for b in trovati:
            if "\n" in b["nome"]:
                b["nome"], b["link"], giorno = b["nome"].rsplit("\n", 2)
                b["dove"] = f"chat del {giorno}"
        return {"brani": [] if come == "sparsi" else trovati, "come": "ricordi"}

    def parti(self, ids):
        return [p for nome, testo in self._letti(ids) for p in documenti.parti(nome, testo)]

    @staticmethod
    def _scheda(d):
        return {k: d.get(k) for k in ("id", "tipo", "titolo", "creata", "cambiata", "fissata", "progetto", "cartella")}

    @staticmethod
    def _testi(d):
        return [t for t in (d.get("istruzioni"), *(m.get("testo") or m.get("content") for m in d.get("messaggi", []) if m.get("role") in ("user", "assistant")),
                            *(b.get("testo") for b in d.get("blocchi", []) if b["tipo"] in ("utente", "risposta"))) if isinstance(t, str) and t]

    def _tutte(self):
        """(scheda, testi) di ogni file. Rilegge solo quelli cambiati."""
        with self.lucchetto:
            trovati = {}
            for f in self.cartella.glob("*.json"):
                if f.stem == "impostazioni":
                    continue
                try:
                    segno = f.stat().st_mtime_ns
                    if self.visti.get(f.stem, (0,))[0] != segno:
                        d = self.leggi(f.stem)
                        self.visti[f.stem] = segno, self._scheda(d), self._testi(d)
                    trovati[f.stem] = self.visti[f.stem]
                except (OSError, ValueError, KeyError, AttributeError, TypeError):
                    continue  # un file rovinato non deve nascondere gli altri
            self.visti = trovati
            return sorted((v[1:] for v in trovati.values()), key=lambda v: -v[0]["cambiata"])

    def elenco(self):
        return [s for s, _ in self._tutte()]

    def cerca(self, testo):
        parole, trovate = testo.lower().split(), []
        for s, testi in self._tutte():
            tutto = "\n".join([s["titolo"], *testi])
            if all(p in tutto.lower() for p in parole):
                dove = max(0, tutto.lower().find(parole[0], len(s["titolo"])) - 40) if parole else 0
                trovate.append({**s, "brano": " ".join(tutto[dove:dove + 160].split()) if dove else ""})
        return trovate[:40]

    def impostazioni(self, nuove=None):
        with self.lucchetto:
            try:
                dati = self.leggi("impostazioni")
            except ValueError:
                dati = {}
            if nuove is not None:
                dati.update({k: str(v)[:4000] for k, v in nuove.items() if k in ("nome", "istruzioni", "tema", "modo", "sforzo")})
                self._scrivi(self._file("impostazioni"), dati)
            return dati

    def esegui(self, d):
        """Le richieste della pagina."""
        fai, id = d.get("fai"), d.get("id")
        if fai == "elenco":
            return {"voci": self.elenco(), "impostazioni": self.impostazioni()}
        if fai == "apri":
            dati = self.leggi(id)
            return {k: v for k, v in dati.items() if dati["tipo"] != "code" or k not in ("messaggi", "blocchi")}
        if fai == "salva":
            cose = {k: d[k] for k in LIBERE if k in d}
            if d.get("tipo") == "code" and "messaggi" in cose or not all(isinstance(v, LIBERE[k]) for k, v in cose.items()):
                raise ValueError("Richiesta non valida.")
            return self.salva(id, d.get("tipo"), d.get("tocca") is not False, **cose)
        if fai == "elimina":
            self.elimina(id)
            return {"ok": True}
        if fai == "documento":
            return self.documento(str(d["nome"])[:200], str(d["testo"]))
        if fai == "brani":
            return self.brani(d["documenti"], str(d["domanda"]), str(d.get("prima") or ""), d.get("posto") or documenti.POSTO)
        if fai == "cerca":
            return {"voci": self.cerca(str(d.get("testo", "")))}
        if fai == "impostazioni":
            return self.impostazioni(d["valori"])
        raise ValueError("Richiesta non valida.")
