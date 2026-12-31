"""Cerca su Wikipedia, solo quando l'utente lo chiede. Escono dal computer le parole della ricerca e basta: si usa l'indirizzo ufficiale, che non vuole ne' chiavi ne' iscrizioni."""
import json, time, urllib.error, urllib.parse, urllib.request

import documenti

POSTO, VOCI = 5000, 4


def chiedi(lingua, contesto, **dati):
    indirizzo = f"https://{lingua}.wikipedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "formatversion": 2, "prop": "extracts|info", "inprop": "url", "explaintext": 1, **dati})
    for prova in (1, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(indirizzo, headers={"User-Agent": "OverRam"}), timeout=15, context=contesto) as r:
                return sorted(json.load(r).get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
        except urllib.error.HTTPError as e:
            if e.code != 429 or not prova:
                raise
            time.sleep(min(10, int(e.headers.get("Retry-After") or 3)))  # troppe richieste in poco tempo


def cerca(parole, domanda, contesto=None, lingua="it"):
    """Due richieste: l'inizio delle voci trovate, poi la prima voce intera."""
    try:
        for lingua in dict.fromkeys((lingua, "en")):
            voci = chiedi(lingua, contesto, generator="search", gsrsearch=parole, gsrlimit=VOCI, exintro=1, exlimit=VOCI)
            if voci:
                break
        else:
            return []
        intera = chiedi(lingua, contesto, pageids=voci[0]["pageid"])[0]
    except urllib.error.HTTPError as e:
        raise ValueError("Wikipedia adesso non risponde a questo computer: ha ricevuto troppe richieste. Riprova fra qualche minuto, oppure togli la ricerca." if e.code == 429 else
                         f"Wikipedia ha risposto con un errore ({e.code}). Riprova, oppure togli la ricerca.") from e
    except (OSError, ValueError, KeyError) as e:
        raise ValueError("Non riesco a collegarmi a Wikipedia. Controlla internet, oppure togli la ricerca e rifai la domanda.") from e
    link = {v["title"]: v["fullurl"] for v in voci}
    inizi = [{"nome": v["title"], "testo": v["extract"][:900]} for v in voci if v.get("extract")]
    trovati, _ = documenti.cerca(f"{domanda} {parole}", [(intera["title"], intera.get("extract", ""))], posto=POSTO - sum(len(b["testo"]) for b in inizi))
    return [{"nome": b["nome"], "dove": "Wikipedia", "testo": b["testo"], "link": link[b["nome"]]} for b in [*inizi, *(b for b in trovati if b["testo"][:80] != inizi[0]["testo"][:80])]] if inizi else []
