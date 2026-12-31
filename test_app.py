"""python3 test_app.py  (non serve internet, non accende i modelli)"""
import ast, contextlib, gc, hashlib, html.parser, http.server, io, json, os, pathlib, re, socket, subprocess, sys, tarfile, tempfile, threading, time, unittest, zipfile, unittest.mock as mock
import urllib.error, urllib.request

import app, finestra, lingua, utilizzo
import archivio
import consigli, conti, documenti
from consigli import CATALOGO, PER_ID, consiglia, dimensione

GiB = 2**30
os.environ["LC_ALL"] = "it_IT.UTF-8"  # le prove leggono i testi in italiano, qualunque lingua sia scelta qui
lingua.SCELTA = pathlib.Path("/non-esiste")


def pc(ram, disco, gpu="nessuna", vram=0, hdd=False):
    return {"ram": ram * GiB, "disco": disco * 1e9, "gpu": gpu, "vram": vram * GiB, "hdd": hdd}


TAGLI = (8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128, 192, 256, 384, 512)
SCHEDE = [("nessuna", 0)] + [("dedicata", v) for v in (2, 4, 6, 8, 10, 12, 16, 24, 32, 48, 96)] + [("apple", None), ("condivisa", None)]
POSTO = {m["id"]: i for i, m in enumerate(CATALOGO)}  # dal migliore al piu' piccolo


def memoria_grafica(ram, gpu, vram):
    return vram if vram is not None else consigli.per_la_grafica(ram * GiB) / GiB


class Consigli(unittest.TestCase):
    def test_ogni_pc_rispetta_disco_e_memoria(self):
        for ram in (4, 7, 7.5, *TAGLI):
            for disco in (3, 12, 25, 40, 100, 400, 2000):
                for gpu, v in SCHEDE:
                    for hdd in (False, True):
                        s = pc(ram, disco, gpu, memoria_grafica(ram, gpu, v), hdd)
                        c = consiglia(s)
                        if not c["ok"]:
                            continue
                        with self.subTest(s=s, c=c):
                            p, w = (PER_ID[c["ruoli"][r]] for r in ("pesante", "scrittore"))
                            self.assertGreater(dimensione(p), dimensione(w))
                            if "veloce" in c["ruoli"]:
                                self.assertGreater(dimensione(w), dimensione(PER_ID[c["ruoli"]["veloce"]]))
                            self.assertLessEqual(c["da_scaricare"] + consigli.MARGINE_DISCO, s["disco"])
                            self.assertEqual(c["memoria"]["scheda"] is None, gpu != "dedicata")
                            for parte in filter(None, c["memoria"].values()):
                                self.assertLessEqual(sum(b for k, b in parte.items() if k != "totale"), parte["totale"] + 10)
                                self.assertTrue(all(b >= 0 for b in parte.values()))
                            if hdd or p.get("intero"):
                                self.assertEqual(c["piano"]["lettura"], 0)

    def test_da_8_a_512_c_e_sempre_una_squadra(self):
        """Anche con la RAM che il sistema vede davvero, un po' meno di quella scritta sulla scatola. E piu' RAM non peggiora mai il pesante."""
        for gpu, v in SCHEDE:
            for vista in (.875, .97, 1):
                prima = len(CATALOGO)
                for ram in TAGLI:
                    c = consiglia(pc(ram * vista, 4000, gpu, memoria_grafica(ram, gpu, v)))
                    with self.subTest(gpu=gpu, vram=v, ram=ram * vista):
                        self.assertTrue(c["ok"])
                        self.assertLessEqual(POSTO[c["ruoli"]["pesante"]], prima)
                        self.assertEqual("veloce" in c["ruoli"], ram >= 24)
                        prima = POSTO[c["ruoli"]["pesante"]]

    def test_le_ram_grandi_vengono_usate(self):
        migliori = {ram: consiglia(pc(ram, 4000, "apple", ram * .75))["ruoli"]["pesante"] for ram in (24, 64, 192, 512)}
        self.assertEqual(migliori, {24: "qwen4-35b-a3b-ud-q4_k_xl", 64: "qwen3.8-flash-next-gsq-rco-iq3_s", 192: "deepseek-v4.1-flash-1214-ud-iq2_xxs", 512: "deepseek-v4.1-flash-1214-ud-q4_k_xl"})
        # un modello tutto d'un pezzo solo se sta intero in una scheda dedicata: altrove sarebbe lento
        c = consiglia(pc(64, 4000, "dedicata", 24))
        self.assertEqual((c["ruoli"]["pesante"], c["piano"]["modo"]), ("muse-glimmer-1.5-30b-ud-q4_k_xl", "gpu"))
        for ram in TAGLI:
            for gpu, v in SCHEDE:
                m = PER_ID[consiglia(pc(ram, 4000, gpu, memoria_grafica(ram, gpu, v)))["ruoli"]["pesante"]]
                self.assertTrue(m["esperti"] or gpu == "dedicata" or m["consiglia"] == "ripiego", (ram, gpu, v, m["id"]))

    def test_non_si_consigliano_modelli_lenti(self):
        for ram in TAGLI:
            for gpu, v in SCHEDE:
                c = consiglia(pc(ram, 4000, gpu, memoria_grafica(ram, gpu, v)))
                self.assertGreaterEqual(c["velocita"], consigli.LENTO, (ram, gpu, v))
        senza_scheda = pc(192, 4000)
        self.assertLess(consigli.esamina(PER_ID["glm-5.3-flash-ud-q4_k_xl"], senza_scheda)["velocita"], consigli.LENTO)  # si puo' scegliere, ma e' lento
        self.assertEqual(PER_ID[consiglia(senza_scheda)["ruoli"]["pesante"]]["nome"], "Qwen4 35B, qualità piena")
        # sui Mac conta il tipo di chip, quando si conosce
        muse, mac = PER_ID["muse-glimmer-1.5-30b-ud-q4_k_xl"], pc(64, 4000, "apple", 48)
        stime = [consigli.esamina(muse, {**mac, "nomi": {"processore": f"Apple M4{tipo}"}})["velocita"] for tipo in ("", " Pro", " Max")]
        self.assertEqual(stime, sorted(stime))
        self.assertLess(stime[0], consigli.LENTO)

    def test_scheda_piccola_e_tanta_ram(self):
        """Il PC da gioco piu' comune: il pesante usa la scheda, l'aiutante sta nella RAM."""
        s = pc(32, 4000, "dedicata", 8)
        c = consiglia(s)
        self.assertEqual((c["piano"]["modo"], c["piano"]["insieme"], c["piano"]["leggeri_su_scheda"]), ("cache", True, False))
        self.assertIn("scrittore", c["memoria"]["ram"])
        self.assertNotIn("scrittore", c["memoria"]["scheda"])
        with mock.patch.object(app, "presente", lambda m: True), mock.patch.object(app, "trova", lambda m, f: app.MODELLI / f["percorso"].split("/")[-1]):
            ini = app.impostazioni(c["ruoli"], c["piano"], s)
        self.assertIn("gpu-layers = 0", ini.split("[scrittore]")[1].split("[")[0])
        self.assertIn("gpu-layers = 99", ini.split("[pesante]")[1].split("[")[0])

    def test_la_tabella_del_readme_e_vera(self):
        testo = (app.QUI / "README.md").read_text(encoding="utf-8")
        righe = re.findall(r"^\| (\d+) GB \| (.+?) \| (.+?) \| (.+?) \|$", testo, re.M)
        self.assertGreater(len(righe), 10)
        for ram, *attesi in righe:
            for (gpu, v), atteso in zip((("apple", None), ("nessuna", 0), ("dedicata", 8)), attesi):
                c = consiglia(pc(int(ram), 4000, gpu, memoria_grafica(int(ram), gpu, v)))
                self.assertEqual(PER_ID[c["ruoli"]["pesante"]]["nome"], atteso, (ram, gpu))
            for v in (16, 24, 48):
                c = consiglia(pc(int(ram), 4000, "dedicata", v))
                self.assertEqual(consigli.famiglia(PER_ID[c["ruoli"]["pesante"]]), "Muse Glimmer 1.5 30B")
        self.assertIn(f"{len({consigli.famiglia(m) for m in CATALOGO})} modelli in {len(CATALOGO)} versioni", testo)

    def test_poco_disco(self):
        """Un aiutante grosso non deve togliere il posto al pesante: con 30 GB liberi un PC da 16 GB riceveva un modello peggiore di uno da 12."""
        self.assertEqual(PER_ID[consiglia(pc(16, 25, "apple", 11.84))["ruoli"]["pesante"]]["nome"], "Qwen3.5 9B")
        for gpu, v in SCHEDE:
            for disco in (12, 20, 25, 30, 40, 60):
                prima = len(CATALOGO)
                for ram in TAGLI:
                    s = pc(ram, disco, gpu, memoria_grafica(ram, gpu, v))
                    c = consiglia(s)
                    with self.subTest(gpu=gpu, vram=v, ram=ram, disco=disco):
                        self.assertLessEqual(POSTO[c["ruoli"]["pesante"]], prima)
                        prima = POSTO[c["ruoli"]["pesante"]]
                        scaricati = c["ruoli"].values()
                        dopo = consiglia({**s, "disco": s["disco"] - c["da_scaricare"]}, lambda m: 0 if m["id"] in scaricati else dimensione(m))
                        self.assertEqual(dopo["ruoli"], c["ruoli"])  # a download finito OverRam non cambia idea
                        if meglio := consigli.con_piu_disco(c, s):  # chi libera lo spazio che gli chiediamo riceve davvero quel modello
                            self.assertGreater(meglio["servono"], s["disco"])
                            self.assertEqual(consigli.famiglia(PER_ID[consiglia({**s, "disco": meglio["servono"]})["ruoli"]["pesante"]]), meglio["nome"])
                        else:
                            self.assertEqual(consigli.famiglia(PER_ID[consiglia({**s, "disco": 1e18})["ruoli"]["pesante"]]), consigli.famiglia(PER_ID[c["ruoli"]["pesante"]]))

    def test_chi_ricorda_tanto_chiede_piu_memoria(self):
        qwen, devstral = PER_ID["qwen4-35b-a3b-ud-iq2_xxs"], next(m for m in CATALOGO if m["nome"] == "Devstral Small 2")
        self.assertEqual(consigli.lavoro(qwen), consigli.LAVORO_PESANTE)
        self.assertGreater(consigli.lavoro(devstral), 2 * consigli.LAVORO_PESANTE)
        self.assertGreater(consigli.lavoro(devstral, contesto=32768), consigli.lavoro(devstral))

    def test_la_memoria_di_lavoro_e_quella_misurata(self):
        """GB chiesti davvero da llama.cpp b13368, letti nel suo registro. Prima se ne prevedevano 0,9 per tutti: con GLM una scheda da 16 GB si riempiva."""
        for i, modo, veri in (("qwen4-35b-a3b-ud-iq2_xxs", "cache", .98), ("qwen4-35b-a3b-ud-q4_k_xl", "cache", .98), ("qwen3.8-flash-next-gsq-rco-iq3_s", "cache", 1.52),
                              ("glm-5.3-flash-ud-iq2_xxs", "cache", 2.38), ("glm-5.3-flash-ud-q4_k_xl", "cache", 3.07), ("glm-5.3-flash-ud-q4_k_xl", "gpu", .78),
                              ("deepseek-v4.1-flash-1214-ud-iq1_s", "cache", 2.3), ("deepseek-v4.1-flash-1214-ud-q4_k_xl", "cache", 3.56), ("muse-glimmer-1.5-30b-gsq-rco-iq3_xxs", "gpu", .46),
                              ("gemma-4-31b-it-qat-ud-q4_k_xl", "gpu", 2.49)):
            self.assertTrue(-.05 < consigli.lavoro(PER_ID[i], modo=modo) / 1e9 - veri < 1.3, (i, modo, consigli.lavoro(PER_ID[i], modo=modo) / 1e9, veri))

    def test_le_versioni_quasi_intere_non_rallentano_tutto(self):
        """Con 36 GB e una scheda da 6 si passava dalla qualita' alta a quella molto alta, tre volte piu' lenta."""
        for vram in (4, 6, 8, 12, 16):
            for ram in (24, 32, 36, 48, 64, 96, 128):
                c = consiglia(pc(ram, 2000, "dedicata", vram))
                m = PER_ID[c["ruoli"]["pesante"]]
                if m.get("intero"):
                    alta = next(x for x in CATALOGO if consigli.famiglia(x) == consigli.famiglia(m) and not x.get("intero"))
                    self.assertLessEqual(consiglia(pc(ram, 2000, "dedicata", vram), solo=alta)["velocita"], 1.6 * c["velocita"], (vram, ram, m["id"]))

    def test_casi_noti(self):
        mac = pc(16, 20, "apple", 11.84)
        gia = {"qwen4-35b-a3b-ud-iq2_xxs", "qwen3.5-4b-q4_k_m"}
        c = consiglia(mac, lambda m: 0 if m["id"] in gia else dimensione(m))
        self.assertEqual(c["ruoli"], {"pesante": "qwen4-35b-a3b-ud-iq2_xxs", "scrittore": "qwen3.5-4b-q4_k_m"})
        self.assertEqual(c["da_scaricare"], 0)
        self.assertTrue(c["piano"]["insieme"])
        self.assertEqual(consiglia(pc(8, 200, "apple", 5.3))["piano"]["insieme"], False)
        self.assertEqual(consiglia(pc(16, 5))["motivo"], "disco")
        self.assertEqual([consiglia(pc(ram, 500)).get("motivo") for ram in (4, 5.5, 5.8)], ["memoria", "memoria", None])  # la pagina dice "almeno 6 GB"

    def test_catalogo(self):
        nomi = {}
        self.assertEqual((len(PER_ID), len({m["nome"] for m in CATALOGO})), (len(CATALOGO), len(CATALOGO)))
        for m in CATALOGO:
            with self.subTest(m=m["id"]):
                self.assertRegex(m["revisione"], r"^[0-9a-f]{40}$")
                for f in m["file"]:
                    self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")
                    self.assertEqual(nomi.setdefault(f["percorso"].split("/")[-1], f["sha256"]), f["sha256"])  # finiscono tutti nella stessa cartella
                self.assertTrue(all(m[k] for k in ("nome", "di", "per", "licenza", "repo", "resto", "per_parola", "per_token")))
                self.assertIn(m.get("consiglia"), (None, "sempre", "scheda", "ripiego"))
                self.assertTrue(.9 * dimensione(m) < m["esperti"] + m["engram"] + m["resto"] <= dimensione(m))
                self.assertTrue(0 <= m["quota_attiva"] < .2 and bool(m["quota_attiva"]) == bool(m["esperti"]))
                self.assertLessEqual(m["per_parola"], 2 * (m["resto"] + m["esperti"]))
        self.assertEqual([consigli.famiglia(PER_ID[i]) for i in consigli.PICCOLI], ["Qwen3.5 9B", "Qwen3.5 4B", "Qwen3.5 2B", "Qwen3.5 0.8B"])


