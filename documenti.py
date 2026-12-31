"""I documenti lunghi delle chat. Il testo intero resta sul disco: a ogni domanda il modello riceve solo i brani che c'entrano, ognuno con la sua pagina.

Nessun modello in piu' e niente da installare: la ricerca per parole e' quella di SQLite, che sta gia' dentro Python.
"""
import re, sqlite3

BRANO, POSTO = 900, 7000  # caratteri di un brano, e di tutti quelli che si danno al modello in una volta
VUOTE = set("""a ad ai al alla alle allo anche c che chi ci come con cosa cui d da dai dal dalla dalle dei del della delle dello di dice dimmi dove e ed era essere fa fai fammi fatto gli ha hai hanno
ho i il in io l la le lei lo loro ma mi mia mio ne nei nel nella nelle no noi non nostro o ogni per perche pero piu poi puoi puo qual quale quali quando quanta quanti quanto quella quelle quelli quello questa
queste questi questo qui se sei si sia sono spiega spiegami sta su sua sue sugli sui sul sulla suo te ti tra trova tu tua tuo un una uno va vi viene voglio documento documenti file pagina pagine testo
about an and are as at be by can do does document for from has have how in is it of on or that the their there this to was what when where which who why will with you your
au aux avec avez avoir ce ces cet cette comme dans des dit donc du elle elles en est et etait ete etre eu explique faire fais il ils je les leur leurs lui mais me mes moi mon nos notre nous on ont ou par pas pour
pourquoi pouvez pouvoir peux quel quelle quelles quels qu qui quand quoi sans ses sont sous sur ta tes toi tous tout toute toutes tres trouve un une vos votre vous fichier texte
al algo ante aqui como con cual cuales cuando cuanto de del desde donde dos el ella ellas ellos entre era eres es esa ese eso esta estan estas este esto estos explica fue ha hace hacer han hay haz he la las lo los mas me mi mis muy
nos nuestra nuestro para pero por porque puede puedo que quien quiero se ser si sin sobre soy su sus tambien tengo tiene tienen todo todos tu tus una uno unos unas usted y ya archivo""".split())
TUTTO = re.compile(r"\b(riassu\w+|riepilog\w+|sintes\w+|sintetizz\w+|panoramica|punti (chiave|principali)|di (che )?cosa (parla|tratta|si tratta)|cosa contien\w+|summar\w+|overview|key points|résum\w+|resum(ir|en|a|é)\b|resume (el|la|los|las|este|esta|esto|le|les|ce|cet|cette)\b|synthèse|aperçu|points (clés|principaux)|de quoi (parle|traite)|de qué (habla|trata)|puntos (clave|principales)|síntesis)\b", re.I)


def brani(nome, testo):
    """Il documento a pezzi: {nome, dove, testo}. Le pagine sono separate da «\\f»; senza pagine si dice la riga."""
    fatti, pagine = [], testo.split("\f")
    for p, pagina in enumerate(pagine, 1):
        pezzo, inizio, lungo = [], 1, 0

        def chiudi():
            corpo = "\n".join(pezzo).strip()
            if corpo:
                fatti.append({"nome": nome, "dove": f"pag. {p}" if len(pagine) > 1 else f"riga {inizio}", "testo": corpo})
        for n, riga in enumerate(pagina.split("\n"), 1):
            while True:  # una riga piu' lunga di un brano si taglia a uno spazio
                taglio = len(riga) if len(riga) <= BRANO else max(riga.rfind(" ", 0, BRANO), 1)
                parte, riga = riga[:taglio], riga[taglio:]
                if lungo and lungo + len(parte) > BRANO:
                    chiudi()
                    pezzo, lungo = [], 0
                if not lungo:
                    inizio = n
                pezzo.append(parte)
                lungo += len(parte) + 1
                if not riga:
                    break
        chiudi()
    return fatti


def conta(parola):
    """Falso per articoli, preposizioni e parole che stanno in ogni domanda."""
    return senza_accenti(parola.lower()) not in VUOTE


def senza_accenti(t):
    return t.translate(str.maketrans("àáâäèéêëìíîïòóôöùúûüçñ", "aaaaeeeeiiiioooouuuucn"))


def parole(testo):
    """Le parole che contano, senza la fine: «contratto» trova anche «contratti»."""
    trovate = [w for w in re.findall(r"\w+", senza_accenti(testo.lower())) if conta(w) and (len(w) > 2 or w.isdigit())]
    return list(dict.fromkeys(f'"{w[:-2] if len(w) > 7 else w[:-1]}"*' if len(w) > 4 and w.isalpha() else f'"{w}"' for w in trovate))[:40]


