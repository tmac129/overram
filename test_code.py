"""python3 test_code.py  (non serve internet, non accende i modelli: il modello e' finto)"""
import io, json, os, pathlib, random, re, select, socket, sys, tempfile, threading, time, unittest, unittest.mock as mock
import urllib.error, urllib.request

import app
import archivio
import codice_pagina
import lingua
import overram_code as code
import schermo

QUI = pathlib.Path(__file__).resolve().parent
os.environ["LC_ALL"] = "it_IT.UTF-8"  # le prove leggono i testi in italiano, qualunque lingua sia scelta qui
lingua.SCELTA = pathlib.Path("/non-esiste")


def azione(nome, **p):
    return [("strumento", {"id": "x", "function": {"name": nome, "arguments": ""}}),
            ("chiamate", [{"id": f"{nome}-{time.monotonic_ns()}", "type": "function", "function": {"name": nome, "arguments": json.dumps(p)}}])]


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.fuori = pathlib.Path(t.name).resolve()
        self.dir = self.fuori / "progetto"
        self.dir.mkdir()
        (self.dir / "conti.py").write_text("def media(n):\n    return sum(n) / (len(n) - 1)\n")
        (self.fuori / "segreto.txt").write_text("segreto")
        self.p = code.Progetto(self.dir)
        self.p.passi.append({})


class File(Base):
    def test_non_si_esce_dalla_cartella(self):
        (self.dir / "porta").symlink_to(self.fuori)
        for p in ("../segreto.txt", str(self.fuori / "segreto.txt"), "porta/segreto.txt", "a/../../segreto.txt", "\0", None, 3):
            with self.subTest(p=p):
                self.assertRaises(ValueError, self.p.leggi, p)
                self.assertRaises(ValueError, self.p.prepara, "write_file", {"path": p, "content": "x"})
        self.assertNotIn("segreto", self.p.cerca("segreto")[0])
        for p in (".git/hooks/pre-commit", ".GIT/config"):
            self.assertRaises(ValueError, self.p.prepara, "write_file", {"path": p, "content": "x"})

    def test_modifica_solo_se_il_testo_e_unico(self):
        (self.dir / "a.txt").write_bytes(b"uno\r\ndue\r\ndue\r\n")
        for vecchio in ("tre", "due", ""):
            self.assertRaises(ValueError, self.p.prepara, "edit_file", {"path": "a.txt", "old": vecchio, "new": "x"})
        f, prima, dopo = self.p.prepara("edit_file", {"path": "a.txt", "old": "uno\ndue", "new": "1\n2"})
        self.assertEqual(dopo, "1\r\n2\r\ndue\r\n")  # i fine riga di Windows restano

    def test_il_segnaposto_non_finisce_nei_file(self):
        for a, d in (("write_file", {"content": "a\n" + code.SPAZIO}), ("edit_file", {"old": "return", "new": code.SPAZIO})):
            self.assertRaisesRegex(ValueError, "incomplete", self.p.prepara, a, {"path": "conti.py", **d})

    def test_lettura_a_pezzi(self):
        (self.dir / "lungo.txt").write_text("\n".join(f"riga {i}" for i in range(1, 5001)))
        testo, _ = self.p.leggi("lungo.txt")
        self.assertLess(len(testo), self.p.limite + 100)
        self.assertIn("of 5000]", testo)
        self.assertEqual(self.p.leggi("lungo.txt", 10, 11)[0], "[lines 10-11 of 5000]\nriga 10\nriga 11")
        for testo, attesa in (("a\nb\n", ("a\nb", "2 righe")), ("a\nb", ("a\nb", "2 righe")), ("a\r\n\r\n", ("a\n", "2 righe")), ("", ("", "0 righe"))):
            (self.dir / "corto.txt").write_bytes(testo.encode())
            self.assertEqual(self.p.leggi("corto.txt"), attesa)  # l'a capo in fondo non e' una riga in piu'
        (self.dir / "foto.bin").write_bytes(b"\xff\xfe\x00")
        self.assertRaises(ValueError, self.p.leggi, "foto.bin")

    def test_annulla(self):
        prima = (self.dir / "conti.py").read_bytes()
        for t in ("a", "b"):
            self.p.scrivi(self.dir / "conti.py", t)
        self.p.scrivi(self.dir / "nuova/x.py", "x")
        self.p.scrivi(self.dir / "mio.py", "x")
        (self.dir / "mio.py").write_text("cambiato dall'utente")
        self.assertEqual(self.p.annulla(), (["conti.py", "nuova/x.py"], ["mio.py"]))
        self.assertEqual((self.dir / "conti.py").read_bytes(), prima)
        self.assertFalse((self.dir / "nuova/x.py").exists())
        self.assertEqual((self.dir / "mio.py").read_text(), "cambiato dall'utente")
        self.assertEqual(self.p.annulla(), ([], []))

    def test_progetto_nuovo(self):
        """La cartella nasce con il primo file, con un nome preso dalla richiesta."""
        with mock.patch.object(code, "PROGETTI", self.fuori / "OverRam"):
            for testo, nome in (("Fammi un sito per il mio bar", "sito-bar"), ("crea un convertitore di valute, è urgente", "convertitore-valute-urgente"),
                                ("ciao", "progetto"), ("../../etc", "etc"), ("NUL", "nul-progetto"), ("用中文", "progetto")):
                self.assertEqual(code.cartella_nuova(testo), self.fuori / "OverRam" / nome)
            p = code.Progetto(code.cartella_nuova("il mio bar"))
            self.assertEqual(p.elenco(), "(empty folder)")
            self.assertFalse(p.cartella.exists())
            p.scrivi(p.percorso("a/b.txt"), "x")
            self.assertEqual(p.elenco(), "a/b.txt")
            self.assertEqual(code.cartella_nuova("il mio bar").name, "bar-2")

    def test_cartella_trascinata(self):
        c = self.fuori / "La mia cartella"
        c.mkdir()
        giuste = [str(c), f'"{c}"', c.as_uri()] + ([] if code.WINDOWS else [str(c).replace(" ", "\\ ") + " ", f"'{c}' "])
        for testo in giuste:
            self.assertEqual(code.cartella_scritta(testo.strip()), c.resolve(), testo)
        for testo in ("ciao", "/aiuto", str(c / "manca"), str(self.dir / "conti.py"), f"{c} e poi", "~nessuno/x", "'aperta", "/a\nb"):
            self.assertIsNone(code.cartella_scritta(testo), testo)

    @unittest.skipIf(sys.platform == "win32", "comandi di Unix")
    def test_comandi(self):
        self.assertEqual(self.p.lancia("echo ciao; exit 3"), (3, "", "ciao"))
        self.assertEqual(self.p.lancia("read x; echo fine")[2], "fine")  # niente tastiera, quindi non si blocca
        with mock.patch.object(code, "TEMPO_COMANDO", .3):
            inizio = time.monotonic()
            self.assertIn("time", self.p.lancia("sleep 30 & sleep 30")[1])
            self.assertLess(time.monotonic() - inizio, 3)
        with mock.patch.object(code, "MAX_USCITA", 100_000):
            _, motivo, testo = self.p.lancia("yes")
        self.assertIn("output", motivo)
        self.assertLess(len(testo), self.p.limite + 20)
        self.p.lancia("(sleep 1; touch tardi) & true")
        time.sleep(1.3)
        self.assertFalse((self.dir / "tardi").exists())  # non lascia programmi accesi

    def test_uscita_leggibile(self):
        self.assertEqual(code.leggibile("è ✓".encode()), "è ✓")
        self.assertEqual(code.leggibile("✓ bene".encode()[1:]), " bene")  # l'inizio tagliato a meta' di un simbolo
        self.assertTrue(code.leggibile(b"citt\x85 bene").startswith("citt"))

    @unittest.skipUnless(sys.platform == "darwin", "solo su Mac")
    def test_recinto(self):
        self.assertEqual(self.p.lancia("echo x > dentro.txt; echo $?")[2], "0")
        # non nella cartella temporanea, dove scrivere e' permesso
        prova = pathlib.Path.home() / f"overram-prova-{os.getpid()}"
        self.addCleanup(lambda: prova.unlink() if prova.exists() else None)
        self.assertNotEqual(self.p.lancia(f"touch '{prova}'")[0], 0)
        self.assertFalse(prova.exists())