class Download(unittest.TestCase):
    def setUp(self):
        self.dati = bytes(range(256)) * 20000
        dati, self.richieste = self.dati, richieste = self.dati, []

        class Finto(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                da = int(self.headers["Range"].split("=")[1].strip("-"))
                richieste.append(da)
                self.send_response(206)
                self.send_header("Content-Length", str(len(dati) - da))
                self.end_headers()
                self.wfile.write(dati[da:9000] if da < 9000 else dati[da:])  # la prima volta la connessione cade a meta'

            def log_message(self, *_):
                pass
        self.server = http.server.HTTPServer(("127.0.0.1", 0), Finto)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.cartella = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.cartella.name)
        for x in (mock.patch.object(app, "ATTESA", .01), mock.patch.object(app, "MODELLI", self.dir), mock.patch.object(app, "HF", f"http://127.0.0.1:{self.server.server_port}")):
            x.start()
            self.addCleanup(x.stop)
        self.addCleanup(self.cartella.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def scarica(self, sha):
        m = {"id": "finto", "nome": "Finto", "repo": "a/b", "revisione": "0" * 40, "file": [{"percorso": "x/finto.gguf", "byte": len(self.dati), "sha256": sha}]}
        with mock.patch.dict(app.PER_ID, finto=m):
            s = app.Scarico()
            s.avvia(["finto"])
            while s.stato["attivo"]:
                time.sleep(.01)
        return s.stato

    def test_l_aggiunta_per_le_foto_prende_il_nome_del_modello(self):
        """Su Hugging Face si chiama mmproj-BF16.gguf per tutti: due modelli non devono pestarsi i piedi."""
        f = {"percorso": "mmproj-BF16.gguf", "nome": "finto-mmproj-BF16.gguf", "byte": len(self.dati), "sha256": hashlib.sha256(self.dati).hexdigest()}
        m = {"id": "finto", "nome": "Finto", "repo": "a/b", "revisione": "0" * 40, "file": [], "occhi": f}
        with mock.patch.dict(app.PER_ID, finto=m), mock.patch.object(app, "squadra", lambda: ({"scrittore": "finto"}, None)):
            s = app.Scarico()
            s.avvia_occhi()
            while s.stato["attivo"]:
                time.sleep(.01)
            self.assertIsNone(s.stato["errore"])
            self.assertEqual(app.trova(m, f), self.dir / "finto-mmproj-BF16.gguf")
            self.assertIn(self.dir / "finto-mmproj-BF16.gguf", app.rimovibili(m))

    def test_riprende_e_controlla(self):
        (self.dir / "finto.gguf.parte").write_bytes(self.dati[:1000])
        s = self.scarica(hashlib.sha256(self.dati).hexdigest())
        self.assertIsNone(s["errore"])
        self.assertEqual(self.richieste, [1000, 9000])
        self.assertEqual((self.dir / "finto.gguf").read_bytes(), self.dati)
        self.assertEqual(s["fatti"], s["totale"])

    def test_file_rovinato(self):
        s = self.scarica("0" * 64)
        self.assertIn("rovinato", s["errore"])
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_uno_alla_volta(self):
        s = app.Scarico()
        s.stato["attivo"] = True
        with self.assertRaisesRegex(ValueError, "in corso"):
            s.avvia([])

    def test_rete_assente(self):
        with mock.patch.object(app, "HF", "http://127.0.0.1:1"):
            s = self.scarica("0" * 64)
        self.assertIn("La connessione a internet manca", s["errore"])
        self.assertIn("Riprova", s["errore"])
        E = app.urllib.error
        for errore, atteso in ((E.URLError(app.ssl.SSLCertVerificationError(1, "x")), "data e ora"), (E.HTTPError("http://x", 503, "x", {}, None), "errore (503)"), (app.socket.timeout("x"), "internet"),
                               (http.client.IncompleteRead(b""), "internet"), (OSError(app.errno.ENOSPC, "x"), "disco è pieno"), (PermissionError(app.errno.EACCES, "x"), "Download interrotto")):
            self.assertIn(atteso, app.spiega_guasto(errore))

    def test_certificati_di_windows(self):
        """Il primo tentativo fallisce, si chiede a Windows di procurarsi il certificato e il secondo va."""
        vero, chiamate = app.apri_qui, []

        def apri(*a, context, **k):
            if not chiamate:
                raise app.urllib.error.URLError(app.ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"))
            return vero(*a, **k)
        with mock.patch.object(app.sys, "platform", "win32"), mock.patch.object(app, "comando", lambda *c, **_: chiamate.append(c[0])), \
             mock.patch.object(app.urllib.request, "urlopen", apri), mock.patch.object(app, "certificati", lambda: None):
            self.assertIsNone(self.scarica(hashlib.sha256(self.dati).hexdigest())["errore"])
        self.assertEqual(chiamate, ["curl"])
        self.assertEqual((self.dir / "finto.gguf").read_bytes(), self.dati)

    def test_errore_imprevisto(self):
        with mock.patch.object(app.Scarico, "_uno", side_effect=RuntimeError("boh")), mock.patch.object(app.traceback, "print_exc"):
            self.assertIn("boh", self.scarica("0" * 64)["errore"])

    def motore(self, aiuto):
        """Un pacchetto finto, fatto come quello ufficiale: una cartella con dentro llama-server."""
        dati = io.BytesIO()
        with tarfile.open(fileobj=dati, mode="w:gz") as t:
            corpo = f"#!/bin/sh\necho '{aiuto}'\n".encode()
            x = tarfile.TarInfo("llama-b1/llama-server")
            x.size, x.mode = len(corpo), 0o755
            t.addfile(x, io.BytesIO(corpo))
        self.dati = dati.getvalue()
        archivio = self.dir / "m.tar.gz"
        archivio.write_bytes(self.dati)
        for x in (mock.patch.object(app, "CARTELLA_MOTORE", self.dir / "motore"), mock.patch.object(app.shutil, "which", lambda _: None), mock.patch.dict(app.motore.visti, clear=True)):
            x.start()
            self.addCleanup(x.stop)
        return archivio

    @unittest.skipIf(sys.platform == "win32", "il motore finto e' uno script sh")
    def test_installa_il_motore(self):
        for versione in ("1.2.0 (build 13368, commit 7b923e60a)", "1.2.0-dev (build 13368, commit 7b923e60a)", "14000 (7b923e60a)"):  # Homebrew, pacchetti ufficiali, forma vecchia
            app.installa_motore(self.motore(f"version: {versione} --moe-cache-mib --lazy-mode --models-preset"))
            self.assertTrue(app.motore()["adatto"], versione)
            self.assertIn("llama-b1", app.motore()["percorso"])

    @unittest.skipIf(sys.platform == "win32", "il motore finto e' uno script sh")
    def test_motore_che_non_parte(self):
        # uno vecchio aprirebbe i modelli nuovi scrivendo parole a caso
        for risposta in ("errore", "version: 1.1.0-dev (build 13000, commit abc) --moe-cache-mib --lazy-mode --models-preset", "version: 5620 (2bb04673) --moe-cache-mib --lazy-mode --models-preset"):
            with self.assertRaisesRegex(ValueError, "non parte"):
                app.installa_motore(self.motore(risposta))
            self.assertIsNone(app.motore()["percorso"])
        # un Linux essenziale: dire quale comando risolve, non "sistema troppo vecchio"
        for libreria, atteso in (("libgomp.so.1", "«sudo apt install libgomp1 libvulkan1»"), ("libssl.so.3", "libssl.so.3")):
            archivio = self.motore(f"llama-server: error while loading shared libraries: {libreria}: cannot open shared object file: No such file or directory")
            with mock.patch.object(app.sys, "platform", "linux"), mock.patch.object(app.shutil, "which", lambda n: "/usr/bin/apt" if n == "apt" else None), \
                 self.assertRaisesRegex(ValueError, atteso):
                app.installa_motore(archivio)


class Scelta(unittest.TestCase):
    """Scegliere, scaricare ed eliminare un modello, su un Mac finto da 16 GB e in cartelle provvisorie."""
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.dir = pathlib.Path(cartella.name)
        (self.dir / "modelli").mkdir()
        self.disco, self.scaricati = 200, []
        self.scarico = mock.Mock(stato={"attivo": False}, avvia=lambda ids, dopo: self.scaricati.append((list(ids), dopo)))
        for x in (mock.patch.object(app, "MODELLI", self.dir / "modelli"), mock.patch.object(app, "SQUADRA", self.dir / "squadra.json"), mock.patch.object(app, "scarico", self.scarico),
                  mock.patch.dict(app.os.environ, HF_HOME=str(self.dir / "hf")), mock.patch.object(app, "analisi", lambda: pc(16, self.disco, "apple", 11.84))):
            x.start()
            self.addCleanup(x.stop)

    def metti(self, i, cache=False):
        """File vuoti della dimensione giusta: non occupano spazio sul disco."""
        for f in PER_ID[i]["file"]:
            p = self.dir / "hf/hub" / ("models--" + PER_ID[i]["repo"].replace("/", "--")) / "snapshots/x" / f["percorso"] if cache else app.MODELLI / f["percorso"].split("/")[-1]
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "wb") as out:
                out.truncate(f["byte"])

    def salvato(self):
        return json.loads(app.SQUADRA.read_text())["pesante"]

    def test_la_scelta_resta(self):
        self.metti("qwen4-35b-a3b-ud-iq2_xxs"), self.metti("qwen3.5-4b-q4_k_m"), self.metti("qwen3.5-9b-q4_k_m")
        app.usa("qwen3.5-9b-q4_k_m")
        app.usa()  # quello che fa «Apri la chat»
        self.assertEqual((self.salvato(), app.squadra()[0]["pesante"], self.scaricati), ("qwen3.5-9b-q4_k_m", "qwen3.5-9b-q4_k_m", []))
        self.assertFalse(app.consiglio(app.analisi(), True)["consiglio"]["consigliata"])
        app.usa(consigliata=True)
        self.assertEqual(self.salvato(), "qwen4-35b-a3b-ud-iq2_xxs")

    def test_la_chat_funziona_mentre_si_scarica_un_altro_modello(self):
        self.metti("qwen4-35b-a3b-ud-iq2_xxs"), self.metti("qwen3.5-4b-q4_k_m")
        app.usa()
        app.usa("gemma-4-26b-a4b-it-qat-ud-q4_k_xl")
        self.assertEqual(self.salvato(), "qwen4-35b-a3b-ud-iq2_xxs")
        (ids, dopo), = self.scaricati
        self.assertIn("gemma-4-26b-a4b-it-qat-ud-q4_k_xl", ids)
        dopo()
        self.assertEqual(self.salvato(), "gemma-4-26b-a4b-it-qat-ud-q4_k_xl")

    def test_scelte_rifiutate(self):
        for i, errore in (("inventato", "catalogo"), ("glm-5.3-flash-q8_0", "pesante"), ("qwen3.5-0.8b-q4_k_m", "piccolo")):
            with self.assertRaisesRegex(ValueError, errore):
                app.usa(i)
        self.disco = 20  # lo spazio si controlla su tutti i file insieme, prima di cominciare
        with self.assertRaisesRegex(ValueError, "31 GB liberi|39 GB liberi"):
            app.usa("qwen4-35b-a3b-ud-q3_k_xl")
        self.assertEqual((self.scaricati, app.SQUADRA.exists()), ([], False))

    @mock.patch.object(app, "codice_attivo", lambda: False)  # potrebbe essere aperto davvero mentre girano i test
    def test_eliminare(self):
        self.metti("qwen4-35b-a3b-ud-iq2_xxs"), self.metti("qwen3.5-4b-q4_k_m", cache=True)
        altro = app.MODELLI / "mio.txt"
        altro.write_text("x")
        app.usa()
        app.rimuovi("qwen3.5-4b-q4_k_m")  # e' nella cache di Hugging Face: non si tocca
        self.assertTrue(app.presente(PER_ID["qwen3.5-4b-q4_k_m"]))
        for blocco in (mock.patch.dict(self.scarico.stato, attivo=True), mock.patch.object(app.llama, "risposte", 1)):
            with blocco, self.assertRaises(ValueError):
                app.rimuovi("qwen4-35b-a3b-ud-iq2_xxs")
        app.rimuovi("qwen4-35b-a3b-ud-iq2_xxs")
        self.assertEqual((list(app.MODELLI.iterdir()), app.SQUADRA.exists()), ([altro], False))

    def test_elenco(self):
        self.metti("qwen4-35b-a3b-ud-iq2_xxs")
        voci = {m["id"]: m for m in app.elenco()["modelli"]}
        self.assertEqual(len(voci), len(CATALOGO))
        self.assertEqual([i for i, m in voci.items() if m["consigliato"]], ["qwen4-35b-a3b-ud-iq2_xxs"])
        self.assertEqual(voci["qwen4-35b-a3b-ud-iq2_xxs"]["da_scaricare"], dimensione(PER_ID["qwen3.5-4b-q4_k_m"]))

    def test_ogni_modello_su_ogni_pc(self):
        for ram in TAGLI:
            for gpu, v in SCHEDE:
                s = pc(ram, 4000, gpu, memoria_grafica(ram, gpu, v))
                migliore = consiglia(s)["ruoli"]["pesante"]
                for m in CATALOGO:
                    c = consigli.esamina(m, s)
                    with self.subTest(ram=ram, gpu=gpu, vram=v, m=m["id"]):
                        if not c["ok"]:
                            self.assertIn(c["motivo"], ("memoria", "aiutante"))
                            self.assertNotEqual(m["id"], migliore)
                            continue
                        self.assertEqual(c["ruoli"]["pesante"], m["id"])
                        for parte in filter(None, c["memoria"].values()):
                            self.assertLessEqual(sum(b for k, b in parte.items() if k != "totale"), parte["totale"] + 10)


class Sistemi(unittest.TestCase):
    """Windows e Linux sono simulati: qui si controllano le decisioni del programma, non quei sistemi."""
    def test_schede(self):
        GB = 2**30
        for righe, atteso in {
            "  Vulkan0: NVIDIA GeForce RTX 4070 (12282 MiB, 11000 MiB free)": ("dedicata", 12282),
            "  Vulkan0: AMD Radeon RX 6700M (10240 MiB, 9000 MiB free)": ("dedicata", 10240),
            "  Vulkan0: AMD Radeon RX 7900 XTX (RADV NAVI31) (24560 MiB, 24000 MiB free)": ("dedicata", 24560),
            "  Vulkan0: Intel(R) Arc(TM) B580 Graphics (12216 MiB, 12000 MiB free)": ("dedicata", 12216),
            "  Vulkan0: Intel(R) Arc(TM) Pro B50 Graphics (16304 MiB, 16000 MiB free)": ("dedicata", 16304),
            "  Vulkan0: Intel(R) Arc(TM) 140V GPU (16GB) (16384 MiB, 16000 MiB free)": ("nessuna", 0),
            "  Vulkan0: Intel(R) UHD Graphics 770 (16000 MiB, 15000 MiB free)": ("nessuna", 0),
            "  Vulkan0: Intel(R) Iris(R) Xe Graphics (ADL GT2) (16000 MiB, 15000 MiB free)": ("nessuna", 0),
            "  Vulkan0: AMD Radeon(TM) Graphics (8000 MiB, 7000 MiB free)": ("nessuna", 0),
            "  Vulkan0: AMD Radeon 780M Graphics (RADV PHOENIX) (16000 MiB, 15000 MiB free)": ("nessuna", 0),
            "  Vulkan0: AMD Radeon(TM) 8060S Graphics (65536 MiB, 60000 MiB free)": ("condivisa", 65536),
            "  Vulkan0: Qualcomm(R) Adreno(TM) X1-85 GPU (16000 MiB, 15000 MiB free)": ("nessuna", 0),
            "  CUDA0: NVIDIA GeForce RTX 3090 (24576 MiB, 1 MiB free)\n  CUDA1: NVIDIA GeForce RTX 3090 (24576 MiB, 1 MiB free)\n"
            "  Vulkan0: NVIDIA GeForce RTX 3090 (24576 MiB, 1 MiB free)": ("dedicata", 24576 * 2 - 1024),
            "Available devices:\n  (none)": ("nessuna", 0),
        }.items():
            tipo, _, byte = app.leggi_schede(righe, 128 * GB)
            self.assertEqual((tipo, byte // 2**20), atteso, righe)

    def test_senza_motore_si_chiede_a_nvidia(self):
        with mock.patch.object(app.sys, "platform", "win32"), mock.patch.object(app, "motore", lambda: {"percorso": None, "adatto": False}), \
             mock.patch.object(app, "comando", lambda c, *_, **__: "NVIDIA GeForce RTX 4090, 24564\n" if c == "nvidia-smi" else ""):
            self.assertEqual(app.scheda_grafica.__wrapped__(1), ("dedicata", "NVIDIA GeForce RTX 4090", 24564 * 2**20))

    def test_dischi(self):
        for risposta, atteso in (("1 sata\n", True), ("1\n", True), ("0 nvme\n", False), ("1 virtio\n", False), ("", False)):
            with mock.patch.object(app.sys, "platform", "linux"), mock.patch.object(app, "comando", lambda c, *_, **__: risposta if c == "lsblk" else "/dev/sda1\n"):
                self.assertEqual(app.disco_lento.__wrapped__(), atteso, risposta)

    def test_spegnere_la_scheda(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(app, "QUI", pathlib.Path(d)), mock.patch.object(app, "motore", lambda: {"percorso": None, "adatto": False}), \
             mock.patch.object(app, "comando", lambda *_, **__: "NVIDIA GeForce RTX 4090, 24564\n"), mock.patch.object(app.sys, "platform", "win32"):
            self.assertEqual(app.scheda_grafica.__wrapped__(1)[0], "dedicata")
            (pathlib.Path(d) / "senza-scheda.txt").touch()  # Windows nasconde le estensioni
            self.assertEqual(app.scheda_grafica.__wrapped__(1)[0], "nessuna")

    def test_pacchetti(self):
        for sistema, arco, atteso in (("win32", "AMD64", "win-vulkan-x64.zip"), ("linux", "x86_64", "ubuntu-vulkan-x64.tar.gz"), ("linux", "aarch64", "ubuntu-vulkan-arm64.tar.gz"),
                                      ("darwin", "arm64", "macos-arm64.tar.gz"), ("darwin", "x86_64", None), ("linux", "i686", None)):
            with mock.patch.object(app.sys, "platform", sistema), mock.patch.object(app.platform, "machine", lambda: arco):
                f = app.pacchetto()
                self.assertTrue(f["percorso"].endswith(atteso) if atteso else f is None, (sistema, arco, f))

    def test_impostazioni(self):
        for gpu, v in SCHEDE:
            for ram in TAGLI:
                s = pc(ram, 4000, gpu, memoria_grafica(ram, gpu, v))
                c = consiglia(s)
                with mock.patch.object(app, "presente", lambda m: True), mock.patch.object(app, "trova", lambda m, f: app.MODELLI / f["percorso"].split("/")[-1]):
                    ini = app.impostazioni(c["ruoli"], c["piano"], s)
                self.assertEqual("device = none" in ini.split("[pesante]")[0], gpu == "nessuna")
                self.assertEqual("repack = false" in ini, c["piano"]["modo"] == "cache" or c["piano"]["lettura"] > 0)
                self.assertEqual("moe-cache-mib" in ini, c["piano"]["modo"] == "cache")
                fuori = [r.split("=")[0] for r in "".join(re.findall("override-tensor = (.*)", ini)).split(",")] if "override-tensor" in ini else []
                for tensore, atteso in (("blk.3.ffn_up_exps.weight", c["piano"]["modo"] == "cache"), ("blk.3.ffn_up_exps.bias", False), ("blk.3.ffn_up_shexp.weight", False),
                                        ("per_layer_token_embd.weight", bool(consigli.PER_ID[c["ruoli"]["pesante"]]["engram"]))):
                    self.assertEqual(any(re.search(r, tensore) for r in fuori), atteso, (tensore, ini))
                self.assertEqual(ini.count("model = modelli/"), len(c["ruoli"]))
                self.assertNotRegex(ini, r"[\\#;]")

    def test_un_gigante_non_riempie_una_scheda_piccola(self):
        """Anche quando lavora sul processore il motore legge le domande con la scheda: con DeepSeek ne chiede piu' di 1 GB, che accanto ai leggeri non c'e'."""
        for ram, vram, riga in ((256, 4, "device = none"), (256, 6, "device = none"), (256, 12, "gpu-layers = 0")):
            s = pc(ram, 4000, "dedicata", vram)
            c = consiglia(s)
            self.assertEqual((c["piano"]["modo"], c["piano"]["leggeri_su_scheda"]), ("cpu", True), (ram, vram))
            with mock.patch.object(app, "presente", lambda m: True), mock.patch.object(app, "trova", lambda m, f: app.MODELLI / f["percorso"].split("/")[-1]):
                ini = app.impostazioni(c["ruoli"], c["piano"], s)
            self.assertIn(riga, ini.split("[pesante]")[1].split("[")[0], (ram, vram))
            self.assertNotIn("none", ini.split("[scrittore]")[1])

    def test_spegnere_su_windows_chiude_anche_i_modelli(self):
        m, chiamate = app.Motore(), []
        m.processo = mock.Mock(pid=42, poll=lambda: None)
        with mock.patch.object(app.sys, "platform", "win32"), mock.patch.object(app, "comando", lambda *c, **_: chiamate.append(c)):
            m.spegni()
        self.assertEqual(chiamate, [("taskkill", "/T", "/F", "/PID", "42")])

    def test_file_per_aprire(self):
        for nome in ("Avvia", "Code"):
            self.assertNotIn(b"\r", (app.QUI / f"{nome}.command").read_bytes())

    def test_terminali_di_linux(self):
        with mock.patch.object(app.sys, "platform", "linux"), mock.patch.object(app.subprocess, "Popen") as apre:
            for ci_sono, atteso in ((["xterm", "konsole"], ["konsole", "-e"]), (["gnome-terminal"], ["gnome-terminal", "--"]), (["kitty"], ["kitty"])):
                with mock.patch.object(app.shutil, "which", lambda t: t in ci_sono):
                    app.apri_codice()
                self.assertEqual(apre.call_args[0][0], [*atteso, "sh", str(app.QUI / "Code.sh")])
            with mock.patch.object(app.shutil, "which", lambda t: None), self.assertRaisesRegex(ValueError, "terminale"):
                app.apri_codice()

    def test_comando(self):
        """Quello che un programma scrive tra gli errori non deve diventare il nome del processore."""
        c = (sys.executable, "-c", "import sys; print('dentro' + sys.stdin.read()); print('errore', file=sys.stderr)")
        self.assertEqual(app.comando(*c).strip(), "dentro")
        self.assertIn("errore", app.comando(*c, errori=True))
        self.assertEqual(app.comando("comando-che-non-esiste"), "")


class Sito(unittest.TestCase):
    def setUp(self):
        self.server = app.Server(("127.0.0.1", 0), app.Pagina)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_la_pagina_segue_la_lingua_scelta(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(lingua, "SCELTA", pathlib.Path(t) / "lingua.txt"):
            self.assertEqual(self.chiama("/api/lingua", {"lingua": "../x"})[0], 400)
            self.assertEqual(self.chiama("/api/lingua", {"lingua": "fr"})[0], 200)
            self.assertIn(b'<html lang="fr"', self.chiama("/")[1])

    def chiama(self, via, dati=None, **testate):
        r = urllib.request.Request(self.base + via, None if dati is None else json.dumps(dati).encode(), {"Content-Type": "application/json", **testate})
        try:
            with urllib.request.urlopen(r, timeout=10) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_pagina_e_porta(self):
        self.assertEqual(self.chiama("/")[0], 200)
        self.assertTrue(app.gia_aperta(self.server.server_port))
        self.assertFalse(app.gia_aperta(1))

    def test_blocca_gli_altri_siti(self):
        self.assertEqual(self.chiama("/api/stato", Origin="http://cattivo.example")[0], 403)
        self.assertEqual(self.chiama("/api/stato", Host="cattivo.example")[0], 403)
        self.assertEqual(self.chiama("/api/stato", Origin=self.base)[0], 200)

    @mock.patch.object(app.traceback, "print_exc", lambda: None)
    def test_errori_spiegati(self):
        self.assertIn("non valida", json.loads(self.chiama("/api/manuale", [1])[1])["errore"])
        for errore, atteso in ((PermissionError(13, "no", "/x/modelli"), "Sposta la cartella"), (OSError(28, "No space left on device"), "No space left"), (KeyError("x"), "non valida")):
            with mock.patch.object(app, "elenco", side_effect=errore):
                codice, corpo = self.chiama("/api/modelli")
            self.assertEqual(codice, 400)
            self.assertIn(atteso, json.loads(corpo)["errore"])

    def test_altri_pc(self):
        for ram in TAGLI:
            codice, corpo = self.chiama("/api/manuale", {"ram": ram, "disco": 2000, "gpu": "dedicata", "vram": 8})
            self.assertEqual(codice, 200)
            self.assertTrue(json.loads(corpo)["consiglio"]["ok"])
        self.assertEqual(self.chiama("/api/manuale", {"ram": -1})[0], 400)

    def test_seconda_apertura(self):
        """Aprire OverRam due volte apre la pagina gia' attiva, non da' un errore."""
        aperte = []
        with mock.patch.object(app, "PORTA", self.server.server_port), mock.patch.object(app.sys, "argv", ["app.py"]), \
             mock.patch.object(app.webbrowser, "open", aperte.append), contextlib.redirect_stdout(io.StringIO()):
            app.principale()
        self.assertEqual(aperte, [self.base])

    @unittest.skipIf(sys.platform == "win32", "l'app e' solo per Mac")
    def test_dentro_l_app(self):
        """Il processo vero, come lo accende l'app: scrive la porta e si spegne da solo quando l'app sparisce."""
        chiave = "k" * 40
        with subprocess.Popen([sys.executable, str(app.QUI / "app.py"), "--app"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
            self.addCleanup(p.kill)
            p.stdin.write(chiave + "\n")
            p.stdin.flush()
            porta = p.stdout.readline().strip()
            if not porta:
                self.skipTest(p.stderr.read())  # OverRam e' gia' aperta su questo computer
            self.base = f"http://127.0.0.1:{porta}"
            self.assertEqual(self.chiama("/api/codice", {"fai": "boh"}, **{"X-Chiave": "x" * 40})[0], 403)
            self.assertEqual(self.chiama("/api/codice", {"fai": "boh"}, **{"X-Chiave": chiave})[0], 400)
            p.stdin.close()
            self.assertEqual((p.wait(15), p.stderr.read()), (0, ""))


    def test_conversazioni_solo_con_la_chiave(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(app, "conversazioni", archivio.Archivio(pathlib.Path(t) / "c")):
            self.assertEqual(self.chiama("/api/archivio", {"fai": "elenco"})[0], 403)  # nel browser non c'e'
            with mock.patch.object(app, "codice", mock.Mock(chiave=b"k" * 40)):
                self.assertEqual(self.chiama("/api/archivio", {"fai": "elenco"})[0], 403)
                self.assertEqual(self.chiama("/api/archivio", {"fai": "elenco"}, **{"X-Chiave": "k" * 40}), (200, b'{"voci": [], "impostazioni": {}}'))


class NellaFinestra(unittest.TestCase):
    """OverRam aperta con --finestra, come su Windows."""

    def test_allegati(self):
        w = 'xmlns:w="x"'
        word = io.BytesIO()
        with zipfile.ZipFile(word, "w") as z:
            z.writestr("word/document.xml", f"<w:d {w}><w:p><w:r><w:t>Perché</w:t><w:tab/><w:t> no</w:t><w:delText>via</w:delText></w:r></w:p>\n<w:p><w:t>due</w:t></w:p></w:d>")
        testi = {"a.docx": word.getvalue(), "b.txt": "è così".encode(), "c.txt": "è così".encode("cp1252"), "d.txt": "è così".encode("utf-16")}
        self.assertEqual({n: finestra.leggi(n, d).get("testo") for n, d in testi.items()}, {"a.docx": "Perché\t no\ndue", "b.txt": "è così", "c.txt": "è così", "d.txt": "è così"})
        for n, d in {"a.pdf": b"%PDF-1.7", "b.docx": b"rotto", "c.png": b"\x89\0", "d.txt": b" ", "e.doc": b"x"}.items():
            self.assertIn(n, finestra.leggi(n, d)["errore"])

    def test_browser_chiuso_prima_della_pagina(self):
        chiuso = threading.Event()
        f = finestra.Finestra(chiuso.set)
        f.browser = mock.Mock(poll=lambda: 0)
        threading.Thread(target=f.guarda, args=(.02,), daemon=True).start()
        self.assertFalse(chiuso.wait(.3))  # un po' si aspetta: la pagina puo' ancora arrivare
        self.assertTrue(chiuso.wait(5))

    def test_si_spegne_con_la_finestra(self):
        """Il programma vero con un browser finto: vuole la chiave, resta acceso finche' la pagina e' aperta e poi esce da solo."""
        prova = ("import sys, app, finestra; app.PORTA = %d; app.codice_attivo = lambda: False; finestra.trova_browser = lambda: None; finestra.webbrowser.open = lambda u: print(u, flush=True);"
                 "sys.modules['app'] = app; sys.argv = ['app.py', '--finestra']; app.principale()")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            porta = s.getsockname()[1]
        with subprocess.Popen([sys.executable, "-c", prova % porta], cwd=app.QUI, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace") as p:
            self.addCleanup(p.kill)
            p.stdout.readline()
            indirizzo, chiave = p.stdout.readline().strip().split("/#chiave=")

            def chiedi(dati, chiave=chiave):
                return urllib.request.urlopen(urllib.request.Request(indirizzo + "/api/finestra", json.dumps(dati).encode(), {"Content-Type": "application/json", "X-Chiave": chiave}), timeout=5)
            with self.assertRaises(urllib.error.HTTPError) as e:
                chiedi({"fai": "resta"}, "x" * 64)
            self.assertEqual(e.exception.code, 403)
            e.exception.close()
            with chiedi({"fai": "resta"}) as r:
                self.assertEqual(r.read(3), b"\n\n\n")
                self.assertIsNone(p.poll())
            self.assertEqual(p.wait(15), 0)


class Ferma(unittest.TestCase):
    def test_ferma_si_sente_anche_mentre_il_modello_legge(self):
        """Finche' il modello legge non si scrive niente alla pagina: la chiusura va vista lo stesso, e i passaggi dopo non devono partire."""
        fermato, partito, passi = threading.Event(), threading.Event(), []

        def lento(*a, **k):
            yield {"passo": "prepara", "ruolo": "pesante"}
            passi.append("legge")
            partito.set()
            fermato.wait(10)
            yield {"passo": "scrive", "ruolo": "scrittore"}
            passi.append("scrive")
        server = app.Server(("127.0.0.1", 0), app.Pagina)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with mock.patch.object(app, "rispondi", lento), mock.patch.object(app, "codice_attivo", lambda: False), mock.patch.object(app, "presente", lambda m: True), \
                mock.patch.object(app.llama, "accendi", lambda foto=False: {"pesante": app.CATALOGO[0]["id"]}), mock.patch.object(app.llama, "interrompi", lambda presa: fermato.set()):
            corpo = json.dumps({"messaggi": [{"role": "user", "content": "Ciao"}]}).encode()
            with socket.create_connection(("127.0.0.1", server.server_port)) as s:
                s.sendall(f"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nContent-Type: application/json\r\nContent-Length: {len(corpo)}\r\n\r\n".encode() + corpo)
                self.assertTrue(partito.wait(5))
            self.assertTrue(fermato.wait(3))
            for _ in range(50):
                if not app.llama.risposte:
                    break
                time.sleep(.05)
        self.assertEqual((passi, app.llama.risposte), (["legge"], 0))


class Documenti(unittest.TestCase):
    CONTRATTO = "\f".join(f"Articolo {n}. Le parti si comportano con diligenza e correttezza in ogni fase del rapporto numero {n}. " * 12 + ("Il canone mensile e' di 742 euro." if n == 57 else "") for n in range(1, 121))

    def test_trova_la_pagina_giusta_e_sta_nello_spazio(self):
        import documenti
        brani, come = documenti.cerca("Quanto è il canone mensile?", [("contratto.pdf", self.CONTRATTO)])
        self.assertEqual(come, "trovati")
        self.assertIn(("pag. 57", True), [(b["dove"], "742 euro" in b["testo"]) for b in brani])
        self.assertLessEqual(sum(len(b["testo"]) for b in brani), documenti.POSTO)

    def test_dice_quando_non_ha_trovato_niente(self):
        import documenti
        for domanda in ("Riassumi il documento", "zebre xilofono"):
            brani, come = documenti.cerca(domanda, [("contratto.pdf", self.CONTRATTO)])
            self.assertEqual(come, "sparsi")
            self.assertGreater(len(brani), 3)
        self.assertEqual(documenti.cerca("x", [("nota.txt", "poche parole")])[1], "tutto")

    def test_le_parti_contengono_tutto(self):
        import documenti
        parti = documenti.parti("contratto.pdf", self.CONTRATTO)
        self.assertEqual(sum(p["testo"].count("Articolo") for p in parti), 120 * 12)
        self.assertTrue(parti[0]["dove"].startswith("pag. 1-") and parti[-1]["dove"].endswith("120"), parti[-1]["dove"])

    def test_il_documento_resta_finche_una_chat_lo_usa(self):
        with tempfile.TemporaryDirectory() as cartella:
            a = archivio.Archivio(cartella)
            doc = a.esegui({"fai": "documento", "nome": "contratto.pdf", "testo": self.CONTRATTO})
            self.assertEqual(doc["pagine"], 120)
            chat = a.salva(None, "chat", messaggi=[{"role": "user", "testo": "?", "file": [{"nome": "contratto.pdf", "doc": doc["doc"]}]}])["id"]
            trovati = a.esegui({"fai": "brani", "documenti": [doc["doc"]], "domanda": "canone mensile", "posto": 3000})
            self.assertLessEqual(sum(len(b["testo"]) for b in trovati["brani"]), 3000)
            self.assertGreater(a.esegui({"fai": "brani", "documenti": [doc["doc"]], "domanda": "Riassumi"})["pezzi"], 5)
            a.elimina(chat)
            with self.assertRaises(ValueError):
                a.brani([doc["doc"]], "canone")


class Aggiunte(unittest.TestCase):
    """Foto, Wikipedia, lettura di un documento intero e porta per le altre app."""

    @staticmethod
    def finto(risposte):
        visti = []

        def chiedi(ruolo, messaggi, **k):
            visti.append((ruolo, messaggi))
            yield "testo", risposte.pop(0)
            yield "fine", 10.0
        return visti, chiedi

    def test_le_foto_arrivano_solo_a_chi_ha_gli_occhi(self):
        m = {"role": "user", "content": "Cosa c'e'?", "foto": ["data:image/png;base64,AAAA"]}
        self.assertEqual([p["type"] for p in app.con_foto(m, True)["content"]], ["image_url", "text"])
        self.assertEqual(app.con_foto(m, False), {"role": "user", "content": "Cosa c'e'?"})
        chiesti = app.Pagina.messaggi_di({"messaggi": [{**m, "foto": [m["foto"][0], "http://esempio.it/a.png", "file:///etc/passwd"]}]})
        self.assertEqual(chiesti[0]["foto"], m["foto"])

    def test_chi_risponde_a_una_foto(self):
        m = [{"role": "user", "content": "Quanto fa?", "foto": ["data:image/png;base64,AAAA"]}]
        visti, chiedi = self.finto(["Fa 12"])
        list(app.rispondi(m, "auto", {"pesante", "scrittore"}.__contains__, chiedi))
        self.assertEqual([r for r, _ in visti], ["scrittore"])
        visti, chiedi = self.finto(["C'e' scritto 7 + 5", "Fa 12"])
        eventi = list(app.rispondi(m, "pesante", {"pesante", "scrittore"}.__contains__, chiedi))
        self.assertEqual([r for r, _ in visti], ["scrittore", "pesante"])
        self.assertIn("C'e' scritto 7 + 5", visti[1][1][-1]["content"])
        self.assertEqual("".join(e.get("testo", "") for e in eventi), "Fa 12")

    def test_un_documento_intero_si_legge_a_pezzi(self):
        visti, chiedi = self.finto(['{"routine": "avvisi", "key_points": ["canone 742 euro", "penale 999 euro"]}', "- disdetta 6 mesi", "Riassunto"])  # il secondo non e' JSON: si tiene com'e'
        parti = [{"nome": "c.pdf", "dove": f"pag. {n}", "testo": "Il canone e' di 742 euro"} for n in (1, 2)]
        eventi = list(app.rispondi([{"role": "user", "content": "Riassumi"}], "veloce", {"pesante", "scrittore"}.__contains__, chiedi, leggi=parti))
        self.assertIn("[2] c.pdf, pag. 2:\n- disdetta 6 mesi", visti[-1][1][-1]["content"])
        self.assertEqual({b["testo"] for e in eventi for b in e.get("brani", [])}, {"Il canone e' di 742 euro"})  # la fonte e' il documento, non gli appunti
        self.assertEqual([b["appunti"] for e in eventi for b in e.get("brani", [])], ["- canone 742 euro\n- (routine) avvisi", "- disdetta 6 mesi"])
        self.assertIn("never say that the document does not contain", visti[-1][1][-1]["content"])

    def test_i_conti_li_fa_il_programma(self):
        visti = []

        def chiedi(ruolo, msg, **k):
            visti.append((msg, k.get("strumenti")))
            if msg[-1]["role"] == "tool":
                yield "testo", "Paghi 75,47 euro"
            else:
                yield "chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": json.dumps({"lines": "x = 129 * 0.65 * 0.9\nround(x, 2)"})}}]
        eventi = list(app.rispondi([{"role": "user", "content": "Quanto pago?"}], "pesante", {"pesante"}.__contains__, chiedi))
        self.assertIn({"conti": [("x = 129 * 0.65 * 0.9", "75.465"), ("round(x, 2)", "75.47")]}, eventi)
        self.assertIn("75.47", visti[1][0][-1]["content"])
        self.assertEqual("".join(e.get("testo", "") for e in eventi), "Paghi 75,47 euro")

        def sbadato(ruolo, msg, **k):  # dimentica il 75%: glielo si dice una volta sola, poi lo vede l'utente
            visti.append(msg)
            quanti = sum(m["role"] == "tool" for m in msg)
            if quanti < 2:
                yield "testo", "Sono 999 euro"
                yield "chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": '{"lines": "742 * 1.054"}'}}]
            else:
                yield "testo", "782"
        visti.clear()
        eventi = list(app.rispondi([{"role": "user", "content": "742 euro, più il 75% dell'indice, che è il 5,4%"}], "pesante", {"pesante"}.__contains__, sbadato))
        self.assertEqual(["not in your calculation: 75." in m["content"] for m in visti[-1] if m["role"] == "tool"], [True, False])
        self.assertIn({"fuori": ["75"]}, eventi)
        ultimo = max(i for i, e in enumerate(eventi) if e == {"rifai": ""})
        self.assertEqual("".join(e.get("testo", "") for e in eventi[ultimo:]), "782")  # il tentativo prima del conto sparisce

        def ostinato(ruolo, msg, strumenti=None, **k):  # chiede conti per sempre, e scritti male: prima o poi deve rispondere
            yield ("chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": "{rotto"}}]) if strumenti else ("testo", "basta")
        self.assertIn({"testo": "basta"}, list(app.rispondi([{"role": "user", "content": "Quanto?"}], "pesante", {"pesante"}.__contains__, ostinato)))

    def test_la_chat_lunga_non_dimentica(self):
        storia = [{"role": "user", "content": "Ho una gatta di nome Paprika"}, {"role": "assistant", "content": "Che bel nome"}]
        storia += [{"role": r, "content": f"riga {n} " * 300} for n in range(6) for r in ("user", "assistant")] + [{"role": "user", "content": "Come si chiama la gatta?"}]
        visti, chiedi = self.finto(["Paprika"])
        list(app.rispondi(storia, "pesante", {"pesante"}.__contains__, chiedi))
        self.assertNotIn("Paprika", str(visti[0][1][:-1]))
        self.assertIn("Paprika", visti[0][1][-1]["content"])

    def test_un_conto_in_una_chat_troppo_lunga(self):
        """Accorciando la chat la domanda resta attaccata ai suoi conti."""
        viste = []

        def chiedi(ruolo, msg, strumenti=None, **k):
            viste.append([m["role"] for m in msg])
            if msg[-1]["role"] == "user":
                yield "chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": '{"lines": "2+2"}'}}]
            elif len(msg) > 8:
                raise app.TroppoLungo("no")
            else:
                yield "testo", "4"
        storia = [{"role": r, "content": "x" * 400} for r in ("user", "assistant") * 6] + [{"role": "user", "content": "2+2?"}]
        self.assertIn({"testo": "4"}, list(app.rispondi(storia, "pesante", {"pesante"}.__contains__, chiedi)))
        self.assertEqual(viste[-1][-3:], ["user", "assistant", "tool"])

    def test_se_il_leggero_inventa_risponde_il_pesante(self):
        for detto, rifatta in (("Il mantello è di colore nero. [7]", True), ("Il colore non è indicato.", False), ("Si pulisce con sapone neutro [1]", False), ("Il colore è grigio [1]", False)):
            visti, chiedi = self.finto(['{"tipo": "semplice"}', detto, "Non c'è scritto"])
            fonti = ["Il mantello grigio si pulisce con sapone neutro"]
            eventi = list(app.rispondi([{"role": "user", "content": "Di che colore è il mantello?"}], "auto", {"pesante", "scrittore"}.__contains__, chiedi, domanda="Di che colore è il mantello?", fonti=fonti))
            self.assertEqual((any("rifai" in e for e in eventi), visti[-1][0] == "pesante"), (rifatta, rifatta), detto)

    def test_le_migliaia_scritte_solo_nel_documento(self):
        def chiedi(ruolo, msg, **k):
            if msg[-1]["role"] == "tool":
                yield "testo", "Ecco"
            else:
                yield "chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": '{"lines": "1.687 * 2"}'}}]
        trovati = {"brani": [{"nome": "busta.pdf", "dove": "pag. 1", "testo": "Stipendio netto 1.687 euro"}], "come": "trovati"}
        eventi = list(app.rispondi([{"role": "user", "content": "Quanto prendo in due mesi?"}], "pesante", {"pesante"}.__contains__, chiedi, cerca=("trova", lambda *a: trovati)))
        self.assertIn({"conti": [("1687 * 2", "3374")]}, eventi)
        for prima in ("x" * 9000, ""):  # anche quando la chat e' lunga e si aggiungono i ricordi
            storia = [{"role": r, "content": prima or "ciao"} for r in ("user", "assistant") * 2] + [{"role": "user", "content": "Prendo 1.687 euro, quanto fa in due mesi?"}]
            self.assertIn({"conti": [("1687 * 2", "3374")]}, list(app.rispondi(storia, "pesante", {"pesante"}.__contains__, chiedi)))

    def test_se_dopo_il_conto_non_dice_niente_resta_la_bozza(self):
        def chiedi(ruolo, msg, **k):
            if msg[-1]["role"] != "tool":
                yield "testo", "Fanno 4."
                yield "chiamate", [{"id": "c0", "type": "function", "function": {"name": "calculate", "arguments": '{"lines": "2 + 2"}'}}]
            yield "fine", 10.0
        eventi = list(app.rispondi([{"role": "user", "content": "2 + 2?"}], "pesante", {"pesante"}.__contains__, chiedi))
        self.assertEqual([e for e in eventi if "testo" in e or "rifai" in e], [{"testo": "Fanno 4."}, {"rifai": ""}, {"testo": "Fanno 4."}])

    def test_i_riassunti_salvati_con_la_1_1(self):
        vecchio = [{"nome": "contratto.pdf", "dove": "pag. 1-4", "testo": "- canone 742 euro", "appunti": True}]
        self.assertIn("pag. 1-4:\n- canone 742 euro", app.con_brani("Riassumi", vecchio))
        self.assertNotIn("True", app.con_brani("Riassumi", vecchio))

    def test_una_chat_lunghissima(self):
        """Dodici messaggi lunghi dopo: il primo si ricorda anche senza parole in comune, quello in mezzo se la domanda ne parla."""
        lungo = "Parliamo ancora del giardino e delle rose. " * 30
        storia = [{"role": "user", "content": "Sono allergico alle nocciole"}, {"role": "assistant", "content": "Capito"}]
        for n in range(14):
            storia += [{"role": "user", "content": lungo + ("Il codice del cancello è 4471." if n == 5 else "")}, {"role": "assistant", "content": lungo}]
        for domanda, atteso in (("Che dolce mi consigli?", "nocciole"), ("Qual era il codice del cancello?", "4471")):
            visti, chiedi = self.finto(["ok"])
            list(app.rispondi([*storia, {"role": "user", "content": domanda}], "pesante", {"pesante"}.__contains__, chiedi))
            self.assertIn(atteso, visti[0][1][-1]["content"], domanda)
            self.assertLess(len(visti[0][1][-1]["content"]), 5000)

    def test_wikipedia_riceve_solo_le_parole_scelte(self):
        cercate = []

        def cerca(parole, domanda):
            cercate.append(parole)
            return [{"nome": "Everest", "dove": "Wikipedia", "testo": "8848 metri", "link": "https://it.wikipedia.org/wiki/Everest"}]
        visti, chiedi = self.finto(['{"query": "Everest"}', "E' alto 8848 metri [1]"])
        list(app.rispondi([{"role": "user", "content": "Mia nonna Pina chiede quanto e' alto l'Everest"}], "veloce", {"pesante", "scrittore"}.__contains__, chiedi, cerca=("cerca", lambda *a: {"brani": cerca(*a), "come": "web"})))
        self.assertEqual(cercate, ["Everest"])
        self.assertIn("8848 metri", visti[-1][1][-1]["content"])

    def test_altre_app_solo_con_la_chiave(self):
        with tempfile.TemporaryDirectory() as cartella, mock.patch.object(app, "ESTERNE", pathlib.Path(cartella) / "api.json"):
            server = app.Server(("127.0.0.1", 0), app.Pagina)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)

            def modelli(chiave):
                try:
                    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{server.server_port}/v1/models", headers={"Authorization": f"Bearer {chiave}"}), timeout=5) as r:
                        return [m["id"] for m in json.load(r)["data"]]
                except urllib.error.HTTPError as e:
                    e.close()
                    return e.code
            self.assertEqual((modelli(""), modelli("None")), (401, 401))
            chiave = app.esterne(True)["chiave"]
            self.assertEqual(app.esterne()["chiave"], chiave)
            self.assertEqual((modelli(chiave), modelli(chiave + "x")), (["pesante", "leggero"], 401))
            if sys.platform != "win32":
                self.assertEqual(app.ESTERNE.stat().st_mode & 0o777, 0o600)
            app.esterne(False)
            self.assertEqual(modelli(chiave), 401)


