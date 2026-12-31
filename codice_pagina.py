"""OverRam Code dentro l'app: lo stesso programma del terminale, con la pagina al posto dello schermo.

Si accende solo con `app.py --app`. Chi chiama deve avere la chiave che l'app ha creato all'avvio: da qui si danno i permessi ai comandi.
"""
import contextlib, io, json, pathlib, re, threading, uuid

import app
import overram_code as code
from lingua import tr
from schermo import Schermo, pulito

ALLEGATO = re.compile(r'\n*<file name="([^"\n]*)">\n.*?\n</file>', re.S)  # come li scrive la pagina in fondo alla richiesta
ATTESA = 20  # secondi: quanto resta aperta una domanda della pagina se non succede nulla
AIUTO = (code.SPIEGAZIONE[0], "Prima di cambiare un file o lanciare un comando chiedo sempre. Con «Modifica i file da solo» le modifiche partono da sole; per i comandi chiedo comunque.", code.SPIEGAZIONE[2])


class SchermoPagina(Schermo):
    """Tiene la conversazione come dati. La pagina chiede solo quello che e' cambiato dopo l'ultima versione che ha visto."""

    def __init__(self):
        self.versione, self.giro, self.domande = 0, 0, 0
        super().__init__(io.StringIO())

    def sveglia(self):
        with self.cambiato:
            self.versione += 1
            self.cambiato.notify_all()

    def _stampa(self, testo):
        pass

    tr = staticmethod(lambda testo: testo)  # qui resta in italiano: le lingue le sa la pagina

    def blocco(self, tipo, **dati):
        with self.lucchetto:
            self.blocchi.append(b := {"id": len(self.blocchi), "tipo": tipo})
            self.cambia(b, **dati)
        return b

    def cambia(self, b, **dati):
        with self.lucchetto:
            b.update(dati, versione=self.versione + 1)
            self.sveglia()

    def aggiorna(self, blocco):
        self.sveglia()

    def testata(self, righe):
        """Progetto e modello la pagina li mostra sempre: vedi Codice.stato."""

    def nota(self, testo, colore="tenue", davanti="", attaccato=False):
        return self.blocco("nota", testo=pulito(testo), colore=colore)

    def avviso_iniziale(self, testo, colore="tenue"):
        if colore != "tenue":
            self.nota(testo, colore)

    def utente(self, testo):
        if testo.lower() not in (*code.COMANDI, *code.ALTRI_NOMI):  # dei comandi basta vedere l'effetto
            self.blocco("utente", testo=pulito(ALLEGATO.sub("", testo)).strip(), file=ALLEGATO.findall(testo))

    def risposta(self):
        b = self.blocco("risposta", testo="")
        return type("Risposta", (), {"scrivi": staticmethod(lambda testo, arriva=True: self.cambia(b, testo=pulito(testo).strip("\n")))})

    def azione(self, nome, oggetto):
        b = self.blocco("azione", nome=nome, oggetto=pulito(oggetto), bene=None, testo="", corpo=None)

        def esito(testo, bene=True, corpo=None):
            self.cambia(b, bene=bene, testo=pulito(testo), corpo=corpo or b["corpo"])
        return type("Azione", (), {"esito": staticmethod(esito)})

    def righe_differenze(self, righe, altre=0):
        return {"righe": righe, "altre": altre}

    def righe_uscita(self, testo):
        return {"uscita": pulito(testo)} if testo else None

    def ricomincia(self):
        with self.lucchetto:
            self.blocchi, self.giro = [], self.giro + 1
            self.sveglia()

    def scegli(self, titolo, domanda, voci, **altro):
        self.domande += 1  # chi risponde dice a quale domanda: un doppio clic non deve approvare anche quella dopo
        return super().scegli(titolo, domanda, [v.replace(" (shift+tab)", "") for v in voci], **altro)


