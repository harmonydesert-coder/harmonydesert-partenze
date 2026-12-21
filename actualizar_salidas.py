
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

URL = "https://www.melodiedudesert.com/nos-voyages/prochains-d%C3%A9parts/"
DESTINO = Path("partenze.json")

TRADUZIONI = {
    "Aux portes du désert": "Alle porte del deserto",
    "Escapade aux dunes hurlantes": "Fuga tra le dune del deserto",
    "La caravane du désert": "La carovana del deserto",
    "Nomade du désert": "Nomade del deserto",
    "Erg Chegaga": "Erg Chegaga",
    "Escapade à l'erg Chegaga": "Escursione nell'Erg Chegaga",
    "A l'ombre du Tamaris": "All'ombra del tamarisco",
    "L'esprit du désert": "Lo spirito del deserto",
    "Au coeur du Sahara": "Nel cuore del Sahara",
    "Les confins du Sahara": "Ai confini del Sahara",
    "Transhumance Saharienne": "Transumanza sahariana",
    "Trek & Yoga": "Trekking e yoga",
}

LIVELLI = {
    "Facile": "Facile",
    "Intermédiaire": "Intermedio",
    "Sportif": "Impegnativo",
}

def pulisci(testo):
    return " ".join(testo.replace("\xa0", " ").split())

def chiave(testo):
    testo = unicodedata.normalize("NFKD", testo)
    return "".join(
        c for c in testo if not unicodedata.combining(c)
    ).lower().strip()

def data_viaggio(giorno, mese, anno):
    return date(int(anno), int(mese), int(giorno))

def estrai_date(testo, anno):
    match = re.search(
        r"Du\s+(\d{2})/(\d{2})\s+au\s+(\d{2})/(\d{2})",
        testo, re.I
    )
    if not match:
        raise ValueError("Date non riconosciute: " + testo)

    g1, m1, g2, m2 = map(int, match.groups())
    inizio = data_viaggio(g1, m1, anno)
    fine = data_viaggio(g2, m2, anno + (m2 < m1))
    if fine < inizio or (fine - inizio).days > 40:
        raise ValueError("Intervallo date anomalo")
    return inizio, fine

def leggi_viaggio(cella):
    testo = pulisci(cella.get_text(" ", strip=True))
    match = re.search(r"\b(\d+)\s+jours?\b", testo, re.I)
    if not match:
        raise ValueError("Durata non trovata: " + testo)

    nome = pulisci(testo[:match.start()])
    durata = int(match.group(1))

    cammino = re.search(
        r"(\d+)\s+jours?\s+(?:[aà]\s+)?pied",
        testo, re.I
    )
    giorni_trekking = int(cammino.group(1)) if cammino else None

    livello = None
    for francese, italiano in LIVELLI.items():
        if chiave(francese) in chiave(testo):
            livello = italiano
            break

    nome_italiano = next(
        (v for k, v in TRADUZIONI.items()
         if chiave(k) == chiave(nome)),
        nome
    )

    return nome, nome_italiano, durata, giorni_trekking, livello

def aggiorna():
    risposta = requests.get(
        URL,
        timeout=30,
        headers={"User-Agent": "Mozilla/5.0 HarmonyDesertCalendar/1.0"}
    )
    risposta.raise_for_status()
    soup = BeautifulSoup(risposta.text, "html.parser")

    partenze = []
    anno = None
    nomi_da_tradurre = set()

    for elemento in soup.find_all(["h1", "h2", "h3", "li", "tr"]):
        if elemento.name != "tr":
            intestazione = pulisci(elemento.get_text(" ", strip=True))
            if "Prochains départs confirmés" in intestazione:
                anni = re.findall(r"20\d{2}", intestazione)
                if anni:
                    anno = int(anni[-1])
            continue

        celle = elemento.find_all(["td", "th"], recursive=False)
        if len(celle) < 3:
            continue

        testo_date = pulisci(celle[0].get_text(" ", strip=True))
        if not re.search(r"Du\s+\d{2}/\d{2}\s+au", testo_date, re.I):
            continue

        if anno is None:
            raise ValueError("Anno non identificato")

        inizio, fine = estrai_date(testo_date, anno)
        nome, nome_it, durata, trekking, livello = leggi_viaggio(celle[1])

        testo_prezzo = pulisci(celle[2].get_text(" ", strip=True))
        match_prezzo = re.search(r"(\d[\d\s]*)\s*€", testo_prezzo)
        if not match_prezzo:
            raise ValueError("Prezzo mancante: " + testo_prezzo)

        prezzo = int(match_prezzo.group(1).replace(" ", ""))

        if nome_it == nome:
            nomi_da_tradurre.add(nome)

        partenze.append({
            "inizio": inizio.isoformat(),
            "fine": fine.isoformat(),
            "nome": nome_it,
            "nome_originale": nome,
            "giorni": durata,
            "giorni_trekking": trekking,
            "livello": livello,
            "prezzo_eur": prezzo
        })

    if len(partenze) < 5:
        raise ValueError(
            "Trovate troppo poche partenze. Aggiornamento annullato."
        )

    partenze.sort(key=lambda p: (p["inizio"], p["nome"]))

    risultato = {
        "fonte": URL,
        "aggiornato_utc": datetime.now(timezone.utc).isoformat(),
        "partenze": partenze,
        "nomi_da_tradurre": sorted(nomi_da_tradurre)
    }

    DESTINO.write_text(
        json.dumps(risultato, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"Salvate {len(partenze)} partenze.")
    print("Nomi da verificare:", sorted(nomi_da_tradurre))

if __name__ == "__main__":
    aggiorna()