class Conti(unittest.TestCase):
    def test_giusti(self):
        for righe, atteso in (("129*0.65*0.9\nround(75.465, 2)", "75.47"), ("payment(140000, 3.6, 240)", "819.156053586"), ("days('2026-03-17', '2026-11-09')", "237"), ("weekday('1994-08-23')", "martedì"),
                              ("add_days('2026-11-14', 90)", "2027-02-12"), ("duration('22:47', '6:15')", "7 ore e 28 minuti (448 minuti)"), ("0.1 + 0.2", "0.3"), ("add_months('2026-01-31', 1)", "2026-02-28"),
                              ("a = 4.35*3.80; b = 0.3*0.6\nceil(a / b * 1.1)", "102"), ("count('strawberry', 'r')", "3"), ("round(-0.125, 2)", "-0.13"), ("payment(1000, 0, 10)", "100")):
            self.assertEqual(conti.calcola(righe)[-1][1], atteso, righe)

    def test_si_continua_e_si_corregge(self):
        nomi = {}
        self.assertIn("payment(", conti.calcola("loan(12000, 7.9, 48)", nomi)[-1][1])
        conti.calcola("rata = payment(12000, 7.9, 48)", nomi)
        self.assertEqual(conti.calcola("round(rata, 2)", nomi)[-1][1], "292.39")

    def test_numeri_dimenticati(self):
        for righe, domanda, attesi in (("742 * 1.054", "742 euro, aumenta del 75% dell'indice, che è il 5,4%", ["75"]), ("742 * (1 + 0.054 * 0.75)", "742 euro, aumenta del 75% dell'indice, che è il 5,4%", []),
                                       ("12000 / 48", "12.000 euro in 48 rate al 7,9%", ["7,9"]), ("payment(140000, 3.6, 240)", "140.000 euro in 20 anni al 3,6%", []), ("1340 / 1.22", "1.340 euro con l'IVA al 22%", []),
                                       ("129 * 0.65 * 0.9", "129 euro meno il 35% e poi il 10%", []), ("days('2026-03-17', '2026-11-09')", "dal 17 marzo 2026 al 9 novembre 2026", []), ("duration('22:47', '6:15')", "dalle 22:47 alle 6:15", [])):
            self.assertEqual(conti.dimenticati(righe, domanda), attesi, righe)

    def test_il_punto_delle_migliaia(self):
        self.assertEqual(conti.senza_punti("1.687 * 13 + 21.687 + 1.6875", "Prendo 1.687 euro.", "Prendo 1.687 euro."), "1687 * 13 + 21.687 + 1.6875")
        self.assertEqual(conti.senza_punti("1.789 * 2", "costa 1,789 al litro", "costa 1,789 al litro"), "1.789 * 2")
        self.assertEqual(conti.senza_punti("1.340 * 2", "ho speso 1.340,50 euro", "ho speso 1.340,50 euro"), "1.340 * 2")
        self.assertEqual(conti.senza_punti("3.141 * 2", "what is 3.141 times 2?", "what is 3.141 times 2?"), "3.141 * 2")
        self.assertEqual(conti.senza_punti("1.250.000 / 4", "un'eredità di 1.250.000 euro", "un'eredità di 1.250.000 euro"), "1250000 / 4")

    def test_niente_altro(self):
        inizio = time.monotonic()
        for riga in ("__import__('os').system('ls')", "(1).__class__", "open('x')", "'a' * 10**9", "9**9**9", "10**100000", "[1] * 9", "lambda: 1", "1/0", "x + 1", "(" * 500 + "1" + ")" * 500, "factorial(10**9)", "comb(10**9, 5)",
                     "[x for x in (1, 2)]", "f'{1}'", "round(1, 10**9)", "min([])", "x = y = 1", "add_days('2026-01-01', 10**12)"):
            self.assertTrue(conti.calcola(riga)[-1][1].startswith("errore"), riga)
        self.assertLess(time.monotonic() - inizio, 2)


