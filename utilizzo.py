"""Quanto lavorano i modelli: token e tempi misurati dal motore, sommati per giorno e modello in `utilizzo.json`. Mai le domande o le risposte."""
import json, os, pathlib, threading, time

FILE = pathlib.Path(__file__).resolve().parent / "utilizzo.json"
VOCI = ("risposte", "letti", "scritti", "ms_letti", "ms_scritti")
lucchetto = threading.Lock()


def leggi():
    try:
        dati = json.loads(FILE.read_text(encoding="utf-8"))
        return dati if isinstance(dati, dict) else {}
    except (OSError, ValueError):
        return {}


def segna(modello, dove, t):
    """t: i `timings` di llama.cpp. Contano solo i token elaborati davvero, non quelli che il motore ricordava gia'."""
    nuovi = dict(zip(VOCI, (1, t.get("prompt_n") or 0, t.get("predicted_n") or 0, t.get("prompt_ms") or 0, t.get("predicted_ms") or 0)))
    # shortcut: chat e Code nel terminale sono due processi e il lucchetto vale per uno; non rispondono mai insieme, se cambiera' servira' un file ciascuno
    with lucchetto:
        dati = leggi()
        voce = dati.setdefault(time.strftime("%Y-%m-%d"), {}).setdefault(modello, {}).setdefault(dove, {})
        for k, v in nuovi.items():
            voce[k] = round(voce.get(k, 0) + v)
        if nuovi["scritti"] >= 10:  # su poche parole la velocita' non vuol dire niente
            voce["ultima"], voce["quando"] = round(t.get("predicted_per_second") or 0, 1), round(time.time())
        provvisorio = FILE.with_suffix(".parte")
        provvisorio.write_text(json.dumps(dati), encoding="utf-8")
        os.replace(provvisorio, FILE)


def elenco(nome):
    """Una riga per giorno, modello e posto. nome(id) da' il nome da mostrare."""
    return [{"giorno": g, "modello": nome(m), "dove": d, **{k: v.get(k, 0) for k in (*VOCI, "ultima", "quando")}}
            for g, modelli in sorted(leggi().items()) for m, posti in modelli.items() for d, v in posti.items()]
