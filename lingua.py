"""Le lingue di OverRam. I testi nel codice sono in italiano; lingue.json ha per ognuno inglese, francese e spagnolo, con {1}, {2}… al posto dei valori."""
import functools, json, locale, os, pathlib, re

QUI = pathlib.Path(__file__).resolve().parent
LINGUE = ("it", "en", "fr", "es")
SCELTA = QUI / "lingua.txt"  # nasce quando si sceglie una lingua nelle impostazioni; la leggono anche il terminale e la finestra per Mac


def scelta(sistema=None):
    """La lingua scelta, altrimenti quella del sistema (`sistema`: l'intestazione Accept-Language), altrimenti l'inglese."""
    try:
        scritta = SCELTA.read_text(encoding="utf-8").strip()
        if scritta in LINGUE:
            return scritta
    except (OSError, ValueError):
        pass
    if sistema is None:
        sistema = os.environ.get("LC_ALL") or os.environ.get("LANG") or locale.getlocale()[0] or ""
        sistema = {"italian": "it", "french": "fr", "spanish": "es"}.get(sistema.split("_")[0].lower(), sistema)  # Windows scrive il nome per intero
    return next((l for l in re.findall(r"(?:^|,)\s*([a-z]{2})", sistema.lower()) if l in LINGUE), "en")


def scegli(quale):
    if quale not in LINGUE:
        raise ValueError("Richiesta non valida.")
    SCELTA.write_text(quale + "\n", encoding="utf-8")


@functools.lru_cache(maxsize=None)
def parole(quale):
    if quale == "it":
        return {}
    n = LINGUE.index(quale) - 1
    return {k: v[n] for k, v in json.loads((QUI / "lingue.json").read_text(encoding="utf-8")).items()}


@functools.lru_cache(maxsize=None)
def modelli(quale):
    """Le frasi con dei valori dentro, dalla piu' precisa. In quelle corte il valore e' una parola sola, se no prenderebbero frasi non loro."""
    fisse = {k: len(re.sub(r"\{\d\}|\W", "", k)) for k in parole(quale) if "{1}" in k}
    return [(re.compile(re.sub(r"\\\{\d\\\}", lambda _: r"([\s\S]*?)" if fisse[k] > 5 else r"(\S+)", re.escape(k)) + r"\Z"), parole(quale)[k]) for k in sorted(fisse, key=lambda k: (fisse[k], len(k)), reverse=True)]


def riempi(testo, valori):
    return re.sub(r"\{(\d)\}", lambda m: valori[int(m[1]) - 1], testo)


def tr(testo, quale=None):
    """Un testo gia' composto, nella lingua scelta. Quello che non si conosce (nomi, comandi, risposte) resta com'e'."""
    quale = quale or scelta()
    if quale == "it" or not testo:
        return testo
    if testo in parole(quale):
        return parole(quale)[testo]
    for forma, tradotto in modelli(quale):  # un valore di una parola sola e' un nome: non si traduce
        if m := forma.match(testo):
            return riempi(tradotto, [tr(v, quale) if " " in v else v for v in m.groups()])
    return "\n".join(tr(r, quale) for r in testo.split("\n")) if "\n" in testo else testo
