"""I conti esatti. Il modello scrive i passaggi, qui si calcolano davvero: niente eval, solo le operazioni di questo elenco.

I decimali sono frazioni esatte (0.1 + 0.2 fa 0.3). Radici, logaritmi e potenze con la virgola sono approssimati a 15 cifre.
"""
import ast, datetime, math, operator, re
from fractions import Fraction

import documenti

GIORNI = "lunedì martedì mercoledì giovedì venerdì sabato domenica".split()
CIFRE = 4000  # di un numero intero: oltre, il conto terrebbe fermo il computer


class Impossibile(ValueError):
    pass


def numero(x):
    if isinstance(x, bool) or not isinstance(x, (int, float, Fraction)):
        raise Impossibile("qui serve un numero")
    return x


def esatto(x):
    if isinstance(x, float):
        if not math.isfinite(x):
            raise Impossibile("il risultato non è un numero")
        return Fraction(repr(x))
    if isinstance(x, (int, Fraction)) and max(x.numerator.bit_length(), x.denominator.bit_length()) > CIFRE * 4:
        raise Impossibile("il numero è troppo grande")
    return x


def data(x):
    if isinstance(x, datetime.date):
        return x
    try:
        return datetime.date(*map(int, re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", x).groups()))
    except (AttributeError, TypeError, ValueError):
        raise Impossibile("le date si scrivono così: '2026-12-31'") from None


def potenza(a, b):
    a, b = Fraction(numero(a)), Fraction(numero(b))
    if b.denominator == 1:
        if abs(b) * max(a.numerator.bit_length(), a.denominator.bit_length()) > CIFRE * 4:
            try:
                return math.pow(a, b)
            except OverflowError:
                raise Impossibile("il numero è troppo grande") from None
        return a ** int(b)
    if a < 0:
        raise Impossibile("radice di un numero negativo")
    return math.pow(a, b)


def rata(capitale, tasso_annuo, rate, per_anno=12):
    """Rate uguali di un prestito (alla francese). tasso_annuo in percento."""
    capitale, tasso, rate = Fraction(numero(capitale)), Fraction(numero(tasso_annuo)) / 100 / numero(per_anno), numero(rate)
    if rate <= 0 or rate > 2000 or int(rate) != rate:
        raise Impossibile("numero di rate sbagliato")
    if not tasso:
        return capitale / rate
    return float(capitale) * float(tasso) / -math.expm1(-float(rate) * math.log1p(float(tasso)))


def minuti(x):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", x) if isinstance(x, str) else None
    if not m or int(m[1]) > 24 or int(m[2]) > 59:
        raise Impossibile("gli orari si scrivono così: '22:47'")
    return int(m[1]) * 60 + int(m[2])


def durata(da, a):
    """Da un orario all'altro, anche passando la mezzanotte."""
    m = (minuti(a) - minuti(da)) % 1440
    return f"{m // 60} ore e {m % 60} minuti ({m} minuti)"


def piu_mesi(d, n):
    d, n = data(d), int(numero(n))
    anno, mese = divmod(d.year * 12 + d.month - 1 + n, 12)
    for giorno in (d.day, 30, 29, 28):
        try:
            return datetime.date(anno, mese + 1, giorno)
        except ValueError:
            continue
    raise Impossibile("la data è fuori dal calendario")


def fattoriale(n):
    n = numero(n)
    if n < 0 or n != int(n) or n > 1000:
        raise Impossibile("fattoriale troppo grande")
    return math.factorial(int(n))


def combinazioni(n, k):
    n, k = int(numero(n)), int(numero(k))
    if not 0 <= k <= n <= 5000:
        raise Impossibile("combinazioni fuori misura")
    return math.comb(n, k)


def arrotonda(x, cifre=0):
    """Come si fa con gli euro: 0,125 diventa 0,13."""
    if abs(numero(cifre)) > 30:
        raise Impossibile("troppe cifre da arrotondare")
    x, p = Fraction(numero(x)), Fraction(10) ** int(cifre)
    return Fraction(math.floor(abs(x) * p + Fraction(1, 2)), 1) / p * (1 if x >= 0 else -1)


def elenco(a):
    return list(a[0]) if len(a) == 1 and isinstance(a[0], (list, tuple)) else list(a)


def conta(testo, pezzo):
    if not isinstance(testo, str) or not isinstance(pezzo, str) or not pezzo:
        raise Impossibile("conta vuole due testi")
    return testo.lower().count(pezzo.lower())


FUNZIONI = {
    "round": arrotonda, "abs": lambda x: abs(numero(x)), "sum": lambda *a: sum(map(numero, elenco(a))), "min": lambda *a: min(map(numero, elenco(a))), "max": lambda *a: max(map(numero, elenco(a))),
    "len": lambda x: len(x), "sqrt": lambda x: potenza(x, Fraction(1, 2)), "ceil": lambda x: math.ceil(numero(x)), "floor": lambda x: math.floor(numero(x)),
    "ln": lambda x: math.log(numero(x)), "log10": lambda x: math.log10(numero(x)), "exp": lambda x: math.exp(numero(x)),
    "sin": lambda g: math.sin(math.radians(numero(g))), "cos": lambda g: math.cos(math.radians(numero(g))), "tan": lambda g: math.tan(math.radians(numero(g))),
    "factorial": fattoriale, "comb": combinazioni, "payment": rata,
    "days": lambda a, b: (data(b) - data(a)).days, "add_days": lambda d, n: data(d) + datetime.timedelta(int(numero(n))), "add_months": piu_mesi,
    "weekday": lambda d: GIORNI[data(d).weekday()], "duration": durata, "count": conta,
}
OPERAZIONI = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: lambda a, b: Fraction(a) / Fraction(b), ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: potenza}


def valuta(n, nomi):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str)) and not isinstance(n.value, bool):
        return n.value if isinstance(n.value, str) else esatto(n.value)
    if isinstance(n, ast.Name):
        if n.id not in nomi:
            raise Impossibile(f"«{n.id}» non è stato definito prima")
        return nomi[n.id]
    if isinstance(n, (ast.List, ast.Tuple)):
        return [valuta(x, nomi) for x in n.elts]
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        x = numero(valuta(n.operand, nomi))
        return -x if isinstance(n.op, ast.USub) else x
    if isinstance(n, ast.BinOp) and type(n.op) in OPERAZIONI:
        a, b = numero(valuta(n.left, nomi)), numero(valuta(n.right, nomi))
        return esatto(OPERAZIONI[type(n.op)](a, b))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNZIONI and not n.keywords:
        return esatto(FUNZIONI[n.func.id](*(valuta(x, nomi) for x in n.args)))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id not in FUNZIONI:
        raise Impossibile(f"{n.func.id} non esiste, ci sono solo: {', '.join(FUNZIONI)}. Per le rate di un prestito: payment(capitale, tasso annuo in percento, numero di rate)")
    raise Impossibile("si possono usare solo numeri, + - * / // % **, elenchi e le funzioni indicate")


