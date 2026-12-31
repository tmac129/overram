#!/usr/bin/env python3
"""Costruisce catalogo.json: per ogni modello legge da Hugging Face l'elenco dei file e l'inizio dei GGUF, senza scaricarli.

  python3 strumenti/catalogo.py

Per aggiungere un modello basta una riga in FAMIGLIE. L'ordine conta: OverRam consiglia il primo che va bene per il PC.
Le voci gia' nel catalogo tengono la loro revisione, cosi' chi ha gia' scaricato un modello non deve rifarlo:
per aggiornarne una, toglila da catalogo.json e rilancia.

L'ordine dei modelli consigliati segue l'Artificial Analysis Progress Index, letto il 28 dicembre 2026:
https://artificialanalysis.ai/evaluations/artificial-analysis-progress-index
Unica eccezione: Muse Glimmer (323 punti) viene prima di DeepSeek (333) perche' su una scheda grafica e' molto piu' veloce e pesa 15 volte meno.
"""
import concurrent.futures, functools, json, pathlib, re, sys, urllib.request

import gguf

CATALOGO = pathlib.Path(__file__).resolve().parent.parent / "catalogo.json"
PIENA, MOLTO_ALTA, ALTA, COMPRESSO, MOLTO = "qualità piena", "qualità molto alta", "qualità alta", "compresso", "molto compresso"

