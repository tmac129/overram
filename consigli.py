"""Sceglie i modelli per un PC. Funzioni pure: nessuna lettura del computer, cosi' valgono anche per i dati scritti a mano.

Tutte le quantita' sono in byte. spec = {ram, disco, gpu: "apple" | "condivisa" | "dedicata" | "nessuna", vram, hdd, [nomi]}
"condivisa" e' una scheda grafica integrata potente, che come nei Mac usa la stessa RAM del processore.

Il catalogo lo costruisce strumenti/catalogo.py. Per ogni modello: esperti (le parti che si accendono a richiesta), resto (quello che serve sempre),
engram (l'archivio di parole, che resta sul disco), quota_attiva (parte degli esperti letta per ogni parola), per_parola (byte riletti dalla memoria
per ogni parola), per_token (byte di memoria per ogni token della conversazione), finestra (memoria delle ultime parole, che non cresce),
strato (il gruppo di esperti piu' grande che il motore sposta in una volta), larghezza (numeri con cui descrive ogni parola).
"""
import itertools, json, pathlib, re

CATALOGO = json.loads((pathlib.Path(__file__).resolve().parent / "catalogo.json").read_text(encoding="utf-8"))
PER_ID = {m["id"]: m for m in CATALOGO}
PICCOLI = ["qwen3.5-9b-q4_k_m", "qwen3.5-4b-q4_k_m", "qwen3.5-2b-q4_k_m", "qwen3.5-0.8b-q4_k_m"]
G = 1e9
LAVORO_PESANTE, LAVORO_PICCOLO = 0.9 * G, 0.5 * G  # contesto e memoria di lavoro, oltre ai pesi
CONTESTO, COMPRESO = 12288, 32 * 1024  # token di contesto nella chat, e byte per token gia' contati qui sopra: pochi modelli ne chiedono di piu'
# OverRam Code: (token di contesto, memoria di lavoro). Il primo comprende 1 GB per i programmi che Code lancia, l'ultimo serve ai PC piccoli.
CODICE = [(32768, 2.6 * G), (32768, 1.6 * G), (12288, LAVORO_PESANTE)]
BLOCCO = 2048  # token di una domanda letti insieme quando gli esperti si accendono a richiesta: con 512 ci mette il doppio
MARGINE_DISCO = 5 * G
# Sotto questa memoria libera si consigliano due modelli: con tre accesi su 16 GB restava il 5% di RAM
# e il pesante scendeva da 13-15 a 8,5 token/s. A decidere chi lavora ci pensa lo scrittore.
MEMORIA_PER_TRE = 14 * G
# Quota di esperti non trovati in memoria, secondo quanti se ne tengono (misurata su Qwen4 35B, 8 risposte da 250 token).
# shortcut: la stessa curva vale per tutti i modelli a esperti. Con gpt-oss 20B ne mancano il doppio, ma l'SSD e' piu' svelto di quanto contato in SSD
# e i token al secondo tornano (17 contro 16 previsti). Rimisurarla se con un altro modello non tornano.
MANCATI = [(0, 1), (.1, .30), (.25, .12), (.35, .07), (.5, .03), (.75, .01), (1, 0)]
# Con circa 50 MB letti dall'SSD per parola il Mac di prova faceva ancora 10,7 token/s.
# Senza la cache degli esperti (solo mmap) scendeva a 5: li' il limite e' piu' basso, come per i modelli e i PC mai provati.
MAX_LETTURA, MAX_LETTURA_PRUDENTE = 50e6, 25e6
# Sotto questi token al secondo si scrive piu' piano di quanto una persona legge: OverRam non lo consiglia, ma si puo' scegliere.
LENTO = 8
RESA, SSD = .5, 2.5 * G  # quanto della velocita' della memoria si sfrutta davvero, e byte al secondo letti da un SSD


def dimensione(m):
    return sum(f["byte"] for f in m["file"])