class Cifre(unittest.TestCase):
    def test_ritrovate_e_no(self):
        fonti = ["canone fissato in 742 euro, entro il giorno 5", "preavviso di sei mesi", "fino a 1450.50 euro, dal 1° gennaio"]
        self.assertEqual(documenti.ritrova("Il canone è **742 euro** [1] e il preavviso di 6 mesi [2].", fonti), (2, []))
        self.assertEqual(documenti.ritrova("- 1. Rimborso di 1.450,50 € [3]\n- In un anno 8.904 euro [1]\nSenza fonte: 33. E [9] 44 [9]", fonti), (1, ["8.904"]))
        self.assertEqual(documenti.ritrova("Il canone è di 742 euro [2]", fonti), (0, ["742"]))  # c'e', ma non dove dice
        self.assertEqual(documenti.ritrova("In un anno 8.904 euro [1]", fonti, ["8904", "8904.00"]), (0, []))  # l'ha calcolato il programma
        self.assertEqual([documenti.NUMERI[p] for p in ("ventuno", "ventotto", "duecentocinquanta", "tremila")], [21, 28, 250, 3000])


    def test_inventata(self):
        fonti = ["Il mantello della caldaia si pulisce con un panno umido e sapone neutro, mai con alcol"]
        for risposta, attesa in (("Il mantello della caldaia è di colore nero.\n\n[7]", True), ("Si pulisce con un panno umido [1]", False), ("Il colore non è indicato nel documento", False),
                                 ("The boiler casing is black, as the manual says", False), ("Il colore", False), ("", False)):
            self.assertEqual(documenti.senza_riscontro(risposta, fonti, "Di che colore è il mantello della caldaia?"), attesa, risposta)