def scrivi(x):
    """Come si legge: intero, decimale esatto se finisce, altrimenti 12 cifre."""
    if isinstance(x, (int, Fraction)) and x.denominator == 1:
        return str(x.numerator)
    if isinstance(x, Fraction):
        return format(float(x), ".12g") if abs(x) < 10 ** 15 else f"{float(x):.12e}"
    return x.isoformat() if isinstance(x, datetime.date) else "[" + ", ".join(map(scrivi, x)) + "]" if isinstance(x, list) else str(x)


INGLESE = re.compile(r"\b(the|what|how|is|of)\b", re.I)


def senza_punti(righe, testo, domanda):
    """In italiano 1.687 euro sono milleseicento: il modello lo copia cosi' com'e' e qui diventerebbe 1,687. Si corregge solo se nel testo e' scritto con quel punto.
    testo: la domanda con i suoi documenti. La lingua si guarda solo in domanda: intorno ai documenti ci sono istruzioni in inglese."""
    if INGLESE.search(domanda):  # in inglese il punto e' la virgola
        return righe
    for n in set(re.findall(r"(?<![\d.,])[1-9]\d{0,2}(?:\.\d{3})+(?![\d]|[.,]\d)", testo)):
        righe = re.sub(rf"(?<![\d.]){re.escape(n)}(?![\d.])", n.replace(".", ""), righe)
    return righe


def dimenticati(righe, domanda):
    """I numeri della domanda che nei conti non compaiono, nemmeno come percentuale (22% e' anche 0.22, 1.22 e 0.78) o come mesi.
    Con la calcolatrice in mano il modello corre: di «aumenta del 75% dell'indice, che è il 5,4%» usava solo il 5,4."""
    usati = {Fraction(n) for n in re.findall(r"\d+(?:\.\d+)?", righe)}
    usati |= {Fraction(int(m), 60) for m in re.findall(r"\d+", righe)}
    fuori = []
    for v, scritto in documenti.cifre(domanda).items():
        if scritto[0].isdigit():
            n = Fraction(v)
            if not usati & {n, n / 100, 1 + n / 100, 1 - n / 100, n * 12, n / 12, n / 1000, n * 1000, n - 1, n / 1200}:
                fuori.append(scritto)
    return fuori


def calcola(righe, nomi=None):
    """[(riga, risultato)]. Ogni riga è un conto, o «nome = conto» per riusarlo dopo, anche nella prossima chiamata se nomi è lo stesso. Si ferma al primo errore e lo dice nel risultato."""
    fatte, nomi = [], {} if nomi is None else nomi
    if len(righe) > 4000:
        return [("", "errore: troppi conti insieme")]
    for riga in re.split(r"[\n;]", righe)[:60]:
        riga = riga.split("#")[0].strip()
        if not riga:
            continue
        try:
            albero = ast.parse(riga, mode="exec").body
            if len(albero) != 1 or not isinstance(albero[0], (ast.Expr, ast.Assign)) or isinstance(albero[0], ast.Assign) and not (len(albero[0].targets) == 1 and isinstance(albero[0].targets[0], ast.Name)):
                raise Impossibile("ogni riga è un conto, oppure nome = conto")
            valore = valuta(albero[0].value, nomi)
            if isinstance(albero[0], ast.Assign):
                nomi[albero[0].targets[0].id] = valore
            fatte.append((riga, scrivi(valore)))
        except (Impossibile, SyntaxError, ZeroDivisionError, OverflowError, ValueError, TypeError, RecursionError, MemoryError) as e:
            perche = str(e) if isinstance(e, Impossibile) else "diviso per zero" if isinstance(e, ZeroDivisionError) else "non è scritto bene. Una riga per conto, senza cicli. Per le rate di un prestito: payment(capitale, tasso annuo in percento, numero di rate)"
            fatte.append((riga, f"errore: {perche}"))
            break
    return fatte
