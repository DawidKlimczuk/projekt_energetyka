"""Klasyfikacja z wykorzystaniem drzewa decyzyjnego (uczenie nadzorowane).

Zadanie 1 – „cena_godzinowa”: czy dana godzina doby następnej będzie tania, przeciętna czy droga
    w porównaniu z pozostałymi godzinami tej doby. Klasa wyznaczana jest przez dyskretyzację ceny
    standaryzowanej w obrębie doby (z = (cena − średnia dobowa) / odchylenie dobowe) – progi to
    tercyle z w zbiorze uczącym, więc klasy są równoliczne. Standaryzacja w obrębie doby usuwa
    zmiany ogólnego poziomu cen między latami (np. kryzys energetyczny 2022 r.), a wynik ma
    praktyczne zastosowanie: wskazuje godziny, w których opłaca się przesunąć zużycie energii
    (ładowanie samochodów elektrycznych, pompy ciepła, magazyny energii).

Zadanie 2 – „klaster_cen”: łączenie metody nienadzorowanej z nadzorowaną. Etykiety klas to
    klastry dobowych profili cen wyznaczone metodą k-średnich (src/klasteryzacja.py), a drzewo
    decyzyjne uczy się przewidywać klaster doby następnej na podstawie prognozy pogody i kalendarza.
    Pozwala to z wyprzedzeniem określić oczekiwany kształt krzywej cen na następną dobę.

W obu zadaniach wykorzystano wyłącznie cechy znane w dobie D−1 (kalendarz i pogoda – w danych
historycznych wartości rzeczywiste zamiast prognoz, jak w modelu prognostycznym). Zbiór uczący:
2022–2025, testowy: 2026. Głębokość drzewa dobrano walidacją chronologiczną (TimeSeriesSplit).
"""
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.tree import DecisionTreeClassifier, export_text

from src import baza_danych
from src.konfiguracja import POCZATEK_TESTU

KLASY_CENY = ["tania", "przeciętna", "droga"]
CECHY_GODZINOWE = ["godzina", "dzien_tygodnia", "miesiac", "swieto", "temperatura_c", "wiatr_100m_ms",
                   "promieniowanie_wm2", "zachmurzenie_proc"]
CECHY_DOBOWE = ["dzien_tygodnia", "miesiac", "swieto", "temperatura_c", "wiatr_100m_ms",
                "promieniowanie_wm2", "zachmurzenie_proc"]
NAZWY_CECH = {
    "godzina": "godzina doby", "dzien_tygodnia": "dzień tygodnia", "miesiac": "miesiąc", "swieto": "święto",
    "temperatura_c": "temperatura", "wiatr_100m_ms": "wiatr 100 m", "promieniowanie_wm2": "promieniowanie",
    "zachmurzenie_proc": "zachmurzenie",
}
GLEBOKOSCI = range(1, 16)
GLEBOKOSC_REGUL = 3  # płytkie drzewo do prezentacji reguł decyzyjnych


# ---------------------------------------------------------------------------
# Przygotowanie danych
# ---------------------------------------------------------------------------
def dane_cena_godzinowa(zbior):
    """Zbiór godzinowy z ceną standaryzowaną w obrębie doby i klasą ceny."""
    dane = zbior.copy()
    dobowe = dane.groupby("data")["cena_pln_mwh"]
    dane["cena_z"] = (dane["cena_pln_mwh"] - dobowe.transform("mean")) / (dobowe.transform("std") + 1e-9)
    uczacy = dane["czas_lokalny"] < POCZATEK_TESTU
    progi = dane.loc[uczacy, "cena_z"].quantile([1 / 3, 2 / 3]).to_list()
    dane["klasa"] = pd.cut(dane["cena_z"], [-np.inf, *progi, np.inf], labels=KLASY_CENY).astype(str)
    return dane, progi


def dane_klaster_cen(zbior):
    """Średnie dobowe pogody i kalendarz wraz z klastrem profilu cen (K-means) jako klasą."""
    dobowe = zbior.groupby("data").agg(
        dzien_tygodnia=("dzien_tygodnia", "first"), miesiac=("miesiac", "first"), swieto=("swieto", "first"),
        temperatura_c=("temperatura_c", "mean"), wiatr_100m_ms=("wiatr_100m_ms", "mean"),
        promieniowanie_wm2=("promieniowanie_wm2", "mean"), zachmurzenie_proc=("zachmurzenie_proc", "mean"))
    klastry = baza_danych.wczytaj("SELECT data, nazwa_klastra FROM v_klastry_doby WHERE zmienna = 'ceny'")
    dane = dobowe.join(klastry.set_index("data")["nazwa_klastra"].rename("klasa"), how="inner")
    dane["czas_lokalny"] = dane.index
    return dane


# ---------------------------------------------------------------------------
# Uczenie i ocena
# ---------------------------------------------------------------------------
def miary(rzeczywiste, przewidziane):
    return {"dokladnosc": accuracy_score(rzeczywiste, przewidziane),
            "dokladnosc_zrownowazona": balanced_accuracy_score(rzeczywiste, przewidziane),
            "f1_makro": f1_score(rzeczywiste, przewidziane, average="macro")}