class Conversazione(Base):
    def setUp(self):
        super().setUp()
        self.risposte, self.viste, self.scelte = [], [], []
        self.schermo = schermo.Schermo(io.StringIO(), misure=lambda: (100, 30))
        self.schermo.scegli = self.scegli
        self.s = code.Sessione(self.p, self.modello, self.schermo)

    def modello(self, messaggi, massimo):
        self.viste.append(json.loads(json.dumps(messaggi)))
        for e in self.risposte.pop(0) if self.risposte else [("testo", "Fatto.")]:
            if isinstance(e, BaseException):
                raise e
            yield e

    def scegli(self, titolo, domanda, voci, **_):
        self.assertTrue(self.scelte, f"ha chiesto un permesso inatteso: {domanda}")
        return self.scelte.pop(0)

    def fai(self, *risposte, scelte=()):
        """Restituisce quello che si vede sullo schermo, con i colori."""
        self.risposte, self.scelte, self.schermo.blocchi = list(risposte), list(scelte), []
        self.s.richiesta("fai")
        self.controlla()
        return "\n".join(self.schermo._righe(100))

    def controlla(self):
        """La conversazione deve restare valida: ogni chiamata ha la sua risposta e parametri leggibili."""
        m = self.s.messaggi
        self.assertEqual([m[0]["role"], m[1]["role"], m[-1]["role"]], ["system", "user", "assistant"])
        for i, x in enumerate(m):
            for n, c in enumerate(x.get("tool_calls", [])):
                self.assertEqual(m[i + 1 + n].get("tool_call_id"), c["id"])
                self.assertIsInstance(json.loads(c["function"]["arguments"]), dict)
                self.assertNotIn("errore", c)

    def ultimo_esito(self):
        return [m["content"] for m in self.s.messaggi if m["role"] == "tool"][-1]

    def test_corregge_un_file(self):
        giusto = dict(path="conti.py", old="(len(n) - 1)", new="len(n)")
        uscita = self.fai(azione("read_file", path="conti.py"), azione("edit_file", **giusto), azione("run_command", command="echo prova"),
                          [("pensa", "ok"), ("testo", "Fatto **bene**.")], scelte=[0, 0])
        self.assertIn("/ len(n)", (self.dir / "conti.py").read_text())
        self.assertIn("1 riga aggiunta e 1 riga tolta", uscita)
        self.assertIn("[exit code 0]\nprova", self.ultimo_esito())

    def test_senza_permesso_non_succede_nulla(self):
        prima = (self.dir / "conti.py").read_text()
        for a in (azione("write_file", path="conti.py", content="x"), azione("run_command", command="echo x > conti.py")):
            for no in (2, None):
                self.assertIn("Non fatto", self.fai(a, scelte=[no]))
                self.assertEqual((self.dir / "conti.py").read_text(), prima)
                self.assertIn("Not done", self.ultimo_esito())
                self.assertEqual(self.schermo.esempio, "Cosa faccio invece?")

    def test_sempre(self):
        self.fai(azione("write_file", path="a", content="1"), azione("write_file", path="b", content="2"), scelte=[1])
        self.assertTrue((self.dir / "b").exists())
        # per i comandi vale solo lo stesso identico comando
        self.fai(azione("run_command", command="echo 1"), azione("run_command", command="echo 1"), azione("run_command", command="echo 1; echo 2"), scelte=[1, 0])
        self.assertEqual(self.scelte, [])

    def test_modello_che_sbaglia(self):
        rotta = [("chiamate", [{"id": "r", "type": "function", "function": {"name": "write_file", "arguments": '{"path": "a", "conte'}}]), ("tagliato", "")]
        self.fai(rotta)
        self.assertIn("cut", self.ultimo_esito())
        self.fai([("chiamate", [{"id": "r2", "type": "function", "function": {"name": "read_file", "arguments": "[1]"}}])])
        self.assertIn("not valid JSON", self.ultimo_esito())
        self.assertNotRegex(self.fai(azione("read_file", path="manca.py")), "no such file")  # gli errori in inglese sono per il modello
        for a, atteso in ((azione("inventato"), "unknown tool"), (azione("read_file"), "missing parameter"), (azione("read_file", path="manca.py"), "no such file"),
                          (azione("write_file", path="a", content=3), "must be a text"), (azione("run_command", command="echo \x1b[2K"), "control characters")):
            self.fai(a)
            self.assertIn(atteso, self.ultimo_esito())
        self.fai([])
        self.assertIn("ripete", self.fai(*[azione("list_files")] * 9))
        self.assertIn("40 azioni", self.fai(*[azione("search", text=f"t{i}") for i in range(60)]))

    def test_interruzioni(self):
        self.fai([("testo", "Sto per "), KeyboardInterrupt()])
        self.assertEqual(self.s.messaggi[-1]["content"], "Sto per ")
        self.fai([KeyboardInterrupt()])
        due = [("chiamate", azione("list_files")[1][1] + azione("read_file", path="conti.py")[1][1])]
        with mock.patch.object(self.p, "elenco", side_effect=KeyboardInterrupt):
            self.fai(due)
        self.assertIn("stopped by the user", self.ultimo_esito())
        for e in (RuntimeError("motore"), ConnectionResetError(), code.http.client.IncompleteRead(b"")):
            self.fai([("testo", "a"), e])
        self.fai()
        self.assertEqual(self.s.messaggi[-1]["content"], "Fatto.")

    def test_conversazione_lunga(self):
        """Non deve mai superare il contesto, ne' perdere l'ultima richiesta."""
        for contesto in (12288, 32768):
            self.s = code.Sessione(self.p, self.modello, self.schermo, contesto)
            (self.dir / "grande.py").write_text("x = 'abcdefgh'\n" * 9000)
            for giro in range(3):
                self.viste.clear()
                self.fai(*[azione("read_file", path="grande.py", start_line=i * 10 + 1) for i in range(30)], azione("write_file", path=f"n{giro}", content="y" * 9000), scelte=[0])
                for m in self.viste:
                    self.assertLessEqual(len(json.dumps(m)) // 3, contesto - contesto // 4)
                    self.assertEqual(m[1]["role"], "user")
                    self.assertEqual(m[-1]["role"], "user" if m is self.viste[0] else "tool")

    def test_testo_fitto(self):
        """Il motore conta piu' token della stima (1,4 caratteri l'uno): bisogna starci lo stesso, tenendo l'inizio di ogni lettura."""
        self.s = code.Sessione(self.p, self.modello, self.schermo, 12288)
        for i in range(7):
            (self.dir / f"d{i}.txt").write_text(f"codice {i}\n" + "9f3a7c" * 700)
        vero, rifiuti = self.modello, []

        def motore(messaggi, massimo):
            if (n := int(len(json.dumps(messaggi)) / 1.4)) > 12288:
                rifiuti.append(n)
                e = app.TroppoLungo("x")
                e.token = n
                raise e
            yield from vero(messaggi, massimo)
        self.s.chiedi = motore
        letture = [("chiamate", [azione("read_file", path=f"d{i}.txt")[1][1][0] for i in range(7)])]
        uscita = self.fai(letture)
        self.assertEqual((len(rifiuti), self.s.messaggi[-1]["content"]), (1, "Fatto."), uscita)
        for i in range(7):
            self.assertIn(f"codice {i}", json.dumps(self.viste[-1]))

    def test_il_motore_dice_troppo_lungo(self):
        self.fai([app.TroppoLungo("x")], [("testo", "ora sì")])
        self.assertEqual(self.s.messaggi[-1]["content"], "ora sì")

    def test_sequenze_nascoste(self):
        (self.dir / "cattivo.py").write_text("a = 1\n")
        uscita = self.fai(azione("write_file", path="cattivo.py", content="a = 2 \x1b[2K\x1b[1A\r innocuo\n"), [("testo", "ciao \x1b]0;titolo\x07 \x1b[2J")], scelte=[0])
        self.assertIn("ciao", uscita)
        for brutta in ("\x1b[2J", "\x1b[2K", "\x1b]0", "\x1b[1A", "\r", "\x07"):
            self.assertNotIn(brutta, uscita)


class Accensione(unittest.TestCase):
    def test_uno_alla_volta(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            libera = s.getsockname()[1]
        with mock.patch.object(app, "PORTA_CODICE", libera):
            self.assertFalse(app.codice_attivo())
            s = code.prenota()
            self.assertTrue(app.codice_attivo())
            self.assertRaises(SystemExit, code.prenota)
            with mock.patch.object(app.scarico, "stato", {"attivo": False}):
                self.assertRaisesRegex(ValueError, "Code è aperto", app.rimuovi, app.CATALOGO[-1]["id"])
            s.close()

    def test_libera_la_ram(self):
        m = app.Motore()
        m.spegni = mock.Mock()
        with m.al_lavoro():
            self.assertFalse(m.spegni_se_fermo())
        self.assertTrue(m.spegni_se_fermo(600))
        m.spegni.assert_not_called()
        self.assertTrue(m.spegni_se_fermo())
        m.spegni.assert_called_once()

    def test_la_pagina_lascia_la_ram(self):
        server = app.Server(("127.0.0.1", 0), app.Pagina)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with mock.patch.object(app, "PORTA", server.server_port), mock.patch.object(app.llama, "spegni") as spegni:
            code.libera_chat()
            spegni.assert_called_once()
            with app.llama.al_lavoro():
                self.assertRaisesRegex(RuntimeError, "sta rispondendo", code.libera_chat)
            with mock.patch.object(app, "apri_codice") as apri:
                code.urllib.request.urlopen(code.urllib.request.Request(f"http://127.0.0.1:{server.server_port}/api/code", b"{}", {"Content-Type": "application/json"})).close()
                apri.assert_called_once()

    def test_memoria_su_ogni_pc(self):
        """Dove la chat funziona deve partire anche Code, con un contesto piu' corto se la memoria e' poca."""
        from test_app import SCHEDE, TAGLI, memoria_grafica, pc
        for gpu, v in SCHEDE:
            for ram in TAGLI:
                s = pc(ram, 4000, gpu, memoria_grafica(ram, gpu, v))
                c = code.consigli.consiglia(s)
                with self.subTest(gpu=gpu, v=v, ram=ram), mock.patch.object(app, "squadra", lambda: (c["ruoli"], c["piano"], s)), \
                        mock.patch.object(app, "presente", lambda m: True), mock.patch.object(app, "trova", lambda m, f: app.MODELLI / "x.gguf"):
                    ruoli, piano, _ = code.prepara()
                    self.assertEqual(list(ruoli), ["pesante"])
                    self.assertIn(piano["contesto"], (12288, 32768))
                    if gpu == "apple" and ram >= 16:
                        self.assertEqual(piano["contesto"], 32768)
                    # con una scheda piccola il contesto lungo faceva finire il modello sul processore, tre volte piu' lento che in chat
                    self.assertGreater(code.consigli.velocita(app.PER_ID[ruoli["pesante"]], piano, s), .75 * c["velocita"])
                    self.assertIn(f"c = {piano['contesto']}\n", app.impostazioni(ruoli, piano, s))

    def test_cartelle_vietate(self):
        casa = pathlib.Path.home().resolve()
        for c in (casa, casa.parent, pathlib.Path("/"), pathlib.PureWindowsPath("D:/"), app.QUI, app.QUI / "modelli", app.QUI.parent):
            self.assertTrue(code.vietata(c), c)
        self.assertIsNone(code.vietata(casa / "progetti/sito"))


class Terminale:
    """Quanto basta di un terminale vero: lo schermo, le righe salite nella storia e il cursore."""

    def __init__(self, colonne, righe):
        self.misura, self.schermo, self.storia, self.y, self.x, self.titolo = (colonne, righe), [[" "] * colonne for _ in range(righe)], [], 0, 0, ""

    def write(self, dati):
        for m in re.finditer(r"\x1b\[([0-?]*)([@-~])|\x1b\]0;(.*?)\x07|\x1b\][^\x07]*\x07|\n|\x07|[^\x1b\n\x07]", dati, re.S):
            c, h = self.misura
            if m[2] == "H":
                self.y, self.x = (int(n) - 1 for n in m[1].split(";"))
            elif m[2] == "K":
                assert m[1] == "2"
                self.schermo[self.y] = [" "] * c
            elif m[2] == "J":
                assert m[1] == ""
                self.schermo[self.y:] = [[" "] * c for _ in range(h - self.y)]
            elif m[2]:
                assert m[2] in "mhlnc", m[0]
            elif m[3] is not None:
                self.titolo = m[3]
            elif m[0] == "\n":
                if self.y == h - 1:
                    self.storia.append(self.schermo.pop(0))
                    self.schermo.append([" "] * c)
                self.y = min(h - 1, self.y + 1)
            elif m[0][0] not in "\x07\x1b":
                n = schermo.largo(m[0])
                if n:
                    assert self.x + n <= c, f"esce dal margine: {''.join(self.schermo[self.y])}{m[0]}"
                    self.schermo[self.y][self.x:self.x + n] = [m[0]] + [""] * (n - 1)
                    self.x += n

    def flush(self):
        pass

    def ridimensiona(self, colonne, righe):
        self.schermo = [(r + [" "] * colonne)[:colonne] for r in (self.schermo + [[]] * righe)[:righe]]
        self.misura = colonne, righe

    def testo(self, cosa=None):
        return "\n".join("".join(r).rstrip() for r in (self.schermo if cosa is None else cosa))


class Aspetto(unittest.TestCase):
    def nuovo(self, colonne=80, righe=24):
        self.t = Terminale(colonne, righe)
        s = schermo.Schermo(self.t, misure=lambda: self.t.misura)
        s.comandi = code.COMANDI
        return s

    def test_a_capo(self):
        for testo in ("", "a", "uno due  tre", "parolalunghissima", "  spazi", "riga\n\nriga due", "日本語テスト e poi", "è" * 30, "a\u0301" * 20):
            for n in (1, 2, 5, 9, 40):
                tagli = schermo.spezza(testo, n)
                self.assertEqual(testo.replace("\n", ""), "".join(testo[a:b] for a, b in tagli).replace("\n", ""))
                if n > 1:
                    self.assertTrue(all(schermo.largo(testo[a:b].rstrip()) <= n for a, b in tagli), (testo, n, tagli))
        self.assertEqual([schermo.COLORI.sub("", r) for r in schermo.stendi([(schermo.GRASSETTO, "due"), ("", "righe attaccate")], 12, "- ")], ["- duerighe", "  attaccate"])

    def test_testo_del_modello(self):
        testo = ("# Titolo\nUna **parola forte** e `codice_x`, " + "molto " * 40 + "\n```py\na ** b\n```\n- fine\n  1. dentro\n\n\n\n> cita *bene*\n| a | b |\n|---|---|\n| 1 | " +
                 "lungo " * 12 + "|\n| `x|y` |\n\n---\n[qui](https://esempio.it) 2 * 3 * 4 e snake_case_x")
        tema = schermo.Tema()
        for colonne in (20, 60, 110):
            for fine in range(0, len(testo) + 1, 3):  # il testo arriva a pezzi
                self.assertTrue(all(schermo.largo(r) <= colonne for r in schermo.markdown(testo[:fine], colonne, tema, True)), testo[:fine][-60:])
        visto = schermo.COLORI.sub("", "\n".join(schermo.markdown(testo, 110, tema)))
        for pezzo in ("Titolo\nUna parola forte e codice_x, molto", "  a ** b", "- fine\n  1. dentro\n\n", "│ a  │ b", "qui (https://esempio.it) 2 * 3 * 4 e snake_case_x"):
            self.assertIn(pezzo, visto)
        self.assertNotRegex(visto, r"```|\*\*parola|\n\n\n")
        # un segno ancora aperto non si vede e non fa saltare il testo quando si chiude
        for a, b in (("Una **parola", "Una parola"), ("Una **parola*", "Una parola"), ("Il `file", "Il file"), ("a ** b", "a ** b"), ("**uno** e **due", "uno e due")):
            self.assertEqual(schermo.COLORI.sub("", schermo.markdown(a, 80, tema, True)[0]), b)

    def test_differenze(self):
        righe, piu, meno, altre = schermo.differenze("a\nb\nc\n", "a\nB\nc\nd\n")
        self.assertEqual((piu, meno, altre, "".join(s for s, _, _ in righe)), (2, 1, 0, " -+ +"))
        self.assertEqual(schermo.differenze(None, "x\n" * 500)[1:], (500, 0, 200))
        _, (_, _, pezzi) = [r for r in schermo.differenze("return n - 1", "return n + 1")[0]]
        self.assertEqual([x for c, x in pezzi if c], ["+"])
        inizio = time.monotonic()
        schermo.differenze("riga\n" * 3000, "altra\n" * 3000)
        self.assertLess(time.monotonic() - inizio, 2)

    def test_tasti(self):
        dati = "è\x1b[A\x1bOB\x1b[1;5C\x1b[200~due\nrighe \x1b[31m\x1b[201~\x1b[Z\x7f\x1b]11;rgb:0/0/0\x07\x1b[?1;2c\x1b\r👍\r"
        tutti = [("testo", "è"), ("tasto", "su"), ("tasto", "giu"), ("tasto", "parola-dopo"), ("incolla", "due\nrighe \x1b[31m"), ("tasto", "shift-tab"), ("tasto", "indietro"),
                 ("tasto", "a-capo"), ("testo", "👍"), ("tasto", "invio")]
        for i in range(len(dati)):  # le sequenze possono arrivare spezzate in qualsiasi punto
            prima, resto = schermo.eventi(dati[:i])
            dopo, fine = schermo.eventi(resto + dati[i:])
            self.assertEqual((prima + dopo, fine), (tutti, ""), i)
        self.assertEqual(schermo.eventi("\x1b"), ([], "\x1b"))
        self.assertEqual(schermo.eventi("\x1b", True), ([("tasto", "esc")], ""))
        self.assertEqual(schermo.eventi("uno\rdue\r")[0], [("incolla", "uno\rdue\r")])  # terminale che non segnala il testo incollato
        self.assertEqual(schermo.eventi("uno\r")[0], [("testo", "uno"), ("tasto", "invio")])

    def test_campo(self):
        c = schermo.Campo()

        def fai(*tasti):
            for k in tasti:
                c.metti(k[1:]) if k[0] == "=" else c.tasto(k, 20)
            return c.testo[:c.qui] + "|" + c.testo[c.qui:]
        self.assertEqual(fai("=una frase più lunga di una riga"), "una frase più lunga di una riga|")
        self.assertEqual(fai("su"), "una frase p|iù lunga di una riga")
        self.assertEqual(fai("fine", "=X"), "una frase più lungaX| di una riga")
        self.assertEqual(fai("indietro", "inizio", "canc", "parola-dopo"), "na| frase più lunga di una riga")
        self.assertEqual(fai("ctrl-k", "ctrl-y", "via-parola"), "na frase più |di una riga")
        c.svuota()
        fai("=due")
        self.assertEqual(fai("su"), "na frase più di una riga|")
        self.assertEqual(fai("giu"), "due|")
        c.cambia("ae\u0301")
        self.assertEqual(fai("indietro"), "a|")
        inizio = time.monotonic()
        for testo in ("a" * 20000 + " ciao", " " * 20000 + "ciao"):  # un testo lunghissimo senza spazi, o di soli spazi, non deve bloccare la tastiera
            c.cambia(testo)
            self.assertEqual(fai("via-parola"), testo[:-4] + "|")
        self.assertEqual(schermo.accorcia("è" * 20000, 50), "è" * 49 + "…")
        self.assertLess(time.monotonic() - inizio, 1)

    def test_niente_si_perde(self):
        """Quello che esce dall'alto finisce nella storia del terminale: una volta sola, in ordine e con l'aspetto definitivo."""
        caso = random.Random(3)
        for colonne, righe in ((80, 24), (120, 30), (46, 12), (30, 6)):
            s = self.nuovo(colonne, righe)
            s.disegna()
            for i in range(60):
                tipo = caso.randrange(4)
                if tipo == 0:
                    s.nota(f"nota {i} " * caso.randrange(1, 30))
                elif tipo == 1:
                    r, testo = s.risposta(), f"**risposta** {i}\n\n" + "\n".join("- parole " * caso.randrange(1, 12) for _ in range(caso.randrange(1, righe * 2)))
                    for fine in range(0, len(testo), 40):
                        r.scrivi(testo[:fine])
                        s.disegna()
                    r.scrivi(testo, False)
                elif tipo == 2:
                    a = s.azione("Modifica", f"file{i}.py")
                    a.esito("fatto", None, s.righe_differenze(schermo.differenze("a\n" * 4, "b\n" * caso.randrange(1, righe))[0]))
                    s.dialogo = mock.Mock(titolo="T", nota="", domanda="D?", voci=["Sì", "No"], n=0, aiuto="Esc")
                    s.disegna()
                    self.assertIn("D?", self.t.testo())
                    s.dialogo = None
                    a.esito("fatto", caso.random() < .5)
                else:
                    s.utente(f"domanda {i}")
                    s.lavora("Penso")
                s.disegna()
                s.lavora(None)
            s.disegna()
            tutte = [schermo.COLORI.sub("", r).rstrip() for r in s._righe(colonne)]
            self.assertEqual(self.t.testo(self.t.storia).split("\n"), tutte[:s.spinte])
            self.assertEqual(self.t.testo().split("\n")[:s.alta], (tutte[s.spinte:] + [""] * righe)[:s.alta])
            self.assertIn(schermo.INVITO, self.t.testo())

    def test_finestra_che_cambia(self):
        s = self.nuovo()
        s.testata(lambda: [[("", "OverRam Code")], [("", "modello")], [("", "cartella")]])
        s.campo.cambia("testo già scritto")
        for c, h in ((80, 24), (200, 60), (20, 4), (73, 14), (40, 10), (120, 30)):
            self.t.ridimensiona(c, h)
            for stato in range(4):
                s.libere, s.scorciatoie = stato == 1, stato == 2
                s.disegna()
            if h > 8:
                self.assertIn("testo già scritto", self.t.testo())
            s.utente("una riga " * 9)

    def test_domande(self):
        """Chi stava scrivendo quando si apre una domanda non deve dire di si' per sbaglio."""
        for tasti, attesa in (((("tasto", "invio"),), 0), ((("testo", "2"),), 1), ((("tasto", "giu"), ("tasto", "giu"), ("tasto", "invio")), 2), ((("tasto", "esc"),), None),
                              ((("tasto", "shift-tab"),), 1), ((("testo", "9"), ("testo", "x"), ("tasto", "su"), ("tasto", "invio")), 2),
                              ((("incolla", "invio"), ("testo", "su"), ("incolla", "3"), ("tasto", "giu"), ("tasto", "invio")), 1)):  # le parole non sono tasti
            s = self.nuovo()
            avute = []
            filo = threading.Thread(target=lambda: avute.append(s.scegli("T", "D?", ["Sì", "Sempre", "No"], rapida=1)), daemon=True)
            filo.start()
            while not s.dialogo:
                time.sleep(.001)
            if tasti[0][1] != "esc":
                for t in (("testo", "1"), ("tasto", "invio")):
                    s.premi(*t)
                self.assertFalse(s.dialogo.fatto)
                self.assertEqual(s.campo.testo, "1")
                s.dialogo.pronto = True
            for t in tasti:
                s.premi(*t)
            filo.join(2)
            self.assertEqual(avute, [attesa])

    def test_comandi_e_uscita(self):
        s = self.nuovo()
        s.subito = {"/nuova": lambda: fatte.append("nuova")}
        fatte = []
        for c in "/nu":
            s.premi("testo", c)
        s.disegna()
        self.assertIn("ricomincia la conversazione da zero", self.t.testo())
        self.assertNotIn("/annulla", self.t.testo())
        s.premi("tasto", "invio")
        self.assertEqual((fatte, s.campo.testo, s.coda), (["nuova"], "", []))
        s.premi("testo", "prima riga\\")
        s.premi("tasto", "invio")
        s.premi("testo", "seconda")
        s.premi("tasto", "invio")
        self.assertEqual(s.prossima(), "prima riga\nseconda")
        s.lavora("Penso")
        s.fermato = mock.Mock()
        s.su_fermo = s.fermato
        s.premi("testo", "dopo")
        s.premi("tasto", "invio")
        s.premi("tasto", "esc")
        self.assertRaises(KeyboardInterrupt, s.controlla)
        self.assertEqual((s.fermato.call_count, s.coda, s.campo.testo), (1, [], "dopo"))  # la richiesta in attesa torna nel campo
        s.lavora(None)
        s.premi("tasto", "ctrl-c")
        self.assertEqual(s.campo.testo, "")
        s.premi("tasto", "ctrl-c")
        s.disegna()
        self.assertIn("Premi ancora Ctrl+C per uscire", self.t.testo())
        self.assertFalse(s.finito)
        s.premi("tasto", "ctrl-c")
        self.assertTrue(s.finito)
        self.assertIsNone(s.prossima())


class DentroApp(Base):
    """Code nella pagina, con un modello finto."""

    def test_sforzo(self):
        self.assertEqual(self.c.programma.sforzo(), "medio")
        app.conversazioni.esegui({"fai": "impostazioni", "valori": {"sforzo": "alto"}})
        self.assertEqual(self.c.programma.sforzo(), "alto")

    def setUp(self):
        super().setUp()
        self.risposte = []

        def chiedi(motore, ruolo, messaggi, massimo, **_):
            yield from self.risposte.pop(0) if self.risposte else [("testo", "Fatto.")]
        for dove, nome, valore in ((code, "PREFERENZE", self.fuori / "codice.json"), (code, "PROGETTI", self.fuori / "OverRam"), (app, "PORTA_CODICE", porta_libera()), (app, "conversazioni", archivio.Archivio(self.fuori / "conversazioni")),
                                   (code, "prepara", lambda scelto=None: ({"pesante": app.CATALOGO[0]["id"]}, {"contesto": 32768}, {})),
                                   (app.Motore, "accendi", lambda m: None), (app.Motore, "chiedi", chiedi)):
            p = mock.patch.object(dove, nome, valore)
            p.start()
            self.addCleanup(p.stop)
        self.c = codice_pagina.Codice(b"k" * 40)
        self.addCleanup(self.c.chiudi)
        self.c.esegui({"fai": "scrivi", "testo": str(self.dir)})
        self.visto(lambda d: d["progetto"] == "progetto")

    def visto(self, giusto):
        """Tutto lo stato, come lo riceve una pagina appena ricaricata, quando `giusto` diventa vero."""
        fine = time.monotonic() + 5
        while not giusto(d := json.loads(json.dumps(self.c.esegui({"fai": "segui", "visto": 0})))):
            self.assertLess(time.monotonic(), fine, d)
            time.sleep(.01)
        return d

    def chiedi_modifica(self):
        self.risposte = [azione("edit_file", path="conti.py", old="(len(n) - 1)", new="len(n)"), azione("run_command", command="echo prova")]
        self.c.esegui({"fai": "scrivi", "testo": "correggi"})
        return self.visto(lambda d: d["domanda"])

    def test_permessi(self):
        d = self.chiedi_modifica()
        self.assertEqual([b["tipo"] for b in d["blocchi"]], ["utente", "azione"])
        self.assertIn("-", [r[0] for r in d["blocchi"][1]["corpo"]["righe"]])
        self.assertIn("- 1", (self.dir / "conti.py").read_text())  # prima del si' non cambia niente
        prima = {"fai": "scegli", "domanda": d["domanda"]["numero"], "scelta": 0}
        self.c.esegui(prima)
        d = self.visto(lambda d: d["domanda"] and d["domanda"]["titolo"] == "Lancia un comando")
        self.assertNotIn("- 1", (self.dir / "conti.py").read_text())
        for sbagliata in (prima, {**prima, "domanda": d["domanda"]["numero"], "scelta": 9}):  # un doppio clic non approva la domanda dopo
            self.c.esegui(sbagliata)
        time.sleep(.1)
        self.assertEqual(self.visto(lambda d: True)["domanda"], d["domanda"])
        self.c.esegui({**prima, "domanda": d["domanda"]["numero"]})
        d = self.visto(lambda d: not d["lavoro"])
        self.assertEqual(d["blocchi"][2]["corpo"], {"uscita": "prova"})
        self.assertEqual(d["blocchi"][3]["testo"], "Fatto.")
        self.assertEqual(self.c.esegui({"fai": "segui", "visto": d["versione"] - 1})["blocchi"], [])  # solo le novita'

    def test_riprendere(self):
        """Una sessione si riapre com'era, con la sua cartella ma senza i permessi dati allora."""
        d = self.chiedi_modifica()
        prima = d["id"]
        self.c.esegui({"fai": "scegli", "domanda": d["domanda"]["numero"], "scelta": 1})  # si', e accetta da solo le prossime
        d = self.visto(lambda d: d["domanda"] and d["domanda"]["titolo"] == "Lancia un comando")
        self.assertTrue(d["libere"])
        self.c.esegui({"fai": "scegli", "domanda": d["domanda"]["numero"], "scelta": 0})
        self.visto(lambda d: not d["lavoro"] and not d["domanda"] and d["blocchi"][-1]["testo"] == "Fatto.")
        self.c.esegui({"fai": "scrivi", "testo": "/progetto nuovo"})
        self.visto(lambda d: d["id"] != prima and not d["blocchi"])
        self.assertEqual([v["titolo"] for v in app.conversazioni.elenco()], ["correggi"])  # una sessione vuota non resta in elenco
        self.c.esegui({"fai": "scrivi", "testo": f"/riprendi {prima}"})
        d = self.visto(lambda d: d["id"] == prima)
        self.assertEqual((d["percorso"], d["libere"], [b["tipo"] for b in d["blocchi"]][:2]), (str(self.dir), False, ["utente", "azione"]))
        self.assertEqual(len(self.chiedi_modifica()["blocchi"]) > len(d["blocchi"]), True)  # e chiede di nuovo

    def test_scalda(self):
        """Accende il modello mentre si scrive, senza lasciare tracce e senza disturbare chi lavora."""
        p, chiesti = self.c.programma, []
        prima = self.visto(lambda d: True)

        def chiedi(motore, ruolo, messaggi, *_, **k):
            chiesti.append((messaggi, k["conta"]))
            yield "pensa", ""
        with mock.patch.object(app.Motore, "chiedi", chiedi), mock.patch.object(p, "libera", lambda: None):
            self.c.scalda(p)
            with p.motore.al_lavoro():
                self.c.scalda(p)
        self.assertEqual(chiesti, [([*p.sessione.messaggi, {"role": "user", "content": "."}], False)])
        self.assertEqual(self.visto(lambda d: True), prima)

    def test_allegati(self):
        self.c.esegui({"fai": "scrivi", "testo": 'leggi\n\n<file name="a.txt">\nsegreto\n</file>'})
        d = self.visto(lambda d: d["blocchi"] and d["blocchi"][-1]["tipo"] == "risposta")
        self.assertEqual((d["blocchi"][0]["testo"], d["blocchi"][0]["file"]), ("leggi", ["a.txt"]))

    def test_fermare(self):
        self.chiedi_modifica()
        self.assertRaisesRegex(ValueError, "lavorando", self.c.esegui, {"fai": "scrivi", "testo": "altro"})
        self.c.esegui({"fai": "ferma"})
        self.visto(lambda d: not d["lavoro"] and not d["domanda"])
        self.assertIn("- 1", (self.dir / "conti.py").read_text())

    def test_comandi(self):
        self.c.esegui({"fai": "scrivi", "testo": "/esci"})  # non deve chiudere l'app
        self.assertIn("terminale", self.visto(lambda d: d["blocchi"])["blocchi"][-1]["testo"])
        self.c.esegui({"fai": "scrivi", "testo": "/aiuto"})
        self.visto(lambda d: "/annulla" in d["blocchi"][-1]["testo"])
        self.c.esegui({"fai": "scrivi", "testo": "/progetti"})
        self.c.esegui({"fai": "scegli", "domanda": self.visto(lambda d: d["domanda"])["domanda"]["numero"], "scelta": None})
        self.visto(lambda d: "Resto" in d["blocchi"][-1]["testo"])

    def test_uno_alla_volta(self):
        """Chat e Code non tengono mai i modelli accesi insieme."""
        self.assertTrue(self.c.spegni_se_fermo())
        self.chiedi_modifica()
        self.assertFalse(self.c.spegni_se_fermo())  # aspetta un permesso: il lavoro non e' finito
        self.c.esegui({"fai": "ferma"})
        self.visto(lambda d: not d["lavoro"])
        with app.llama.al_lavoro():
            self.c.esegui({"fai": "scrivi", "testo": "ciao"})
            self.visto(lambda d: "chat sta ancora rispondendo" in d["blocchi"][-1]["testo"])

    def test_dal_sito(self):
        server = app.Server(("127.0.0.1", 0), app.Pagina)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def chiama(via, dati, **testate):
            r = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{via}", json.dumps(dati).encode(), {"Content-Type": "application/json", **testate})
            try:
                with urllib.request.urlopen(r, timeout=10) as x:
                    return x.status, x.read().decode()
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, e.read().decode()
        segui = {"fai": "segui", "visto": 0}
        self.assertEqual(chiama("/api/codice", segui, **{"X-Chiave": "k" * 40})[0], 403)  # nel browser Code non c'e'
        with mock.patch.object(app, "codice", self.c):
            self.assertEqual([chiama("/api/codice", segui, **t)[0] for t in ({}, {"X-Chiave": "è"}, {"X-Chiave": "k" * 40})], [403, 403, 200])
            self.chiedi_modifica()
            self.assertIn("sta lavorando", chiama("/api/chat", {"messaggi": [{"role": "user", "content": "ciao"}]})[1])
            self.assertEqual(chiama("/api/spegni", {})[0], 400)


@unittest.skipIf(sys.platform == "win32", "serve un terminale di Unix")
class DallInizioAllaFine(unittest.TestCase):
    def test_programma_intero(self):
        """Il programma vero in un terminale finto: richiesta, permesso, file scritto, uscita e terminale rimesso com'era."""
        import pty, termios
        with tempfile.TemporaryDirectory() as casa:
            avvio = f"""
import json, pathlib, sys
sys.path.insert(0, {str(QUI)!r})
import app, overram_code as code
casa = pathlib.Path({str(pathlib.Path(casa).resolve())!r})
code.PROGETTI, code.PREFERENZE, app.PORTA_CODICE = casa / "OverRam", casa / "codice.json", {porta_libera()}
code.prepara = lambda scelto=None: ({{"pesante": app.CATALOGO[0]["id"]}}, {{"contesto": 32768}}, {{}})
code.libera_chat = lambda: None
class Finto(app.Motore):
    def spento(self): return False
    def spegni(self): pass
    def chiedi(self, ruolo, messaggi, massimo, **_):
        if messaggi[-1]["role"] == "tool":
            yield "testo", "Fatto **davvero**."
        else:
            yield "chiamate", [{{"id": "1", "type": "function", "function": {{"name": "write_file", "arguments": json.dumps({{"path": "ciao.txt", "content": "ciao\\n"}})}}}}]
app.Motore = Finto
sys.argv = ["overram_code.py"]
code.principale()
"""
            pid, fd = pty.fork()
            if not pid:
                os.chdir(casa)
                os.environ.update(TERM="xterm-256color", HOME=casa)
                os.execv(sys.executable, [sys.executable, "-c", avvio])
            prima, visto = termios.tcgetattr(fd), ""

            def aspetta(cosa):
                nonlocal visto
                fine = time.monotonic() + 20
                while cosa not in schermo.COLORI.sub("", visto):
                    self.assertLess(time.monotonic(), fine, f"manca {cosa!r} in {visto[-1500:]!r}")
                    if select.select([fd], [], [], .1)[0]:
                        visto += os.read(fd, 65536).decode(errors="ignore")
                visto = ""
            aspetta("\x1b[c")
            os.write(fd, b"\x1b]11;rgb:0000/0000/0000\x07\x1b[5;1R\x1b[?1;2c")
            aspetta("chiedo prima di ogni modifica")
            os.write(fd, "crea un saluto".encode())
            time.sleep(.1)
            os.write(fd, b"\r")
            aspetta("Creo ciao.txt in")
            time.sleep(.5)
            os.write(fd, b"1")
            aspetta("Fatto davvero.")
            self.assertEqual((pathlib.Path(casa) / "OverRam/saluto/ciao.txt").read_text(), "ciao\n")
            self.assertTrue(json.loads((pathlib.Path(casa) / "codice.json").read_text())["recenti"][0].endswith("saluto"))
            os.write(fd, b"\x03")
            aspetta("Premi ancora Ctrl+C")
            os.write(fd, b"\x03")
            aspetta("\x1b[?25h\x1b]0;")
            fine = time.monotonic() + 10
            while not (stato := os.waitpid(pid, os.WNOHANG))[0]:
                self.assertLess(time.monotonic(), fine, "non si chiude")
                if select.select([fd], [], [], .05)[0]:
                    try:
                        os.read(fd, 65536)
                    except OSError:
                        pass
            dopo = termios.tcgetattr(fd)
            os.close(fd)
            self.assertEqual((os.waitstatus_to_exitcode(stato[1]), dopo[:4]), (0, prima[:4]))


def porta_libera():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


if __name__ == "__main__":
    unittest.main()