class ProgrammaPagina(code.Programma):
    id = None  # la sessione nell'archivio: nasce con la prima richiesta

    def inizia(self, cartella=None):
        self.id = None
        super().inizia(cartella)

    def richiesta(self, testo):
        """Anche le scelte fatte nella pagina passano dalla coda: cosi' le esegue sempre questo filo, mai a meta' di un lavoro."""
        nome, _, cosa = testo.partition(" ")
        if nome == "/riprendi":
            return self.riprendi(cosa)
        if nome == "/progetto":
            return self.inizia()
        if nome == "/usa":
            m = next((m for m in self.pronti() if m["id"] == cosa), None)
            if m and m["id"] != self.in_uso["id"]:
                self.usa(m)
            return m and threading.Thread(target=Codice.scalda, args=(self,), daemon=True).start()
        if not self.id:
            self.id = uuid.uuid4().hex
            self.archivia(titolo=ALLEGATO.sub("", testo).strip()[:80] or "File allegati")
        super().richiesta(testo)
        self.archivia()

    def archivia(self, **altro):
        c = self.sessione.progetto.cartella
        with self.schermo.lucchetto:
            blocchi = json.loads(json.dumps(self.schermo.blocchi))
        try:
            app.conversazioni.salva(self.id, "code", cartella=str(c) if c.exists() else None, blocchi=blocchi, messaggi=self.sessione.messaggi, **altro)
        except (OSError, ValueError) as e:
            self.dice(f"Non riesco a salvare questa sessione: {e}", "ambra")

    def riprendi(self, id):
        """Riapre una sessione. I permessi dati allora non valgono piu', e le sue modifiche non si possono piu' annullare da qui."""
        try:
            d = app.conversazioni.leggi(id)
            if d["tipo"] != "code":
                raise ValueError("Questa non è una sessione di Code.")
            cartella = pathlib.Path(d["cartella"]) if d.get("cartella") else None
            if cartella and not cartella.is_dir():
                raise ValueError(f"La cartella {code.breve(cartella)} non c'è più: è stata spostata o cancellata.")
            if cartella and (motivo := code.vietata(cartella)):
                raise ValueError(motivo)
        except ValueError as e:
            return self.dice(str(e), "rosso")
        s = self.schermo
        with s.cambiato:
            self.inizia(cartella)
            self.id, s.libere, s.esempio = id, False, ""
            self.sessione.messaggi += d.get("messaggi", [])[1:]  # le istruzioni iniziali sono quelle di adesso
            s.blocchi = [{**b, "versione": s.versione + 1} for b in d.get("blocchi", [])]
            s.memoria = min(100, self.sessione.peso() * 100 // self.sessione.contesto)
            s.sveglia()

    def sforzo(self):
        return app.conversazioni.impostazioni().get("sforzo") or "medio"

    def libera(self):
        if app.codice_attivo():
            raise RuntimeError("OverRam Code è già aperto nel terminale e sta usando la memoria. Chiudilo scrivendo /esci nella sua finestra, poi riprova.")
        if not app.llama.spegni_se_fermo():
            raise RuntimeError("La chat sta ancora rispondendo: aspetta che finisca, poi riprova.")

    def aiuto(self):
        self.schermo.risposta().scrivi("\n\n".join([*map(tr, AIUTO), "\n".join(f"- `{c}` {tr(code.COMANDI[c])}" for c in ("/annulla", "/nuova", "/progetti", "/modello"))]))


class Codice:
    def __init__(self, chiave):
        self.chiave, self.lucchetto, self.programma, self.filo = chiave, threading.Lock(), None, None

    def apri(self):
        """Nasce alla prima visita: senza un modello scaricato da' un errore, e la volta dopo ci riprova."""
        with self.lucchetto:
            if not self.programma:
                p = ProgrammaPagina(SchermoPagina())
                p.motore.riposa(code.RIPOSO)
                self.filo = threading.Thread(target=p.lavora, daemon=True)
                self.filo.start()
                self.programma = p
            return self.programma

    def acceso(self):
        return bool(self.programma) and not self.programma.motore.spento()

    def spegni_se_fermo(self):
        return not self.programma or self.programma.motore.spegni_se_fermo()

    def chiudi(self):
        if p := self.programma:
            p.schermo.esci()
            p.motore.interrompi()
            self.filo.join(5)  # se c'era un comando in corso, il tempo di spegnerlo
            p.motore.chiudi()

    @staticmethod
    def scalda(p):
        """Mentre l'utente scrive accende il modello e gli fa leggere la conversazione. Se la richiesta arriva prima, aspetta l'accensione e la usa."""
        m = p.motore
        if not m.spento() or m.risposte or m.avvio:
            return
        m.avvio, m.guasto, m.voluto = True, "", False
        try:
            p.libera()
            m.tocca()
            m.accendi()
            if not m.risposte:
                messaggi = [*p.sessione.messaggi, {"role": "user", "content": "."}]
                with contextlib.closing(m.chiedi("pesante", messaggi, 1, pensa=True, strumenti=code.STRUMENTI, sforzo=p.sforzo(), conta=False)) as pezzi:
                    next(pezzi, None)
                m.tocca()
        except (RuntimeError, OSError, ValueError) as e:
            m.guasto = "" if m.voluto else str(e)
        finally:
            m.avvio = False

    def esegui(self, d):
        try:
            p = self.apri()
        except RuntimeError as e:
            raise ValueError(str(e)) from e
        s, fai = p.schermo, d.get("fai")
        if fai == "segui":
            return self.stato(p, d["visto"])
        if fai == "scalda":
            threading.Thread(target=self.scalda, args=(p,), daemon=True).start()
            return {"ok": True}
        with s.cambiato:
            if fai == "scrivi":
                self.scrivi(s, d["testo"].strip())
            elif fai == "scegli":
                if s.dialogo and d["domanda"] == s.domande and (d["scelta"] is None or d["scelta"] in range(len(s.dialogo.voci))):
                    s.dialogo.scelta, s.dialogo.fatto = d["scelta"], True
                    s.cambiato.notify_all()
            elif fai == "ferma":
                if s.dialogo:
                    s.dialogo.fatto = True  # senza scelta vale come un no
                    s.cambiato.notify_all()
                elif s.lavoro:
                    s._ferma()
            elif fai == "scelte":
                return {"cartelle": [{"percorso": str(c), "nome": c.name, "breve": code.breve(c)} for c in p.noti()[:30]],
                        "modelli": [{"id": m["id"], "nome": m["nome"], "piccolo": code.consigli.piccolo(m)} for m in p.pronti()], "in_uso": p.in_uso["id"]}
            elif fai == "libere":
                s.libere = d["valore"] is True
                s.sveglia()
            else:
                raise ValueError("Richiesta non valida.")
        return {"ok": True}

    @staticmethod
    def scrivi(s, testo):
        if s.lavoro or s.dialogo or s.coda:
            raise ValueError("Sto ancora lavorando: aspetta che finisca, oppure fermami.")
        if testo.lower() in s.subito:
            s.nota("Questo comando serve solo nel terminale.")
        elif testo:
            s.coda.append(testo)
            s.cambiato.notify_all()

    @staticmethod
    def stato(p, visto):
        s = p.schermo
        with s.cambiato:
            s.cambiato.wait_for(lambda: s.versione > visto or s.finito, ATTESA)
            c, d, l = p.sessione.progetto.cartella, s.dialogo, s.lavoro
            return {"versione": s.versione, "giro": s.giro, "blocchi": [b for b in s.blocchi if b["versione"] > visto],
                    "lavoro": l and {"testo": l.testo, "token": l.token, "secondi": int(s.tempo())},
                    "domanda": d and {"numero": s.domande, "titolo": d.titolo, "domanda": d.domanda, "voci": d.voci, "nota": d.nota, "partenza": d.n},
                    "id": p.id, "percorso": str(c) if c.exists() else None, "progetto": c.name if c.exists() else "Progetto nuovo", "cartella": code.breve(c if c.exists() else code.PROGETTI),
                    "modello": p.in_uso["nome"], "libere": s.libere, "memoria": s.memoria, "esempio": s.esempio}