def dobierz_glebokosc(uczacy, cechy):
    """Średnia dokładność na zbiorze uczącym i walidacyjnym dla kolejnych głębokości drzewa."""
    wyniki = []
    podzial = TimeSeriesSplit(n_splits=5)
    for glebokosc in GLEBOKOSCI:
        ucz, wal = [], []
        for idx_ucz, idx_wal in podzial.split(uczacy):
            drzewo = DecisionTreeClassifier(max_depth=glebokosc, min_samples_leaf=20, random_state=42)
            drzewo.fit(uczacy[cechy].iloc[idx_ucz], uczacy["klasa"].iloc[idx_ucz])
            ucz.append(drzewo.score(uczacy[cechy].iloc[idx_ucz], uczacy["klasa"].iloc[idx_ucz]))
            wal.append(drzewo.score(uczacy[cechy].iloc[idx_wal], uczacy["klasa"].iloc[idx_wal]))
        wyniki.append({"glebokosc": glebokosc, "dokladnosc_uczenie": np.mean(ucz),
                       "dokladnosc_walidacja": np.mean(wal)})
    return pd.DataFrame(wyniki)


def klasyfikuj(dane, cechy, zadanie, model_bazowy):
    """Dobór głębokości, uczenie drzewa na latach 2022–2025 i ocena na 2026 r.
    model_bazowy(uczacy, testowy) zwraca przewidywania prostej reguły odniesienia."""
    uczacy = dane[dane["czas_lokalny"] < POCZATEK_TESTU]
    testowy = dane[dane["czas_lokalny"] >= POCZATEK_TESTU]
    glebokosc = dobierz_glebokosc(uczacy, cechy)
    najlepsza = int(glebokosc.loc[glebokosc["dokladnosc_walidacja"].idxmax(), "glebokosc"])

    drzewo = DecisionTreeClassifier(max_depth=najlepsza, min_samples_leaf=20, random_state=42)
    drzewo.fit(uczacy[cechy], uczacy["klasa"])
    przewidziane = drzewo.predict(testowy[cechy])
    proste = DecisionTreeClassifier(max_depth=GLEBOKOSC_REGUL, min_samples_leaf=20, random_state=42)
    proste.fit(uczacy[cechy], uczacy["klasa"])

    metryki = pd.DataFrame([
        {"model": "Klasa najczęstsza", **miary(testowy["klasa"], [uczacy["klasa"].mode()[0]] * len(testowy))},
        {"model": model_bazowy.__doc__.strip(), **miary(testowy["klasa"], model_bazowy(uczacy, testowy))},
        {"model": f"Drzewo decyzyjne (głębokość {GLEBOKOSC_REGUL})",
         **miary(testowy["klasa"], proste.predict(testowy[cechy]))},
        {"model": f"Drzewo decyzyjne (głębokość {najlepsza})", **miary(testowy["klasa"], przewidziane)},
    ]).assign(zadanie=zadanie, liczba_obserwacji=len(testowy))

    klasy = list(drzewo.classes_)
    if set(klasy) == set(KLASY_CENY):
        klasy = KLASY_CENY
    macierz = pd.DataFrame(confusion_matrix(testowy["klasa"], przewidziane, labels=klasy),
                           index=pd.Index(klasy, name="rzeczywista"), columns=pd.Index(klasy, name="przewidziana"))
    macierz = macierz.stack().rename("liczba").reset_index().assign(zadanie=zadanie)
    waznosc = pd.DataFrame({"zadanie": zadanie, "cecha": [NAZWY_CECH[c] for c in cechy],
                            "waznosc": drzewo.feature_importances_}).sort_values("waznosc", ascending=False)
    reguly = export_text(proste, feature_names=[NAZWY_CECH[c] for c in cechy], decimals=1)
    return {"metryki": metryki, "macierz": macierz, "waznosc": waznosc,
            "glebokosc": glebokosc.assign(zadanie=zadanie),
            "reguly": pd.DataFrame({"zadanie": [zadanie], "reguly": [reguly]}),
            "drzewo": drzewo, "drzewo_proste": proste, "testowy": testowy, "przewidziane": przewidziane}


def klasa_typowa_dla_godziny(uczacy, testowy):
    """Klasa najczęstsza dla danej godziny doby"""
    typowa = uczacy.groupby("godzina")["klasa"].agg(lambda s: s.mode()[0])
    return testowy["godzina"].map(typowa).to_numpy()


def klaster_typowy_dla_miesiaca(uczacy, testowy):
    """Klaster najczęstszy w danym miesiącu"""
    typowy = uczacy.groupby("miesiac")["klasa"].agg(lambda s: s.mode()[0])
    return testowy["miesiac"].map(typowy).to_numpy()


def wykonaj():
    zbior = baza_danych.wczytaj_zbior()
    dane, progi = dane_cena_godzinowa(zbior)
    print(f"Zadanie 1: klasa ceny godzinowej (progi z: {progi[0]:.2f}, {progi[1]:.2f})")
    wyniki = [klasyfikuj(dane, CECHY_GODZINOWE, "cena_godzinowa", klasa_typowa_dla_godziny)]
    print("Zadanie 2: klaster profilu cen (K-means) przewidywany drzewem decyzyjnym")
    wyniki.append(klasyfikuj(dane_klaster_cen(zbior), CECHY_DOBOWE, "klaster_cen", klaster_typowy_dla_miesiaca))
    for wynik in wyniki:
        print(wynik["metryki"].round(3).to_string(index=False))

    for tabela in ["metryki", "macierz", "waznosc", "glebokosc", "reguly"]:
        baza_danych.zapisz(f"klasyfikacja_{tabela}", pd.concat([w[tabela] for w in wyniki], ignore_index=True))
    return wyniki


if __name__ == "__main__":
    wykonaj()