class Conversazioni(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = pathlib.Path(t.name) / "conversazioni"
        self.a = archivio.Archivio(self.dir)

    def test_giro_completo(self):
        id = self.a.esegui({"fai": "salva", "tipo": "chat", "titolo": " La  caldaia ", "messaggi": [{"role": "user", "testo": "Quando la cambiano?"}]})["id"]
        self.a.esegui({"fai": "salva", "id": id, "tipo": "chat", "tocca": False, "fissata": True})  # cambia una voce e non perde le altre
        self.a = archivio.Archivio(self.dir)  # come riaprendo l'app
        d = self.a.esegui({"fai": "apri", "id": id})
        self.assertEqual((d["titolo"], d["fissata"], len(d["messaggi"])), ("La caldaia", True, 1))
        self.assertEqual([len(self.a.esegui({"fai": "cerca", "testo": x})["voci"]) for x in ("CALDAIA cambiano", "gatto")], [1, 0])
        (self.dir / ("b" * 32 + ".json")).write_text("{rotto")  # non deve nascondere le altre
        self.assertEqual([v["id"] for v in self.a.elenco()], [id])
        if sys.platform != "win32":
            self.assertEqual([p.stat().st_mode & 0o777 for p in (self.dir, self.dir / f"{id}.json")], [0o700, 0o600])
        self.a.esegui({"fai": "elimina", "id": id})
        self.assertRaises(ValueError, self.a.esegui, {"fai": "apri", "id": id})

    def test_ritrova_nelle_altre_chat(self):
        """Anche in quelle fatte con la versione 1.1, che non sanno niente dei conti e delle cifre."""
        def chat(titolo, *messaggi):
            return self.a.esegui({"fai": "salva", "tipo": "chat", "titolo": titolo, "messaggi": [{"role": r, "testo": t} for r, t in messaggi]})["id"]
        idraulico = chat("Bagno", ("user", "L'idraulico Berti ha chiesto 380 euro"), ("assistant", "È un prezzo nella media"))
        questa = chat("Domanda", ("user", "Quanto voleva l'idraulico?"))
        for n in range(12):
            chat(f"Altro {n}", ("user", "ricette di cucina " * 60))
        self.a.esegui({"fai": "documento", "nome": "polizza.pdf", "testo": "prima pagina\fmassimale 900 euro"})
        trovati = self.a.ovunque("tubi preventivo", "Quanto voleva l'idraulico?", questa)["brani"]
        self.assertEqual([(b["nome"], b["link"]) for b in trovati], [("Bagno", f"#chat/{idraulico}")])
        self.assertIn("Tu: L'idraulico Berti ha chiesto 380 euro\nRisposta: È un prezzo", trovati[0]["testo"])
        self.assertIn(("polizza.pdf", "pag. 2"), [(b["nome"], b["dove"]) for b in self.a.ovunque("", "massimale della polizza?")["brani"]])
        self.assertEqual(self.a.ovunque("", "astronave")["brani"], [])

    def test_i_sinonimi_trovano_altre_parole(self):
        d = self.a.esegui({"fai": "documento", "nome": "polizza.txt", "testo": "\n".join(["Assicurazione contro il fuoco. " * 25] * 20 + ["Chi non vuole il rinnovo scrive trenta giorni prima della scadenza. " * 3] + ["Assicurazione contro il fuoco. " * 25] * 20)})["doc"]
        domanda = "Come posso disdire l'assicurazione?"
        self.assertNotIn("trenta giorni", str(self.a.brani([d], domanda)["brani"]))
        self.assertIn("trenta giorni", str(self.a.brani([d], domanda, altre="rinnovo recesso scadenza")["brani"]))

    def test_richieste_sbagliate(self):
        for id in ("../app", "../../squadra", "a" * 31, "A" * 32, 5, None):
            for fai in ("apri", "elimina"):
                self.assertRaises(ValueError, self.a.esegui, {"fai": fai, "id": id})
        self.assertRaises(ValueError, self.a.esegui, {"fai": "salva", "tipo": "chat", "messaggi": "testo"})
        id = self.a.salva(None, "code", messaggi=[{"role": "user", "content": "x"}])["id"]
        self.assertRaises(ValueError, self.a.esegui, {"fai": "salva", "id": id, "tipo": "code", "messaggi": []})  # la memoria di Code la scrive solo Code
        self.assertRaises(ValueError, self.a.esegui, {"fai": "salva", "id": id, "tipo": "chat", "messaggi": []})
        self.assertNotIn("messaggi", self.a.esegui({"fai": "apri", "id": id}))

    def test_impostazioni(self):
        self.a.esegui({"fai": "impostazioni", "valori": {"nome": "Anna", "altro": "x"}})
        self.assertEqual(self.a.esegui({"fai": "elenco"}), {"voci": [], "impostazioni": {"nome": "Anna"}})


class Squadra(unittest.TestCase):
    def esegui(self, tipo, modo="auto", ha=("pesante", "scrittore", "veloce"), controllo="OK"):
        chiamate = []

        def chiedi(ruolo, messaggi, schema=None, pensa=False, **_):
            chiamate.append(ruolo + " ragiona" * pensa)
            sistema = messaggi[0]["content"]
            yield "testo", tipo if schema else controllo if sistema == app.CONTROLLO else "ciao"
            yield "fine", 10
        eventi = list(app.rispondi([{"role": "user", "content": "x"}], modo, ha.__contains__, chiedi))
        return chiamate, eventi

    def test_percorsi(self):
        self.assertEqual(self.esegui('{"tipo":"semplice"}')[0], ["veloce", "scrittore"])
        self.assertEqual(self.esegui('{"tipo":"difficile"}')[0], ["veloce", "pesante ragiona"])
        self.assertEqual(self.esegui('{"tipo":"lungo"}')[0], ["veloce", "pesante", "scrittore", "pesante"])
        self.assertEqual(self.esegui("rotto")[0], ["veloce", "pesante ragiona"])
        self.assertEqual(self.esegui("", "pesante")[0], ["pesante ragiona"])
        self.assertEqual(self.esegui("", "veloce")[0], ["scrittore"])
        self.assertEqual(self.esegui('{"tipo":"lungo"}', ha=("pesante", "scrittore"))[0], ["scrittore", "pesante", "scrittore", "pesante"])
        # un modello solo: nessuno smistamento, e «Solo i leggeri» vuol dire comunque risposte svelte
        self.assertEqual(self.esegui("", ha=("scrittore",))[0], ["scrittore"])
        self.assertEqual(self.esegui("", ha=("pesante",))[0], ["pesante ragiona"])
        self.assertEqual(self.esegui("", "veloce", ha=("pesante",))[0], ["pesante"])

    def test_contesto_e_domanda(self):
        """Le istruzioni dell'utente arrivano a chi risponde; chi smista legge solo la domanda, senza gli allegati."""
        visti = []

        def chiedi(ruolo, messaggi, schema=None, **_):
            visti.append(messaggi)
            yield "testo", '{"tipo":"semplice"}' if schema else "ciao"
        list(app.rispondi([{"role": "user", "content": "riassumi\n\n<file name=\"a\">\nlungo\n</file>"}], "auto", lambda r: True, chiedi, "Rispondi in rima", "riassumi"))
        self.assertEqual(visti[0][-1]["content"], "riassumi")
        self.assertIn("Rispondi in rima", visti[1][0]["content"])
        self.assertIn("lungo", visti[1][-1]["content"])

    def test_sforzo(self):
        """Basso non fa ragionare e salta il controllo; alto fa ragionare anche il leggero, se l'ha scelto l'utente."""
        def giro(tipo, modo, sforzo, testo="x"):
            chiamate = []

            def chiedi(ruolo, messaggi, schema=None, **k):
                chiamate.append((ruolo, k.get("pensa", False), k.get("sforzo"), k.get("max_token")))
                yield "testo", '{"tipo":"%s"}' % tipo if schema else "ciao"
            list(app.rispondi([{"role": "user", "content": testo}], modo, lambda r: True, chiedi, sforzo=sforzo))
            return chiamate
        self.assertEqual([r for r, *_ in giro("lungo", "auto", "basso")], ["veloce", "pesante", "scrittore"])
        self.assertEqual(giro("", "pesante", "basso")[0][:3], ("pesante", True, "basso"))  # a non farlo ragionare ci pensa Motore.chiedi
        self.assertEqual(giro("", "veloce", "alto"), [("scrittore", True, "alto", 5000)])
        self.assertFalse(giro("semplice", "auto", "alto")[1][1])
        self.assertEqual(giro("", "pesante", "alto")[0][3], 9000)
        self.assertLess(giro("", "pesante", "alto", "a" * 24_000)[0][3], 4000)  # domanda e risposta devono stare nel contesto

    def test_controllo(self):
        self.assertIn({"controllo": ""}, self.esegui('{"tipo":"lungo"}')[1])
        self.assertIn({"controllo": "manca x"}, self.esegui('{"tipo":"lungo"}', controllo="manca x")[1])

    def test_controllo_vuoto(self):
        """Se il pesante non risponde non si dice che ha controllato."""
        self.assertFalse([e for e in self.esegui('{"tipo":"lungo"}', controllo="")[1] if "controllo" in e])

    def test_ogni_modello_ha_il_suo_modo_di_non_ragionare(self):
        corpi = []

        class Finto(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                corpi.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                if corpi[-1]["max_tokens"] == 1:
                    return self.connection.close()  # come se il motore si fosse chiuso
                self.send_response(200)
                self.end_headers()
                if corpi[-1]["max_tokens"] == 2000:
                    for n in (1, 40):  # il motore ripete i conti a ogni pezzo: vale l'ultimo
                        self.wfile.write(b'data: {"choices": [{"delta": {"content": "a"}}], "timings": {"prompt_n": 7, "prompt_ms": 100, "predicted_n": %d, "predicted_ms": 2000, "predicted_per_second": 20.04}}\n\n' % n)
                if corpi[-1]["max_tokens"] == 2:
                    self.wfile.write(b'data: {"error": {"message": "The model produced output that does not match the expected peg-native format"}}\n\n')
                self.wfile.write(b"data: [DONE]\n\n")

            def log_message(self, *_):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Finto)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        m = app.Motore()
        m.porta = server.server_port
        qwen = next(x["id"] for x in CATALOGO if consigli.famiglia(x) == "Qwen4 35B")
        for nome, si, no in (("Qwen4 35B", "low", None), ("GLM-5.3-Flash", "low", "low"), ("Mistral Small 4", "high", "none")):
            m.ruoli = {"pesante": next(x["id"] for x in CATALOGO if consigli.famiglia(x) == nome)}
            for pensa, sforzo in ((True, si), (False, no)):
                list(m.chiedi("pesante", [], pensa=pensa))
                self.assertEqual(corpi[-1]["chat_template_kwargs"], {"enable_thinking": pensa, **({"reasoning_effort": sforzo} if sforzo else {})}, nome)
                self.assertEqual(corpi[-1]["thinking_budget_tokens"], 1000 if pensa else 0)  # al massimo un terzo della risposta
                self.assertEqual(corpi[-1]["max_tokens"], 3600 if (pensa, sforzo) == (False, "low") else 3000)  # chi ragiona sempre ha piu' posto
        m.ruoli = {"pesante": qwen}
        for sforzo, atteso in (("basso", (False, 0)), ("medio", (True, 1000)), ("alto", (True, 1500))):
            list(m.chiedi("pesante", [], pensa=True, sforzo=sforzo))
            self.assertEqual((corpi[-1]["chat_template_kwargs"]["enable_thinking"], corpi[-1]["thinking_budget_tokens"]), atteso)
        with tempfile.TemporaryDirectory() as t, mock.patch.object(utilizzo, "FILE", pathlib.Path(t) / "u.json"):
            self.assertEqual(list(m.chiedi("pesante", [], max_token=2000))[-1], ("fine", 20.0))
            m.chiedi("pesante", [], max_token=2000).__next__()  # fermata a meta': si conta lo stesso
            gc.collect()
            r, = utilizzo.elenco(str.upper)
            self.assertEqual((r["modello"], r["dove"], r["risposte"], r["letti"], r["scritti"], r["ultima"]), (qwen.upper(), "chat", 2, 14, 41, 20.0))
            utilizzo.FILE.write_text("rotto")
            self.assertEqual(utilizzo.elenco(str), [])
        for massimo, errore in ((1, "di colpo"), (2, "formato sbagliato")):
            with self.assertRaisesRegex(RuntimeError, errore):
                list(m.chiedi("pesante", [], max_token=massimo))

    def test_storia_corta(self):
        lunghi = [{"role": r, "content": "a" * 9000} for r in ("user", "assistant", "user")]
        self.assertEqual(len(app.recenti(lunghi)), 1)
        dopo_un_testo_lungo = [{"role": "user", "content": "scrivi"}, {"role": "assistant", "content": "a" * 9000}, {"role": "user", "content": "accorcialo"}]
        self.assertEqual(len(app.recenti(dopo_un_testo_lungo)), 3)

    def test_una_chat_lunga_non_cambia_inizio_a_ogni_domanda(self):
        """Se l'inizio cambia il modello rilegge tutto."""
        storia, inizi = [], []
        for n in range(60):
            storia += [{"role": "user", "content": f"{n} " + "a" * 500}, {"role": "assistant", "content": "b" * 500}]
            tenuti = app.recenti([*storia, {"role": "user", "content": "e poi?"}])
            self.assertLessEqual(sum(len(m["content"]) for m in tenuti), 16_500)
            self.assertEqual(tenuti[0]["role"], "user")
            inizi.append(tenuti[0]["content"][:3])
        self.assertLess(len(set(inizi)), 10)
        con_allegato = [{"role": r, "content": "a" * 1500} for r in ("user", "assistant") * 3] + [{"role": "user", "content": "c" * 10_000}]
        self.assertEqual(len(app.recenti(con_allegato)), 5)  # un allegato grande non fa dimenticare tutto

    def test_fermare_una_risposta_non_tocca_quella_dopo(self):
        """Il motore finto: la prima domanda resta appesa, la seconda risponde piano."""
        class Finto(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                for pezzo in ("a", "b", "c"):
                    self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": pezzo}}]}).encode() + b"\n\n")
                    self.wfile.flush()
                    time.sleep(.2)
                if corpo["model"] != "tagliata":
                    self.wfile.write(b"data: [DONE]\n\n")
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Finto)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        m, prima, seconda = app.Motore(), [], []
        m.porta = server.server_port
        una, due = m.chiedi("x", [], presa=prima), m.chiedi("x", [], presa=seconda)
        next(una)
        next(due)
        m.interrompi(prima)
        with self.assertRaises(RuntimeError):
            list(una)
        m.interrompi(prima)  # chi ha fermato la prima insiste finche' non e' finita
        self.assertEqual("".join(p for tipo, p in due if tipo == "testo"), "bc")
        self.assertEqual((prima, seconda), ([], []))
        with self.assertRaises(RuntimeError):  # una risposta tagliata non passa per intera
            list(m.chiedi("tagliata", []))

    def test_chat_troppo_fitta_riprova_con_meno_storia(self):
        viste = []

        def chiedi(ruolo, msg, **k):
            viste.append(len(msg))
            if len(msg) > 4:
                raise app.TroppoLungo("no")
            yield "testo", "ecco"
        storia = [{"role": r, "content": "1 2 3 " * 50} for r in ("user", "assistant") * 6] + [{"role": "user", "content": "e ora?"}]
        eventi = list(app.rispondi(storia, "pesante", {"pesante"}.__contains__, chiedi))
        self.assertIn({"testo": "ecco"}, eventi)
        self.assertLess(viste[-1], viste[0])
        with self.assertRaises(app.TroppoLungo):  # una domanda sola che non ci sta non si puo' accorciare
            list(app.rispondi([{"role": "user", "content": "1 " * 9000}], "pesante", {"pesante"}.__contains__, lambda *a, **k: (_ for _ in ()).throw(app.TroppoLungo("no"))))

    def test_cosa_si_scalda(self):
        """Deve leggere le stesse istruzioni della domanda vera, altrimenti il lavoro e' buttato."""
        tutti, visti = {"pesante", "scrittore"}.__contains__, {}

        def chiedi(ruolo, msg, **k):
            visti.setdefault(ruolo, msg)
            yield "testo", '{"tipo": "difficile"}'
        list(app.rispondi([{"role": "user", "content": "Ciao"}], "auto", tutti, chiedi, "chiamami Ada"))
        caldi = app.da_scaldare([], "auto", tutti, "chiamami Ada", "medio", True)
        self.assertEqual([c[0] for c in caldi], ["scrittore", "pesante", "scrittore"])
        for ruolo, msg, *_ in caldi[:2]:
            self.assertEqual(msg[:-1], visti[ruolo][:-1])
        self.assertEqual(len(app.da_scaldare([], "auto", tutti, "", "medio", False)), 1)
        self.assertEqual([c[0] for c in app.da_scaldare([], "veloce", tutti, "", "medio", True)], ["scrittore"])

    def test_vale_l_ultima_scelta(self):
        """Chi cambia idea mentre un modello si accende trova acceso l'ultimo che ha scelto, e un guasto si racconta."""
        partito, vai, fatti = threading.Event(), threading.Event(), []

        def finto(messaggi, modo, *_):
            fatti.append(modo)
            partito.set()
            vai.wait(5)
        with mock.patch.object(app, "riscalda", finto):
            primo = threading.Thread(target=app.scalda, args=([], "pesante", "", "medio"))
            primo.start()
            self.assertTrue(partito.wait(5))
            self.assertEqual(app.llama.stato({"pesante"}), "accende")
            for modo in ("auto", "veloce"):
                app.scalda([], modo, "", "medio")
            vai.set()
            primo.join(5)
        self.assertEqual((fatti, app.llama.avvio, app.llama.guasto), (["pesante", "veloce"], False, ""))
        with mock.patch.object(app, "riscalda", side_effect=RuntimeError("manca il motore")):
            app.scalda([], "auto", "", "medio")
        self.assertEqual((app.llama.stato({"pesante"}), app.llama.guasto), ("spento", "manca il motore"))
        app.llama.guasto = ""

    def test_la_spia_non_mente(self):
        """Acceso vuol dire in memoria: con poca RAM Advisor ne tiene uno solo, con tanta servono tutti."""
        m = app.Motore.__new__(app.Motore)
        m.risposte, m.avvio, m.caldi = 0, False, frozenset({"scrittore"})
        with mock.patch.object(app.Motore, "spento", lambda self: False):
            self.assertEqual((m.stato({"scrittore"}), m.stato({"scrittore", "pesante"}), m.stato({"scrittore", "pesante"}, False), m.stato({"pesante"}, False)),
                             ("acceso", "spento", "acceso", "spento"))

    def test_la_pagina_ha_tutto_quello_che_usa(self):
        """Ogni $("#x") dello script esiste nella pagina."""
        testo = (app.QUI / "pagina.html").read_text(encoding="utf-8")
        usati = set(re.findall(r'\$\("#([\w-]+)"', testo))
        self.assertGreater(len(usati), 80)
        self.assertEqual({i for i in usati if not i.endswith("-") and f'id="{i}"' not in testo and f'.id = "{i}"' not in testo}, set())


class Pagina(html.parser.HTMLParser):
    """I testi fermi della pagina, quelli che traduce all'apertura."""
    def __init__(self, testo):
        super().__init__()
        self.testi, self.codice = [], 0
        self.feed(testo)

    def handle_starttag(self, tag, attributi):
        self.codice += tag in ("style", "script")
        self.testi += [v for k, v in attributi if k in ("aria-label", "data-aiuto", "placeholder") and v]

    def handle_endtag(self, tag):
        self.codice -= tag in ("style", "script")

    def handle_data(self, testo):
        if not self.codice and testo.strip():
            self.testi.append(" ".join(testo.split()))


def frasi_js(js):
    """Le chiavi di ogni T`…`, anche una dentro l'altra."""
    fuori = []

    def frase(i):
        chiave, n = "", 0
        while js[i] != "`":
            if js[i] == "\\":
                chiave, i = chiave + {"n": "\n"}.get(js[i + 1], js[i + 1]), i + 2
            elif js.startswith("${", i):
                n += 1
                chiave, i = chiave + "{%d}" % n, valore(i + 2)
            else:
                chiave, i = chiave + js[i], i + 1
        return chiave, i + 1

    def valore(i):
        aperte = 1
        while aperte:
            c = js[i]
            if c in "\"'":
                i = re.compile(r"(?:\\.|[^\\%s])*" % c).match(js, i + 1).end()
            elif c == "`":
                i = frase(i + 1)[1]
                continue
            aperte += (c == "{") - (c == "}")
            i += 1
        return i
    for m in re.finditer(r"(?<![\w$])T`", js):
        fuori.append(frase(m.end())[0])
    return fuori


class AltreLingue(unittest.TestCase):
    """Le domande possono arrivare in quattro lingue: qui quello che decide il programma, senza modelli."""
    def test_la_nota_sull_italiano_solo_quando_serve(self):  # sempre presente, faceva rispondere in italiano a chi scriveva in inglese
        base = lambda t: app.base_di("", [{"role": "user", "content": t}])
        for t in ("Quanto fa 17 per 6?", "Moltiplica sette per otto"):
            self.assertIn("Italian", base(t))
        for t in ("What can I cook?", "Dame tres ideas", "Combien font 17 fois 6 ?", "Scrivi una lettera per mia madre", "What is the cost of 30 kWh per 100 km?"):
            self.assertNotIn("Italian", base(t))

    def test_documenti(self):
        for riempi, fatto, domanda, riassunto, risposta in (
            ("El arrendatario mantendrá la vivienda en buen estado. ", "La fianza es de dos meses, es decir 1.450 euros.", "¿Cuánto es la fianza?", "Resume este documento", "Son 1.450 euros, 2 meses [1]."),
            ("Le locataire maintient le logement en bon état. ", "Le dépôt de garantie est de deux mois, soit 1 450 euros.", "Quel est le dépôt de garantie ?", "Résume ce document", "1 450 euros, 2 mois [1]."),
            ("The tenant keeps the flat in good order. ", "The deposit is two months, that is 1,450 euros.", "How much is the deposit?", "Summarize this document", "1,450 euros, 2 months [1]."),
        ):
            testo = f"{riempi * 200}\n{fatto}\n{riempi * 200}"
            brani, come = documenti.cerca(domanda, [("c", testo)])
            self.assertEqual((come, any(fatto in b["testo"] for b in brani)), ("trovati", True), domanda)
            self.assertEqual(documenti.cerca(riassunto, [("c", testo)])[1], "sparsi")
            self.assertEqual(documenti.ritrova(risposta, [fatto]), (2, []))
        self.assertIsNone(documenti.TUTTO.search("What does my resume say about Java?"))

    def test_la_nota_resta_con_un_documento(self):
        messaggio = app.con_brani("Quanto fa 17 per 6?", [{"testo": "Il canone è di 100 euro.", "nome": "c", "dove": "pagina 1"}])
        self.assertIn("Italian", app.base_di("", [{"role": "user", "content": messaggio}]))

    def test_numeri_all_inglese(self):
        for scritta, fonte in (("1,450.00", "1,450"), ("1,450", "1450"), ("1450", "1,450"), ("1,450", "1,450.00")):
            self.assertEqual(documenti.ritrova(f"It is {scritta} dollars [1].", [f"It is {fonte} dollars."]), (1, []))
        self.assertEqual(documenti.ritrova("It is 1,460 [1].", ["It is 1,450."])[1], ["1,460"])
        self.assertEqual(list(documenti.cifre("1,234,567.89 e 1,350.50 e 1.450,50")), ["1234567.89", "1350.5", "1450.5"])
        self.assertEqual(conti.dimenticati("2450 * 0.18", "What is 18% of 2,450 dollars?"), [])
        self.assertEqual(conti.dimenticati("1350 * 0.18", "What is 18% of 2,450 dollars?"), ["2,450"])


class Lingue(unittest.TestCase):
    UGUALI = {"OverRam", "Chat", "Code", "Advisor", "OverRam Code", "RAM", "Italiano", "English", "Français", "Español", "len(numeri)", "…"}  # nomi e codice

    def test_ogni_testo_ha_le_sue_traduzioni(self):
        tutte = json.loads((app.QUI / "lingue.json").read_text(encoding="utf-8"))
        for chiave, traduzioni in tutte.items():
            self.assertEqual(len(traduzioni), 3, chiave)
            for t in traduzioni:
                self.assertTrue(t.strip(), chiave)
                self.assertEqual(sorted(re.findall(r"\{\d\}", t)), sorted(re.findall(r"\{\d\}", chiave)), chiave)
        testo = (app.QUI / "pagina.html").read_text(encoding="utf-8")
        chiavi = Pagina(testo).testi + frasi_js(testo[testo.rindex("<script>"):])
        self.assertGreater(len(chiavi), 600)
        self.assertEqual([k for k in chiavi if k not in tutte and k not in self.UGUALI and not re.match(r"[\d~(❯⏎]|[+−-]", k) and re.search(r"[^\W\d_]{2}", k)], [])

    def test_i_testi_del_programma_sono_tradotti(self):
        """Tutto quello che il programma dice (errori, note, domande) si trova in lingue.json, anche con dei valori dentro."""
        dette = {"ValueError", "RuntimeError", "SystemExit", "Sbaglio", "tr", "dice", "nota", "avviso_iniziale", "avvisa", "lavora", "esito", "permesso", "scegli", "azione"}
        mancano, viste = [], 0
        for f in ("app.py", "archivio.py", "codice_pagina.py", "finestra.py", "web.py", "overram_code.py", "schermo.py"):
            for n in ast.walk(ast.parse((app.QUI / f).read_text(encoding="utf-8"))):
                if not isinstance(n, ast.Call) or getattr(n.func, "id", getattr(n.func, "attr", "")) not in dette:
                    continue
                pezzi = [v for a in [*n.args, *(k.value for k in n.keywords)] for v in ([a.body, a.orelse] if isinstance(a, ast.IfExp) else a.elts if isinstance(a, ast.List) else [a])]
                for a in pezzi[1:] if getattr(n.func, "id", "") == "Sbaglio" else pezzi:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        detto = a.value
                    elif isinstance(a, ast.JoinedStr):
                        detto = "".join(v.value if isinstance(v, ast.Constant) else "7" for v in a.values)
                    else:
                        continue
                    if "scelto 7" in detto or f == "overram_code.py" and getattr(n.func, "id", "") == "ValueError":  # due frasi in una; quello che si dice solo al modello
                        continue
                    if re.search(r"[^\W\d_]{3}", detto) and detto not in ("ambra", "rosso", "tenue"):
                        viste += 1
                        if lingua.tr(detto, "en") == detto and detto not in self.UGUALI:
                            mancano.append((f, n.lineno, detto))
        self.assertGreater(viste, 130)
        self.assertEqual(mancano, [])
        for m in CATALOGO:
            self.assertNotEqual(lingua.tr(m["per"], "fr"), m["per"])

    def test_le_frasi_composte(self):
        self.assertEqual(lingua.tr("3 righe aggiunte e 1 riga tolta", "en"), "3 lines added and 1 line removed")
        self.assertEqual(lingua.tr("La conversazione è troppo lunga per il modello. Ricomincia con /nuova.", "es"), "La conversación es demasiado larga para el modelo. Empieza de nuevo con /nuova.")
        self.assertEqual(lingua.tr("Modifico Modelli?", "en"), "Edit Modelli?")  # il nome di una cartella resta il suo
        self.assertEqual(lingua.tr("rm -rf file", "en"), "rm -rf file")
        self.assertEqual(lingua.tr("Leggo", "it"), "Leggo")

    def test_la_lingua_scelta_vince_su_quella_del_sistema(self):
        self.assertEqual(lingua.scelta("fr-CA,fr;q=0.9,en;q=0.8"), "fr")
        self.assertEqual(lingua.scelta("de-DE,de;q=0.9"), "en")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(lingua, "SCELTA", pathlib.Path(t) / "lingua.txt"):
            lingua.scegli("es")
            self.assertEqual(lingua.scelta("fr-FR"), "es")
            with self.assertRaises(ValueError):
                lingua.scegli("../x")


if __name__ == "__main__":
    unittest.main()