def cerca(domanda, documenti, prima="", posto=POSTO, altre=""):
    """documenti: [(nome, testo)]. Restituisce (brani, come). come: "tutto" se ci sta intero, "trovati", oppure "sparsi" se la domanda riguarda
    il documento intero o nessuna parola si trova: allora si leggono punti a distanza regolare, e va detto a chi legge.
    prima: la domanda precedente, che completa quelle come «e quando scade?». altre: sinonimi, perche' chi chiede «disdire» trovi «rinnovo»."""
    tutti = [b for nome, testo in documenti for b in brani(nome, testo)]
    lungo = sum(len(b["testo"]) for b in tutti)
    if lungo <= posto:
        return tutti, "tutto"
    cercate = parole(domanda)
    if len(cercate) < 2:
        cercate += parole(prima)
    cercate += [p for p in parole(altre) if p not in cercate]
    buoni = []
    if cercate and not TUTTO.search(domanda):
        with sqlite3.connect(":memory:") as c:
            c.execute("CREATE VIRTUAL TABLE b USING fts5(t, tokenize='unicode61 remove_diacritics 2')")
            c.executemany("INSERT INTO b(rowid, t) VALUES (?, ?)", ((i, f"{b['nome']}\n{b['testo']}") for i, b in enumerate(tutti)))
            buoni = [i for i, in c.execute("SELECT rowid FROM b WHERE b MATCH ? ORDER BY rank LIMIT 30", (" OR ".join(cercate),))]
        c.close()
    if buoni:  # la risposta puo' stare subito dopo il punto trovato
        ordine, come = [i for b in buoni[:2] for i in (b, b + 1) if i < len(tutti) and tutti[i]["nome"] == tutti[b]["nome"]] + buoni[2:], "trovati"
    else:
        quanti = max(2, posto * len(tutti) // lungo)
        ordine, come = [i * (len(tutti) - 1) // (quanti - 1) for i in range(quanti)], "sparsi"
    scelti, somma = [], 0
    for i in dict.fromkeys(i for i in ordine if i < len(tutti)):
        if somma + len(tutti[i]["testo"]) > posto:
            break
        scelti.append(i)
        somma += len(tutti[i]["testo"])
    return [tutti[i] for i in sorted(scelti)], come


def parti(nome, testo, lungo=12_000):
    """Il documento intero in pezzi grandi, da leggere uno dopo l'altro per un riassunto."""
    fatte = []
    for b in brani(nome, testo):
        if fatte and len(fatte[-1]["testo"]) + len(b["testo"]) <= lungo:
            fatte[-1]["testo"] += "\n" + b["testo"]
            fatte[-1]["fine"] = b["dove"].split()[1]
        else:
            fatte.append({**b, "fine": b["dove"].split()[1]})
    return [{"nome": p["nome"], "dove": p["dove"] if p["dove"].endswith(f" {p['fine']}") else f"{p['dove']}-{p['fine']}", "testo": p["testo"]} for p in fatte]


# ---------- le cifre di una risposta ci sono davvero nel testo citato? ----------

def _parole_numero():
    unita = "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici quindici sedici diciassette diciotto diciannove".split()
    decine = "venti trenta quaranta cinquanta sessanta settanta ottanta novanta".split()
    fatte = dict(zip(unita, range(20)))
    for d, nome in enumerate(decine, 2):
        for u in range(10):
            fatte[(nome[:-1] if u in (1, 8) else nome) + (unita[u] if u else "")] = d * 10 + u
    sotto = dict(fatte)
    for c in range(1, 10):
        cento = ("" if c == 1 else unita[c]) + "cento"
        fatte[cento] = c * 100
        fatte.update({cento + n: c * 100 + v for n, v in sotto.items() if v})
    fatte["mille"] = 1000
    fatte.update({n + "mila": v * 1000 for n, v in list(fatte.items()) if 1 < v < 1000})
    for ambigua in ("uno", "zero"):  # «uno» quasi sempre e' un articolo
        del fatte[ambigua]
    return fatte


NUMERI = _parole_numero()
for _altre in ("two three four five six seven eight nine ten eleven twelve", "deux trois quatre cinq six sept huit neuf dix onze douze", "dos tres cuatro cinco seis siete ocho nueve diez _ doce"):
    NUMERI.update(zip(_altre.split(), range(2, 13)))
MESI = {m: i for anno in ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre", "january february _ april _ june july august september october november december",
                           "janvier février mars avril _ juin juillet août septembre octobre novembre décembre", "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre") for i, m in enumerate(anno.split(), 1)}
CIFRA = re.compile(r"\d{1,3}(?:(?:,\d{3}){2,}(?:\.\d+)?|,\d{3}\.\d+)(?!\d)|\d+(?:[.\u00a0\u202f ]\d{3})+(?:,\d+)?(?!\d)|\d+(?:[.,]\d+)?")


def _valore(t):
    """«1.450,50», «1 450,5» e «1450.50» sono lo stesso numero."""
    t = re.sub(r"[\u00a0\u202f ]", "", t)
    if re.fullmatch(r"\d{1,3}((,\d{3}){2,}(\.\d+)?|,\d{3}\.\d+)", t):  # all'inglese; «1,450» da solo e' ambiguo
        t = t.replace(",", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        t = t.replace(".", "")
    intero, _, resto = t.replace(",", ".").partition(".")
    resto = resto.rstrip("0")
    return (intero.lstrip("0") or "0") + ("." + resto if resto else "")


def cifre(testo):
    """{valore: come era scritto}, anche in lettere e nelle date con il mese."""
    trovate = {}
    for m in CIFRA.finditer(testo):
        trovate.setdefault(_valore(m[0]), m[0])
    for w in re.findall(r"[^\W\d_]+", testo.lower()):
        n = NUMERI.get(senza_accenti(w))
        if n is None and w in MESI:
            n = MESI[w]
            trovate.setdefault(f"mese {n}", w)
        elif n is not None:
            trovate.setdefault(str(n), w)
    return trovate


def _letture(v, scritta):
    """«1,450» in italiano e' 1,45 e in inglese 1450: per il confronto valgono tutt'e due."""
    return {v, scritta.replace(",", "")} if re.fullmatch(r"[1-9]\d{0,2},\d{3}", scritta) else {v}


def frasi_citate(risposta, quante):
    """(frase, [numeri delle fonti]) per ogni [n]. Se la citazione sta da sola su una riga vale per quella prima."""
    ultima = ""
    for riga in re.sub(r"```.*?```", "", risposta, flags=re.S).split("\n"):
        inizio = 0
        for m in re.finditer(r"(?:\s*\[\d{1,2}\])+", riga):
            frase, inizio = re.sub(r"^\s*(?:(?:[-*]|\d+[.)])\s+)+", "", riga[inizio:m.start()]), m.end()
            citate = [int(n) for n in re.findall(r"\d+", m[0]) if 0 < int(n) <= quante]
            if citate:
                yield (frase if re.search(r"\w", frase) else ultima), citate
        ultima = riga if re.search(r"[^\W\d]", riga) else ultima


def ritrova(risposta, fonti, note=()):
    """Le cifre delle frasi che citano una fonte [n]: (quante stanno nel testo citato, quelle che non ci sono come sono scritte).
    note: testi da cui una cifra puo' venire senza stare nella fonte, come la domanda e i conti fatti dal programma.
    Dice solo se la cifra c'e', non se la frase e' giusta: una somma fatta a mente dal modello puo' essere giusta e qui manca."""
    lette, bene, mancano, sapute = [set().union(*(_letture(*c) for c in cifre(f).items())) for f in fonti], set(), {}, {x for t in note for c in cifre(t).items() for x in _letture(*c)}
    for frase, citate in frasi_citate(risposta, len(fonti)):
        presenti = set().union(*(lette[n - 1] for n in citate))
        for v, scritta in cifre(frase).items():
            letture = _letture(v, scritta)
            if letture & presenti:
                bene.add(v)
            elif scritta[0].isdigit() and not letture & sapute:  # le parole come «due» spesso non sono dati
                mancano.setdefault(v, scritta)
    return len(bene), [s for v, s in mancano.items() if v not in bene]


def _radici(testo):
    return {w[:max(4, len(w) - 3)]: w for w in re.findall(r"[^\W\d_]{4,}", senza_accenti(testo.lower())) if w not in VUOTE}


def senza_riscontro(risposta, fonti, domanda):
    """Vero se la risposta afferma qualcosa e nemmeno una sua parola nuova, cioe' che non era gia' nella domanda, sta nei testi dati al modello.
    «Il mantello è nero»: se «nero» non c'e' da nessuna parte e' un'invenzione. «Non è indicato» invece non afferma niente."""
    risposta = re.sub(r"\[\d{1,2}\]", "", risposta)
    if re.search(r"\b(non|nessun\w*|manca\w*|not|no|n't|pas|aucun\w*|ningun\w*|ningún|falta\w*)\b", risposta, re.I) or cifre(risposta).keys() & set().union(*map(cifre, fonti)):
        return False
    corte, lette = ({w for w in re.findall(r"\w+", senza_accenti(t.lower())) if w in VUOTE} for t in (risposta, " ".join(fonti)))
    if len(corte & lette) * 3 < len(corte):  # testi in un'altra lingua: le parole non coincidono mai
        return False
    nuove = _radici(risposta).keys() - _radici(domanda).keys()
    return bool(nuove) and not nuove & set().union(*map(_radici, fonti))