def gb_interi(byte):
    """Lo spazio da liberare, in GB interi per eccesso: arrotondato per difetto non basterebbe, e ogni parte della pagina deve dire lo stesso numero."""
    return int(-(-byte // G) * G)


def piccolo(m):
    """Troppo piccolo per scrivere programmi da solo: nelle prove i modelli di questa taglia li sbagliavano quasi tutti."""
    return dimensione(m) < 7 * G


def famiglia(m):
    """Il modello senza la versione: "Qwen4 35B, compresso" e' un Qwen4 35B."""
    return m["nome"].split(", ")[0]


def lavoro(m, base=LAVORO_PESANTE, contesto=CONTESTO, modo="gpu"):
    """La memoria di lavoro del pesante. Alcuni modelli ne chiedono molta di piu' per ricordare la conversazione."""
    return base + max(0, (m["per_token"] - COMPRESO) * contesto + m["finestra"]) + (in_piu(m) if modo == "cache" else 0)


def blocco(m, token):
    """Memoria della scheda per leggere una domanda, tot token alla volta, quando gli esperti stanno nella RAM: il gruppo piu' grande che ci passa
    piu' i conti. Regola controllata su tutte le versioni a esperti del catalogo, accendendo il motore su file con solo l'inizio vero."""
    return m["strato"] + 128 * m["larghezza"] * token if m["esperti"] else 0


def in_piu(m):
    """Memoria di lavoro in piu' con gli esperti a richiesta: mezzo GB e' gia' in LAVORO_PESANTE."""
    return max(0, blocco(m, BLOCCO) - G / 2)


def lettura_per_parola(m, residenti):
    quota = min(1, max(0, residenti / m["esperti"]))
    for (a, ma), (b, mb) in zip(MANCATI, MANCATI[1:]):
        if quota <= b:
            return (ma + (mb - ma) * (quota - a) / (b - a)) * m["esperti"] * m["quota_attiva"]


def unica(spec):
    """True se processore e scheda grafica usano la stessa memoria."""
    return spec["gpu"] in ("apple", "condivisa")


def per_la_grafica(ram):
    """Quanta RAM macOS lascia usare alla scheda grafica, quando non si puo' chiedere al motore."""
    return int(ram * (2 / 3 if ram <= 36 * 2**30 else 3 / 4))


def riserva(ram):
    """Memoria lasciata al sistema e alle altre app."""
    return min(max(4 * G, .42 * ram), 8 * G)  # con .38 su 16 GB restava libero solo l'8%


def banda(spec):
    """Byte al secondo che passano dalla memoria: (della scheda grafica, della RAM).
    shortcut: valori tipici, non misurati sul PC. Misurarli al primo uso se le stime di velocita' sbagliano troppo."""
    ram = (200 if spec["ram"] >= 250 * G else 60) * G  # con cosi' tanta RAM e' un server, con molti piu' canali di memoria
    if spec["gpu"] == "apple":
        nome = spec.get("nomi", {}).get("processore")
        chip = re.search("Pro|Max|Ultra", nome or "")
        # a chi scrive i dati a mano non si chiede il chip: lo si immagina dalla RAM
        ram = {"Pro": 200, "Max": 400, "Ultra": 800}[chip[0]] * G if chip else 100 * G if nome or spec["ram"] < 36 * G else 200 * G if spec["ram"] < 96 * G else 400 * G
    elif spec["gpu"] == "condivisa":
        ram = 200 * G
    return (ram if unica(spec) else 300 * G if spec["vram"] < 15 * G else 600 * G), ram


def velocita(m, piano, spec):
    """Token al secondo, piu' o meno: puo' sbagliare di meta', basta per riconoscere i modelli troppo lenti."""
    scheda, ram = banda(spec)
    esperti = m["esperti"] * m["quota_attiva"]
    tempo = {"gpu": m["per_parola"] / scheda, "cpu": m["per_parola"] / ram, "cache": (m["per_parola"] - esperti) / scheda + esperti / ram}[piano["modo"]]
    return RESA / (tempo + piano["lettura"] / SSD)


def avvio(m, piccoli, spec, insieme, base=LAVORO_PESANTE, contesto=CONTESTO):
    """Come accendere il pesante m, oppure None se non ci sta. modo: gpu (tutto), cache (solo parte degli esperti), cpu."""
    leggeri = sum(p["resto"] + LAVORO_PICCOLO for p in piccoli) if insieme else 0
    base, esperti = m["resto"] + lavoro(m, base, contesto), m["esperti"]
    libera = spec["ram"] - riserva(spec["ram"])
    if unica(spec):
        libera = min(libera, spec["vram"] - G / 2)  # oltre il suo limite la scheda da' errore: meglio non arrivarci

    def piano(modo, cache=0, residenti=0, su_scheda=True):
        lettura = 0 if residenti >= esperti else lettura_per_parola(m, residenti)
        # misurato solo con Qwen4 su un Mac
        prudente = modo == "cpu" or not m.get("misurato") or spec["gpu"] != "apple"
        # oltre la qualita' alta si guadagna poco: vale la pena solo se non si legge mai dal disco
        if lettura > (0 if spec.get("hdd") or m.get("intero") else MAX_LETTURA_PRUDENTE if prudente else MAX_LETTURA):
            return None
        return {"modo": modo, "cache": int(cache), "insieme": insieme, "lettura": int(lettura), "accesi": min(esperti, int(residenti)),
                "leggeri_su_scheda": su_scheda}

    if unica(spec):
        resta = libera - base - leggeri
        if resta >= esperti:
            return piano("gpu", residenti=esperti)
        resta -= in_piu(m)
        return piano("cache", resta, resta) if resta >= G else None
    if spec["gpu"] == "dedicata":
        # i piccoli sulla scheda insieme al pesante; se non ci stanno, nella RAM, purche' anche li' scrivano abbastanza in fretta
        for nella_ram in (0, leggeri) if all(p["per_parola"] <= RESA * banda(spec)[1] / LENTO for p in piccoli) else (0,):
            resta, ospiti = spec["vram"] - G - base - leggeri + nella_ram, libera - nella_ram
            if ospiti < 0:
                break
            if resta >= esperti:
                return piano("gpu", residenti=esperti, su_scheda=not nella_ram)
            resta -= in_piu(m)
            if esperti and resta >= G and (p := piano("cache", resta, max(resta, ospiti), not nella_ram)):  # gli altri esperti stanno nella RAM, se c'e' posto
                return p
    su_scheda = spec["gpu"] == "dedicata" and leggeri <= spec["vram"] - G  # i piccoli sulla scheda, il pesante nella RAM
    resta = libera - base - (0 if su_scheda else leggeri)
    if resta < 0 or (esperti and resta < G):
        return None
    return piano("cpu", residenti=resta, su_scheda=su_scheda)


def scegli_leggeri(spec):
    """Le squadre di leggeri possibili, dalla migliore alla piu' piccola se disco o memoria non bastano."""
    libera = spec["ram"] - riserva(spec["ram"])
    if spec["gpu"] == "dedicata" and spec["vram"] >= 4 * G:
        i = 0 if spec["vram"] >= 22 * G else 1 if spec["vram"] >= 6 * G else 2  # su una scheda da 16 GB il 9B toglierebbe il posto a un pesante migliore
    else:
        i = 0 if libera >= 20 * G else 1 if libera >= 9 * G else 2
        if unica(spec):
            i = max(i, 0 if spec["vram"] >= 20 * G else 1)
        else:
            i = min(i + 1, 2)  # senza scheda grafica conta di piu' la velocita'
    for j in range(i, len(PICCOLI)):
        squadra = {"scrittore": PER_ID[PICCOLI[j]]}
        if libera >= MEMORIA_PER_TRE and j + 1 < len(PICCOLI):
            yield {**squadra, "veloce": PER_ID[PICCOLI[max(j + 1, 2)]]}
        yield squadra


def da_consigliare(m, piano, piccoli, spec, insieme):
    """OverRam puo' proporre m di sua iniziativa, acceso cosi'?"""
    if m["consiglia"] == "ripiego":
        return True
    if m["consiglia"] == "scheda" and not (spec["gpu"] == "dedicata" and piano["modo"] == "gpu"):
        return False  # tutto d'un pezzo: rilegge ogni volta tutti i suoi GB, va bene solo con la memoria veloce di una scheda dedicata
    v = velocita(m, piano, spec)
    if m.get("intero"):  # risponde quasi come la "qualita' alta", che pesa molto meno: non conviene se quella e' molto piu' veloce
        alta = next((x for x in CATALOGO if famiglia(x) == famiglia(m) and not x.get("intero")), m)
        p = avvio(alta, piccoli, spec, insieme)
        if p and velocita(alta, p, spec) > 1.5 * v:
            return False
    return v >= LENTO


def consiglia(spec, manca=dimensione, solo=None):
    """manca(m) = byte ancora da scaricare per il modello m. solo = il pesante scelto dall'utente, al posto del migliore."""
    posto, entra_nel_disco = spec["disco"] - MARGINE_DISCO, False
    migliori = [m for m in CATALOGO if m.get("consiglia") in ("sempre", "scheda")]
    for scelti in [[solo]] if solo else [migliori, [m for m in CATALOGO if m.get("consiglia") == "ripiego"]]:
        squadre = []
        for leggeri in scegli_leggeri(spec):
            if squadre and leggeri["scrittore"]["id"] == PICCOLI[-1]:
                break  # scrive male: serve solo quando non entra altro
            stretto = False  # il pesante giusto per questa memoria non entra nel disco: si guarda se entra con meno aiutanti, o piu' piccoli
            for insieme, m in itertools.product((True, False), scelti):
                if dimensione(m) <= dimensione(leggeri["scrittore"]):
                    continue
                da_scaricare = manca(m) + sum(map(manca, leggeri.values()))
                entra = da_scaricare <= max(posto, 0)
                entra_nel_disco |= entra
                piano = avvio(m, leggeri.values(), spec, insieme)
                if not piano or not (solo or da_consigliare(m, piano, leggeri.values(), spec, insieme)):
                    continue
                if entra:
                    squadra = {"pesante": m, **leggeri}
                    squadre.append((scelti.index(m), not insieme, {
                        "ok": True, "ruoli": {r: x["id"] for r, x in squadra.items()}, "piano": piano, "velocita": round(velocita(m, piano, spec), 1),
                        "da_scaricare": da_scaricare, "memoria": memoria(squadra, piano, spec)}))
                    break
                stretto = stretto or not m.get("intero")
            if squadre and not stretto:
                break
        if squadre:
            return min(squadre, key=lambda s: s[:2])[2]
    minimo = sum(dimensione(PER_ID[i]) for i in PICCOLI[2:]) + MARGINE_DISCO
    return {"ok": False, "motivo": "memoria" if entra_nel_disco else "disco", "servono": gb_interi(minimo)}


def esamina(m, spec, manca=dimensione):
    """La squadra con m come pesante, oppure perche' no: disco, memoria (non ci sta o leggerebbe troppo dal disco), aiutante (troppo piccolo)."""
    c = consiglia(spec, manca, m)
    if c["ok"]:
        return c
    con_spazio = consiglia({**spec, "disco": 1e18}, manca, m)
    if con_spazio["ok"]:
        return {"ok": False, "motivo": "disco", "servono": gb_interi(con_spazio["da_scaricare"] + MARGINE_DISCO), "velocita": con_spazio["velocita"]}
    return {"ok": False, "motivo": "aiutante" if dimensione(m) <= dimensione(PER_ID[PICCOLI[-1]]) else "memoria"}


def con_piu_disco(c, spec, manca=dimensione):
    """Il modello piu' capace di quello consigliato che si avrebbe liberando meno spazio possibile, oppure None."""
    ora = PER_ID[c["ruoli"]["pesante"]]
    migliori = {famiglia(m) for m in CATALOGO[:CATALOGO.index(ora)] if m.get("consiglia") in ("sempre", "scheda")} - {famiglia(ora)}
    servono = {e["servono"] for m in CATALOGO if famiglia(m) in migliori and (e := esamina(m, spec, manca)).get("motivo") == "disco"}
    for disco in sorted(servono):
        nome = famiglia(PER_ID[consiglia({**spec, "disco": disco}, manca)["ruoli"]["pesante"]])
        if nome in migliori:
            return {"nome": nome, "servono": disco}
    return None


def memoria(squadra, piano, spec):
    """Chi occupa cosa, separando la RAM dalla memoria della scheda dedicata (None se non c'e'). Se lavorano a turno conta solo il pesante."""
    m, modo = squadra["pesante"], piano["modo"]
    base = m["resto"] + lavoro(m, modo=modo)
    leggeri = {r: int(x["resto"] + LAVORO_PICCOLO) for r, x in squadra.items() if r != "pesante"} if piano["insieme"] else {}
    ram, scheda = {"totale": int(spec["ram"]), "sistema": int(riserva(spec["ram"]))}, None
    if spec["gpu"] == "dedicata":
        scheda = {"totale": int(spec["vram"]), "sistema": int(G)}
        if modo != "cpu":
            scheda["pesante"] = int(base + (piano["cache"] if modo == "cache" else m["esperti"]))
        if modo == "cache":  # la copia degli esperti che il sistema tiene nella RAM libera
            occupata = 0 if piano["leggeri_su_scheda"] else sum(leggeri.values())
            ram["pesante"] = int(min(m["esperti"], spec["ram"] - riserva(spec["ram"]) - occupata))
    if scheda is None or modo == "cpu":
        ram["pesante"] = int(base + piano["accesi"])
    (scheda if scheda and piano["leggeri_su_scheda"] else ram).update(leggeri)
    return {"ram": ram, "scheda": scheda}