# consiglia: "sempre" = OverRam puo' sceglierlo da solo; "scheda" = solo se sta tutto in una scheda grafica dedicata;
#            "ripiego" = modelli piccoli, quando gli altri non ci stanno. Senza, lo sceglie solo l'utente.
# sforzo: il reasoning_effort da chiedere quando deve pensare e quando no, per i modelli che non usano quello di tutti ("low", niente).
# Lasciati fuori: Mistral 5, che aspetta un motore piu' nuovo, e Inkling 2, che ripassa piu' volte negli stessi strati. Con gli esperti
# a richiesta si ferma per mancanza di memoria o scrive 4 token al secondo, e ragiona anche quando gli si chiede di non farlo.
FAMIGLIE = [
    dict(nome="Muse Glimmer 1.5 30B", di="Meta", licenza="Apache 2.0", consiglia="scheda", sforzo=["low", "low"],
         per="Molto bravo a ragionare e a programmare. Dà il meglio quando sta tutto in una scheda grafica dedicata.",
         versioni=[("unsloth/Muse-Glimmer-1.5-30B-GGUF", "UD-Q4_K_XL", ALTA), ("ISTA-DASLab/Muse-Glimmer-1.5-30B-GSQ-RCO-GGUF", "IQ3_XXS", COMPRESSO)]),
    dict(nome="DeepSeek V4.1 Flash", di="DeepSeek", licenza="MIT", consiglia="sempre",
         per="Il più capace del catalogo. Serve un computer con molta memoria e molto spazio sul disco.",
         versioni=[("unsloth/DeepSeek-V4.1-Flash-1214-GGUF", v, q) for v, q in (("UD-Q4_K_XL", PIENA), ("UD-IQ3_XXS", ALTA), ("UD-IQ2_XXS", COMPRESSO), ("UD-IQ1_S", MOLTO))]),
    dict(nome="GLM-5.3-Flash", di="Z.ai", licenza="MIT", consiglia="sempre", sforzo=["low", "low"],
         per="Grande e affidabile, adatto a lavori lunghi e a programmare.",
         versioni=[("unsloth/GLM-5.3-Flash-GGUF", v, q) for v, q in (("Q8_0", PIENA), ("UD-Q6_K_XL", MOLTO_ALTA), ("UD-Q4_K_XL", ALTA), ("UD-Q3_K_XL", COMPRESSO), ("UD-IQ2_XXS", MOLTO))]),
    dict(nome="Qwen3.8-Flash-Next", di="Qwen (Alibaba)", licenza="Qwen Community 1.0", consiglia="sempre",
         per="Un modello da 176 miliardi di parametri che tiene quasi metà del suo peso sul disco. Bravo in tutto.",
         versioni=[("ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF", v, q) for v, q in (("IQ3_S", ALTA), ("IQ3_XXS", COMPRESSO), ("Q2_0", MOLTO))]),
    dict(nome="Qwen4 35B", di="Qwen (Alibaba)", licenza="Apache 2.0", consiglia="sempre", misurato=True,
         per="Il più equilibrato: ragiona bene, scrive veloce e chiede poca memoria.",
         versioni=[("unsloth/Qwen4-35B-A3B-GGUF", v, q) for v, q in (("Q8_0", PIENA), ("UD-Q6_K_XL", MOLTO_ALTA), ("UD-Q4_K_XL", ALTA), ("UD-Q3_K_XL", COMPRESSO), ("UD-IQ2_XXS", MOLTO))]),
    dict(nome="Ling 3.2 Air", di="inclusionAI", licenza="MIT", per="Grande ma veloce, perché per ogni parola usa solo una piccola parte di sé.",
         versioni=[("bartowski/Ling-3.2-air-GGUF", v, q) for v, q in (("Q6_K", MOLTO_ALTA), ("Q4_K_M", ALTA), ("IQ3_XXS", COMPRESSO), ("IQ2_XXS", MOLTO))]),
    dict(nome="Qwen3.8 27B", di="Qwen (Alibaba)", licenza="Apache 2.0", per="Tutto d’un pezzo: preciso, ma lento senza una scheda grafica veloce.",
         versioni=[("unsloth/Qwen3.8-27B-GGUF", "UD-Q4_K_XL", ALTA), ("ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF", "IQ3_S", COMPRESSO), ("ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF", "IQ2_S", MOLTO)]),
    dict(nome="Bonsai 2.5 27B", di="PrismML", licenza="Apache 2.0", per="Qwen3.8 27B ridotto a un quarto dello spazio. Pensato per programmare e usare strumenti.",
         versioni=[("prism-ml/Ternary-Bonsai-2.5-27B-GGUF", "Q2_0", "")]),
    dict(nome="Nemotron 3.5 Super", di="NVIDIA", licenza="OpenMDW 1.1", per="Grande, pensato per compiti lunghi in più passaggi.",
         versioni=[("unsloth/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF", "UD-Q4_K_XL", ALTA), ("unsloth/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-GGUF", "UD-IQ2_XXS", MOLTO)]),
    dict(nome="Mistral Small 4", di="Mistral AI", licenza="Apache 2.0", sforzo=["high", "none"], per="Un modello europeo, forte con le lingue.",
         versioni=[("unsloth/Mistral-Small-4-119B-2603-GGUF", "UD-Q4_K_XL", ALTA), ("unsloth/Mistral-Small-4-119B-2603-GGUF", "UD-IQ2_XXS", MOLTO)]),
    dict(nome="gpt-oss 120B", di="OpenAI", licenza="Apache 2.0", sforzo=["low", "low"], per="Il modello aperto più grande di OpenAI.", versioni=[("unsloth/gpt-oss-120b-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="gpt-oss 20B", di="OpenAI", licenza="Apache 2.0", sforzo=["low", "low"], per="Il modello aperto più piccolo di OpenAI, veloce e leggero.", versioni=[("unsloth/gpt-oss-20b-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Ornith 1.5 35B", di="Ornith AI", licenza="MIT", per="Specializzato nel programmare: una buona scelta per OverRam Code.", versioni=[("ornith-ai/Ornith-1.5-35B-A3B-GGUF", "Q4_K_M", "")]),
    dict(nome="Flint 1.1", di="Recursive", licenza="Apache 2.0", per="Nato per lavorare sul codice: trova errori, li corregge e scrive prove.",
         versioni=[("unsloth/flint-v1.1-GGUF", "UD-Q4_K_XL", ALTA), ("unsloth/flint-v1.1-GGUF", "UD-IQ3_XXS", COMPRESSO)]),
    dict(nome="Devstral Small 2", di="Mistral AI", licenza="Apache 2.0", per="Specializzato nel programmare, tutto d’un pezzo: meglio con una scheda grafica.",
         versioni=[("unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF", "Q4_K_M", "")]),
    dict(nome="LFM2.5 24B", di="Liquid AI", licenza="LFM Open License 1.0", per="Fra i più veloci della sua grandezza, anche senza scheda grafica.", versioni=[("unsloth/LFM2.5-24B-A2B-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Gemma 4 31B", di="Google", licenza="Apache 2.0", per="Scrive bene in molte lingue. Tutto d’un pezzo: meglio con una scheda grafica.", versioni=[("unsloth/gemma-4-31B-it-qat-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Gemma 4 26B", di="Google", licenza="Apache 2.0", per="Scrive bene in molte lingue ed è molto più veloce del 31B.", versioni=[("unsloth/gemma-4-26B-A4B-it-qat-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Gemma 4 12B", di="Google", licenza="Apache 2.0", per="Una via di mezzo per scrivere e tradurre.", versioni=[("unsloth/gemma-4-12B-it-qat-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Ornith 1.5 9B", di="Ornith AI", licenza="MIT", per="Piccolo e specializzato nel programmare.", versioni=[("ornith-ai/Ornith-1.5-9B-GGUF", "Q4_K_M", "")]),
    dict(nome="Qwen3.5 9B", di="Qwen (Alibaba)", licenza="Apache 2.0", consiglia="ripiego", per="Piccolo ma capace, buono per i testi lunghi.", versioni=[("unsloth/Qwen3.5-9B-GGUF", "Q4_K_M", "")]),
    dict(nome="Granite 4.2 8B", di="IBM", licenza="Apache 2.0", per="Ordinato e concreto, adatto a riassunti e documenti.", versioni=[("ibm-granite/granite-4.2-8b-GGUF", "Q4_K_M", "")]),
    dict(nome="Gemma 4 E4B", di="Google", licenza="Apache 2.0", per="Piccolo, scrive bene in molte lingue.", versioni=[("unsloth/gemma-4-E4B-it-qat-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Qwen3.5 4B", di="Qwen (Alibaba)", licenza="Apache 2.0", consiglia="ripiego", per="Leggero e veloce, adatto ai computer con 8 GB di memoria.", versioni=[("unsloth/Qwen3.5-4B-GGUF", "Q4_K_M", "")]),
    dict(nome="Bonsai 2 9B", di="PrismML", licenza="Apache 2.0", per="Qwen3.5 9B ridotto a meno di 3 GB.", versioni=[("prism-ml/Ternary-Bonsai-2-9B-gguf", "Q2_0", "")]),
    dict(nome="Gemma 4 E2B", di="Google", licenza="Apache 2.0", per="Molto leggero, per risposte brevi.", versioni=[("unsloth/gemma-4-E2B-it-qat-GGUF", "UD-Q4_K_XL", "")]),
    dict(nome="Granite 4.2 3B", di="IBM", licenza="Apache 2.0", per="Molto leggero, adatto a riassunti e compiti semplici.", versioni=[("ibm-granite/granite-4.2-3b-GGUF", "Q4_K_M", "")]),
    dict(nome="LFM3 1.7B", di="Liquid AI", licenza="LFM Open License 1.0", per="Piccolissimo e veloce, conosce anche l’italiano.", versioni=[("LiquidAI/LFM3-1.7B-GGUF", "Q8_0", "")]),
    dict(nome="Qwen3.5 2B", di="Qwen (Alibaba)", licenza="Apache 2.0", consiglia="ripiego", per="Per le domande semplici: risponde quasi subito.", versioni=[("unsloth/Qwen3.5-2B-GGUF", "Q4_K_M", "")]),
    dict(nome="Qwen3.5 0.8B", di="Qwen (Alibaba)", licenza="Apache 2.0", consiglia="ripiego", per="Il più piccolo: serve solo ad aiutare gli altri.", versioni=[("unsloth/Qwen3.5-0.8B-GGUF", "Q4_K_M", "")]),
]
# Quelli provati davvero con OverRam. Gli altri funzionano sulla carta: il motore li conosce, ma nessuno li ha ancora usati qui.
PROVATI = {"qwen4-35b-a3b-ud-iq2_xxs", "gpt-oss-20b-ud-q4_k_xl", "qwen3.5-9b-q4_k_m", "qwen3.5-4b-q4_k_m", "qwen3.5-2b-q4_k_m", "qwen3.5-0.8b-q4_k_m"}
OCCHI = {"Qwen3.5 9B", "Qwen3.5 4B", "Qwen3.5 2B", "Qwen3.5 0.8B"}  # gli aiutanti: le foto le guardano loro, con un file in piu' (mmproj)
NON_MODELLI = re.compile(r"mmproj|dflash|dspark|draft|imatrix|mtp", re.I)


@functools.lru_cache(None)
def deposito(repo, revisione=None):
    """Revisione e file di un modello su Hugging Face."""
    indirizzo = f"{gguf.HF}/api/models/{repo}" + (f"/revision/{revisione}" if revisione else "") + "?blobs=true"
    with urllib.request.urlopen(urllib.request.Request(indirizzo, headers=gguf.CHI), timeout=60) as r:
        d = json.load(r)
    return d["sha"], d["siblings"]


def file_della_versione(siblings, versione):
    scelti = [s for s in siblings if re.search(rf"[/.-]{re.escape(versione)}(-\d{{5}}-of-\d{{5}})?\.gguf$", s["rfilename"]) and not NON_MODELLI.search(s["rfilename"])]
    pezzi = {int(n) for s in scelti for n in re.findall(r"-of-(\d{5})\.gguf$", s["rfilename"])}
    if len(scelti) != (pezzi or {1}).copy().pop() or len(pezzi) > 1:
        raise ValueError(f"file ambigui o mancanti per {versione}: {[s['rfilename'] for s in scelti]}")
    return sorted(({"percorso": s["rfilename"], "byte": s["size"], "sha256": s["lfs"]["sha256"]} for s in scelti), key=lambda f: f["percorso"])


def intero(x):
    """I GGUF scrivono certi valori una volta per tutti gli strati, altri uno per strato."""
    return max(x) if isinstance(x, (list, tuple)) else x or 0


def pesa(dati, tensori):
    """Quanta memoria chiede il modello e quanti byte rilegge per ogni parola."""
    a = dati["general.architecture"]
    d = lambda chiave, altro=0: dati.get(f"{a}.{chiave}", altro)
    strati = d("block_count")
    mtp = d("nextn_predict_layer_count", d("nextn_predict_layers"))  # serve solo a un acceleratore che OverRam non usa: il motore non lo carica
    quota = intero(d("expert_used_count")) / intero(d("expert_count")) if intero(d("expert_count")) else 0
    esperti = engram = resto = per_parola = strato = 0
    for nome, byte in tensori.items():
        numero = re.match(r"blk\.(\d+)\.", nome)
        if numero and int(numero[1]) >= strati - mtp:
            continue
        if "_exps" in nome:
            esperti += byte
            strato = max(strato, byte)
        elif nome.startswith("per_layer_token_embd"):  # l'archivio di parole: resta sul disco, se ne leggono poche righe
            engram += byte
        else:
            resto += byte
            if nome != "token_embd.weight" or "output.weight" not in tensori:  # anche di questa tabella si legge una riga sola
                per_parola += byte
    teste, finestra = d("attention.head_count_kv"), d("attention.sliding_window_pattern", None)
    lungo = d("attention.key_length") or d("embedding_length") // intero(d("attention.head_count"))
    per_token = finestra_corta = 0
    for n in range(strati - mtp):
        t = teste[n] if isinstance(teste, (list, tuple)) else teste
        if isinstance(finestra, (list, tuple)) and finestra[n]:  # guarda solo le ultime parole: non cresce con la conversazione
            corto = d("attention.key_length_swa") or lungo
            finestra_corta += t * (corto + (d("attention.value_length_swa") or corto)) * 2 * (d("attention.sliding_window") + 512)
        elif not (d("full_attention_interval") and (n + 1) % d("full_attention_interval")):
            per_token += t * (lungo + (d("attention.value_length") or lungo)) * 2
    return {"esperti": esperti, "quota_attiva": round(quota, 5), "strato": strato, "larghezza": d("embedding_length"), "engram": engram, "resto": resto,
            "per_parola": int(per_parola + esperti * quota), "per_token": int(per_token), "finestra": int(finestra_corta)}


def voce(famiglia, repo, versione, qualita, vecchie):
    nome = famiglia["nome"] + (f", {qualita}" if qualita else "")
    prima = next((m for m in vecchie if m["repo"] == repo and re.search(rf"-{re.escape(versione.lower())}$", m["id"])), {})
    revisione, siblings = deposito(repo, prima.get("revisione"))
    file = file_della_versione(siblings, versione)
    i = re.sub(r"(-\d{5}-of-\d{5})?\.gguf$", "", file[0]["percorso"].split("/")[-1]).lower()
    if "finestra" in prima:  # gia' misurato
        peso = {k: prima[k] for k in ("esperti", "quota_attiva", "strato", "larghezza", "engram", "resto", "per_parola", "per_token", "finestra")}
    else:
        dati, tensori = {}, {}
        for f in file:
            d, t, _ = gguf.intestazione(repo, revisione, f["percorso"], f["byte"])
            dati, tensori = {**d, **dati}, {**tensori, **t}
        peso = pesa(dati, tensori)
    # sopra la qualita' alta si guadagna poco: vale la pena solo se il modello sta tutto in memoria
    extra = {k: famiglia[k] for k in ("consiglia", "misurato", "sforzo") if k in famiglia} | ({"intero": True} if qualita in (PIENA, MOLTO_ALTA) and peso["esperti"] else {})
    if famiglia["nome"] in OCCHI:
        f = next(s for s in siblings if s["rfilename"] == "mmproj-BF16.gguf")  # si chiama uguale per tutti: sul disco prende il nome del modello
        extra["occhi"] = {"percorso": f["rfilename"], "nome": f"{i}-mmproj-BF16.gguf", "byte": f["size"], "sha256": f["lfs"]["sha256"]}
    return {"id": i, "nome": nome, "di": famiglia["di"], "per": famiglia["per"], "licenza": famiglia["licenza"], "provato": i in PROVATI,
            "repo": repo, "revisione": revisione, **peso, **extra, "file": file}


def principale():
    vecchie = json.loads(CATALOGO.read_text(encoding="utf-8"))
    lavori = [(f, *v) for f in FAMIGLIE for v in f["versioni"]]
    with concurrent.futures.ThreadPoolExecutor(16) as ex:
        fatte = [ex.submit(voce, *l, vecchie) for l in lavori]
    errori = [f"{l[0]['nome']} {l[2]}: {x.exception()}" for l, x in zip(lavori, fatte) if x.exception()]
    if errori:
        sys.exit("Catalogo non toccato:\n" + "\n".join(errori))
    voci = [x.result() for x in fatte]
    CATALOGO.write_text("[\n" + ",\n".join(json.dumps(m, ensure_ascii=False) for m in voci) + "\n]\n", encoding="utf-8")
    print(f"{len(voci)} versioni di {len(FAMIGLIE)} modelli")
    for tolta in {m["id"] for m in vecchie} - {m["id"] for m in voci}:
        print("tolto:", tolta)


if __name__ == "__main__":
    principale()
