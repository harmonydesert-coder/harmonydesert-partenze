
import json
import re
import unicodedata
from datetime import date, datetime, timezone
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
    "Escapade à l'erg Chegaga": "Escursione nell'Erg Chegaga",
    "A l'ombre du Tamaris": "All'ombra del tamarisco",
    "L'esprit du désert": "Lo spirito del deserto",
    "Au coeur du Sahara": "Nel cuore del Sahara",
    "Les confins du Sahara": "Ai confini del Sahara",
    "Transhumance Saharienne": "Transumanza sahariana",
    "Trek & Yoga": "Trekking e yoga",
     "Trek & Yoga Avec Jézahel -": "Trekking e yoga con Jézahel",
    'Trek "erg Chegaga" confort': "Trekking comfort nell'Erg Chegaga",
}

LIVELLI = {
    "facile": "Facile",
    "intermediaire": "Intermedio",
    "sportif": "Impegnativo",
}

MESI = {
    "janvier": 1, "fevrier": 2, "mars": 3,
    "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "decembre": 12,
}

def pulisci(testo):
    return " ".join(testo.replace("\xa0", " ").split())

def chiave(testo):
    testo = unicodedata.normalize("NFKD", testo)
    return "".join(
        c for c in testo if not unicodedata.combining(c)
    ).lower().strip()

def estrai_date(testo, anno):
    match = re.search(
        r"Du\s+(\d{1,2})/(\d{1,2})\s+au\s+"
        r"(\d{1,2})/(\d{1,2})",
        testo, re.I
    )
    if not match:
        raise ValueError("Date non riconosciute: " + testo)

    g1, m1, g2, m2 = map(int, match.groups())
    inizio = date(anno, m1, g1)
    anno_fine = anno + (m2 < m1)
    fine = date(anno_fine, m2, g2)

    durata = (fine - inizio).days + 1
    if durata < 2 or durata > 40:
        raise ValueError("Intervallo date anomalo: " + testo)

    return inizio, fine

def leggi_viaggio(cella, durata_calendario):
    testo = pulisci(cella.get_text(" ", strip=True))

    match = re.search(r"\b(\d+)\s+jours?\b", testo, re.I)

    if match:
        nome = pulisci(testo[:match.start()])
    else:
        nome = pulisci(testo.split(" - ")[0])

    durata_dichiarata = None
    if match and not re.search(
        r"\bdont\s+\d+\s+jours?", testo, re.I
    ):
        if re.search(r"\b\d+\s+jours?\s+[aà]\s+pied", testo, re.I):
            durata_dichiarata = None
        else:
            durata_dichiarata = int(match.group(1))
    elif match:
        durata_dichiarata = int(match.group(1))

    cammino = re.search(
        r"\bdont\s+(\d+)\s+jours?\b",
        testo, re.I
    )
    if not cammino:
        cammino = re.search(
            r"\b(\d+)\s+jours?\s+[aà]\s+pied\b",
            testo, re.I
        )

    giorni_trekking = (
        int(cammino.group(1)) if cammino else None
    )

    livello = None
    testo_norm = chiave(testo)

    for francese, italiano in LIVELLI.items():
        if re.search(r"\b" + francese + r"\b", testo_norm):
            livello = italiano
            break

    traduzioni_norm = {
        chiave(k): v for k, v in TRADUZIONI.items()
    }
    nome_italiano = traduzioni_norm.get(
        chiave(nome), nome
    )

    if durata_dichiarata is not None:
        if durata_dichiarata != durata_calendario:
            raise ValueError(
                "Durata non coerente con le date: " + testo
            )

    if giorni_trekking is not None:
        if giorni_trekking > durata_calendario:
            raise ValueError(
                "Giorni trekking superiori alla durata: " + testo
            )

    return (
        nome,
        nome_italiano,
        durata_calendario,
        giorni_trekking,
        livello
    )

def aggiorna():
    risposta = requests.get(
        URL,
        timeout=30,
        headers={
            "User-Agent": "Mozilla/5.0 HarmonyDesertCalendar/1.0"
        }
    )
    risposta.raise_for_status()
    soup = BeautifulSoup(risposta.text, "html.parser")

    partenze = []
    anno = None
    nomi_da_tradurre = set()
    avvisi = []
    date_viste = set()

    for elemento in soup.find_all(True):
        if elemento.name != "tr":
            testo = pulisci(
                elemento.get_text(" ", strip=True)
            )
            testo_norm = chiave(testo)

            if (
                len(testo) < 160
                and "prochains departs confirmes" in testo_norm
            ):
                anni = re.findall(r"20\d{2}", testo)
                mesi_trovati = [
                    numero for nome, numero in MESI.items()
                    if re.search(
                        r"\b" + nome + r"\b", testo_norm
                    )
                ]
                if anni and mesi_trovati:
                    anno = int(anni[0])
            continue

        celle = elemento.find_all(
            ["td", "th"], recursive=False
        )
        if len(celle) < 3:
            continue

        testo_date = pulisci(
            celle[0].get_text(" ", strip=True)
        )
        if not re.search(
            r"Du\s+\d{1,2}/\d{1,2}\s+au",
            testo_date, re.I
        ):
            continue

        if anno is None:
            raise ValueError(
                "Anno non identificato: " + testo_date
            )

        inizio, fine = estrai_date(testo_date, anno)
        durata_calendario = (fine - inizio).days + 1

        nome, nome_it, durata, trekking, livello = (
            leggi_viaggio(celle[1], durata_calendario)
        )

        testo_prezzo = pulisci(
            celle[2].get_text(" ", strip=True)
        )
        match_prezzo = re.search(
            r"(\d[\d\s]*)\s*€", testo_prezzo
        )
        if not match_prezzo:
            raise ValueError(
                "Prezzo mancante: " + testo_prezzo
            )

        prezzo = int(
            match_prezzo.group(1).replace(" ", "")
        )
        if prezzo < 100 or prezzo > 10000:
            raise ValueError(
                "Prezzo anomalo: " + testo_prezzo
            )

        if chiave(nome_it) == chiave(nome):
            if chiave(nome) not in [
                chiave(k) for k in TRADUZIONI
            ]:
                nomi_da_tradurre.add(nome)

        if trekking is None:
            avvisi.append(
                "Giorni trekking mancanti: "
                + nome + " " + inizio.isoformat()
            )

        if livello is None:
            avvisi.append(
                "Livello non indicato: "
                + nome + " " + inizio.isoformat()
            )

        identificativo = (
            inizio.isoformat(),
            fine.isoformat(),
            chiave(nome)
        )
        if identificativo in date_viste:
            raise ValueError(
                "Partenza duplicata: " + str(identificativo)
            )
        date_viste.add(identificativo)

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

    if len(partenze) < 50:
        raise ValueError(
            "Trovate solo "
            + str(len(partenze))
            + " partenze. Aggiornamento annullato."
        )

    partenze.sort(
        key=lambda p: (p["inizio"], p["nome"])
    )

    risultato = {
        "fonte": URL,
        "aggiornato_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "partenze": partenze,
        "nomi_da_tradurre": sorted(nomi_da_tradurre),
        "avvisi": avvisi
    }

    DESTINO.write_text(
        json.dumps(
            risultato,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("Salvate", len(partenze), "partenze.")
    print("Nomi da tradurre:", sorted(nomi_da_tradurre))
    print("Avvisi:", len(avvisi))

    for avviso in avvisi:
        print("ATTENZIONE:", avviso)

if __name__ == "__main__":
    aggiorna()
