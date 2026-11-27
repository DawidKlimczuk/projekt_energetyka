"""Przygotowanie zbioru danych do analizy.

Etap obejmuje:
    1. klasyfikację atrybutów (numeryczne, kategoryczne, binarne, czasowe) i statystyki opisowe,
    2. kontrolę poprawności – duplikaty, wartości spoza dopuszczalnych zakresów, wartości odstające,
    3. porównanie technik imputacji brakujących wartości (średnia, mediana, regresja,
       interpolacja liniowa) – na wartościach usuniętych celowo, dla których znana jest
       wartość prawdziwa,
    4. normalizację Min-Max atrybutów numerycznych,
    5. dyskretyzację wybranych atrybutów ciągłych trzema metodami,
    6. zapis oczyszczonego i przygotowanego zbioru do pliku CSV (data/csv/zbior_przygotowany.csv).

Wyniki zapisywane są w bazie danych (tabele opisane w sql/schemat_analizy.sql).
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder

from src import baza_danych
from src.konfiguracja import KATALOG_PROJEKTU

PLIK_CSV = KATALOG_PROJEKTU / "data" / "csv" / "zbior_przygotowany.csv"

# ---------------------------------------------------------------------------
# 1. Klasyfikacja atrybutów
# ---------------------------------------------------------------------------
PSE = "PSE S.A."
POGODA = "Open-Meteo (ERA5)"
MIKS = "ENTSO-E / energy-charts.info"
KALENDARZ = "kalendarz (biblioteka holidays)"
WYLICZONY = "wyliczony"

# atrybut: (opis, typ, podtyp, skala pomiarowa, jednostka, źródło)
ATRYBUTY = {
    "czas_utc": ("początek godziny w czasie UTC – klucz łączący zbiory", "czasowy", "znacznik czasu",
                 "przedziałowa", None, WYLICZONY),
    "czas_lokalny": ("początek godziny w czasie polskim", "czasowy", "znacznik czasu", "przedziałowa", None,
                     WYLICZONY),
    "data": ("data kalendarzowa (czas lokalny)", "czasowy", "data", "przedziałowa", None, WYLICZONY),
    "zapotrzebowanie_mw": ("zapotrzebowanie na moc w KSE", "numeryczny", "ciągły", "ilorazowa", "MW", PSE),
    "generacja_wiatr_mw": ("generacja farm wiatrowych", "numeryczny", "ciągły", "ilorazowa", "MW", PSE),
    "generacja_pv_mw": ("generacja fotowoltaiczna", "numeryczny", "ciągły", "ilorazowa", "MW", PSE),
    "prognoza_sieci_pse_mw": ("prognozowane zapotrzebowanie sieci (plan dobowy, do 13.06.2024)", "numeryczny",
                              "ciągły", "ilorazowa", "MW", PSE),
    "prognoza_pse_mw": ("prognoza zapotrzebowania PSE (od 14.06.2024)", "numeryczny", "ciągły", "ilorazowa",
                        "MW", PSE),
    "cena_pln_mwh": ("cena energii na Rynku Dnia Następnego", "numeryczny", "ciągły", "przedziałowa",
                     "PLN/MWh", "RDN (PSE, ENTSO-E) i kurs NBP"),
    "temperatura_c": ("temperatura powietrza (średnia ważona ludnością)", "numeryczny", "ciągły",
                      "przedziałowa", "°C", POGODA),
    "wiatr_100m_ms": ("prędkość wiatru na wysokości 100 m", "numeryczny", "ciągły", "ilorazowa", "m/s", POGODA),
    "promieniowanie_wm2": ("promieniowanie słoneczne całkowite", "numeryczny", "ciągły", "ilorazowa", "W/m²",
                           POGODA),
    "zachmurzenie_proc": ("zachmurzenie ogólne", "numeryczny", "ciągły", "ilorazowa", "%", POGODA),
    "generacja_calkowita_mw": ("łączna generacja krajowa", "numeryczny", "ciągły", "ilorazowa", "MW", MIKS),
    "udzial_oze_proc": ("udział OZE w generacji", "numeryczny", "ciągły", "ilorazowa", "%", MIKS),
    "udzial_wegla_proc": ("udział węgla w generacji", "numeryczny", "ciągły", "ilorazowa", "%", MIKS),
    "zapotrzebowanie_netto_mw": ("zapotrzebowanie pomniejszone o generację wiatrową i PV", "numeryczny",
                                 "ciągły", "ilorazowa", "MW", WYLICZONY),
    "godzina": ("godzina doby (czas lokalny)", "kategoryczny", "porządkowy (cykliczny)", "porządkowa", None,
                WYLICZONY),
    "dzien_tygodnia": ("dzień tygodnia (0 = poniedziałek)", "kategoryczny", "porządkowy (cykliczny)",
                       "porządkowa", None, WYLICZONY),
    "miesiac": ("miesiąc", "kategoryczny", "porządkowy (cykliczny)", "porządkowa", None, WYLICZONY),
    "rok": ("rok", "numeryczny", "dyskretny", "przedziałowa", None, WYLICZONY),
    "swieto": ("dzień ustawowo wolny od pracy", "binarny", "symetryczny", "nominalna", None, KALENDARZ),
    "weekend": ("sobota lub niedziela", "binarny", "symetryczny", "nominalna", None, KALENDARZ),
    "dzien_pomostowy": ("dzień roboczy między świętem a weekendem", "binarny", "asymetryczny", "nominalna", None,
                        KALENDARZ),
    "typ_dnia": ("typ dnia: roboczy, weekend, święto, pomostowy", "kategoryczny", "nominalny", "nominalna", None,
                 KALENDARZ),
    "sezon": ("pora roku", "kategoryczny", "nominalny", "nominalna", None, WYLICZONY),
}

# atrybuty pomiarowe – poddawane statystykom, normalizacji i kontroli poprawności
NUMERYCZNE = [a for a, opis in ATRYBUTY.items() if opis[1] == "numeryczny" and a != "rok"]


def wczytaj_zbior_z_czasem():
    """Zbiór godzinowy z kolumną czas_utc (zamiast indeksu) – układ zgodny z listą ATRYBUTY."""
    return baza_danych.wczytaj_zbior().reset_index()


def klasyfikacja_atrybutow(zbior):
    wiersze = []
    for atrybut, (opis, typ, podtyp, skala, jednostka, zrodlo) in ATRYBUTY.items():
        wiersze.append({"atrybut": atrybut, "opis": opis, "typ": typ, "podtyp": podtyp, "skala": skala,
                        "jednostka": jednostka, "zrodlo": zrodlo,
                        "liczba_unikalnych": zbior[atrybut].nunique(),
                        "braki": int(zbior[atrybut].isna().sum())})
    return pd.DataFrame(wiersze)


def statystyki_opisowe(zbior):
    wiersze = []
    for atrybut in NUMERYCZNE:
        x = zbior[atrybut].dropna()
        q1, q3 = x.quantile([0.25, 0.75])
        iqr = q3 - q1
        wiersze.append({"atrybut": atrybut, "liczba": len(x), "srednia": x.mean(), "odchylenie": x.std(),
                        "minimum": x.min(), "kwartyl_1": q1, "mediana": x.median(), "kwartyl_3": q3,
                        "maksimum": x.max(), "skosnosc": x.skew(), "kurtoza": x.kurt(),
                        "wartosci_odstajace": int(((x < q1 - 1.5 * iqr) | (x > q3 + 1.5 * iqr)).sum())})
    return pd.DataFrame(wiersze)


# ---------------------------------------------------------------------------
# 2. Kontrola poprawności
# ---------------------------------------------------------------------------
# dopuszczalne zakresy fizyczne / rynkowe: atrybut -> (minimum, maksimum)
ZAKRESY = {
    "zapotrzebowanie_mw": (5_000, 35_000),
    "generacja_wiatr_mw": (0, 15_000),
    "generacja_pv_mw": (0, 25_000),
    "cena_pln_mwh": (-2_500, 5_000),          # techniczne limity cen SDAC: −500 i 4 000 EUR/MWh
    "temperatura_c": (-35, 40),
    "wiatr_100m_ms": (0, 50),
    "promieniowanie_wm2": (0, 1_100),
    "zachmurzenie_proc": (0, 100),
    "udzial_oze_proc": (0, 100),
    "udzial_wegla_proc": (0, 100),
}


def kontrola_poprawnosci(zbior):
    """Reguły poprawności i liczba naruszeń. Naruszenia zakresów zastępowane byłyby
    brakiem danych (a następnie uzupełniane interpolacją) – w zbiorze nie wystąpiły."""
    wiersze = [
        {"regula": "duplikaty klucza czasu", "opis": "powtórzony czas_utc",
         "naruszenia": int(zbior["czas_utc"].duplicated().sum()), "dzialanie": "usunięcie powtórzeń"},
        {"regula": "duplikaty wierszy", "opis": "identyczne wszystkie atrybuty",
         "naruszenia": int(zbior.duplicated().sum()), "dzialanie": "usunięcie powtórzeń"},
        {"regula": "ciągłość szeregu", "opis": "brakujące godziny między początkiem a końcem okresu",
         "naruszenia": int(len(pd.date_range(zbior["czas_utc"].min(), zbior["czas_utc"].max(), freq="h"))
                           - zbior["czas_utc"].nunique()),
         "dzialanie": "uzupełnienie wiersza i interpolacja"},
    ]
    for atrybut, (dolna, gorna) in ZAKRESY.items():
        x = zbior[atrybut]
        wiersze.append({"regula": f"zakres: {atrybut}", "opis": f"wartość spoza przedziału [{dolna}; {gorna}]",
                        "naruszenia": int(((x < dolna) | (x > gorna)).sum()),
                        "dzialanie": "zastąpienie brakiem i interpolacja"})
    suma_oze = zbior["udzial_oze_proc"] + zbior["udzial_wegla_proc"]
    wiersze.append({"regula": "spójność udziałów", "opis": "udział OZE + udział węgla > 100%",
                    "naruszenia": int((suma_oze > 100.01).sum()), "dzialanie": "zastąpienie brakiem"})
    wiersze.append({"regula": "spójność bilansu", "opis": "generacja wiatrowa + PV > zapotrzebowanie + 30%",
                    "naruszenia": int((zbior["generacja_wiatr_mw"] + zbior["generacja_pv_mw"]
                                       > 1.3 * zbior["zapotrzebowanie_mw"]).sum()),
                    "dzialanie": "weryfikacja ręczna"})
    return pd.DataFrame(wiersze)


def popraw_bledne_wartosci(zbior):
    """Wartości spoza dopuszczalnych zakresów zastępowane są brakiem i uzupełniane interpolacją
    liniową (jak krótkie luki w przetwarzaniu). Zwraca poprawiony zbiór i liczbę poprawek."""
    zbior = zbior.drop_duplicates("czas_utc").copy()
    poprawki = 0
    for atrybut, (dolna, gorna) in ZAKRESY.items():
        bledne = (zbior[atrybut] < dolna) | (zbior[atrybut] > gorna)
        poprawki += int(bledne.sum())
        zbior.loc[bledne, atrybut] = np.nan
        zbior[atrybut] = zbior[atrybut].interpolate(limit_area="inside")
    return zbior, poprawki


# ---------------------------------------------------------------------------
# 3. Imputacja – porównanie technik
# ---------------------------------------------------------------------------
def porownaj_imputacje(zbior, atrybuty=("zapotrzebowanie_mw", "temperatura_c", "cena_pln_mwh"),
                       udzial=0.05, ziarno=42):
    """Z każdego atrybutu losowo usuwane jest 5% wartości, a następnie odtwarzane
    czterema technikami. Błąd (MAE, RMSE) liczony jest względem wartości prawdziwych.
    Regresja liniowa korzysta z atrybutów kalendarzowych i pogodowych (one-hot dla godziny,
    dnia tygodnia i miesiąca)."""
    los = np.random.default_rng(ziarno)
    kategorie = ["godzina", "dzien_tygodnia", "miesiac"]
    wiersze = []
    for atrybut in atrybuty:
        pelne = zbior[atrybut]
        usuniete = los.random(len(zbior)) < udzial
        z_brakami = pelne.mask(usuniete)

        objasniajace = [c for c in ["temperatura_c", "promieniowanie_wm2", "zachmurzenie_proc",
                                    "wiatr_100m_ms", "swieto", "weekend"] if c != atrybut]
        regresja = make_pipeline(
            ColumnTransformer([("kategorie", OneHotEncoder(handle_unknown="ignore"), kategorie)],
                              remainder="passthrough"),
            LinearRegression())
        regresja.fit(zbior.loc[~usuniete, kategorie + objasniajace], z_brakami[~usuniete])

        odtworzone = {
            "średnia": z_brakami.fillna(z_brakami.mean()),
            "mediana": z_brakami.fillna(z_brakami.median()),
            "regresja liniowa": z_brakami.where(~usuniete, regresja.predict(zbior[kategorie + objasniajace])),
            "interpolacja liniowa": z_brakami.interpolate(limit_direction="both"),
        }
        for metoda, wartosci in odtworzone.items():
            blad = (wartosci[usuniete] - pelne[usuniete]).to_numpy()
            wiersze.append({"atrybut": atrybut, "metoda": metoda, "mae": np.mean(np.abs(blad)),
                            "rmse": np.sqrt(np.mean(blad ** 2))})
    return pd.DataFrame(wiersze)


# ---------------------------------------------------------------------------
# 4. Normalizacja Min-Max
# ---------------------------------------------------------------------------
def normalizuj_min_max(zbior, atrybuty=None):
    """x' = (x − min) / (max − min) – każdy atrybut przekształcany jest do przedziału [0; 1].
    Zwraca tabelę wartości znormalizowanych (kolumny z przyrostkiem _minmax) i porównanie
    statystyk przed i po przekształceniu."""
    atrybuty = atrybuty or [a for a in NUMERYCZNE if zbior[a].notna().all()]
    skaler = MinMaxScaler()
    po = pd.DataFrame(skaler.fit_transform(zbior[atrybuty]), columns=atrybuty, index=zbior.index)
    porownanie = pd.DataFrame({
        "atrybut": atrybuty,
        "min_przed": zbior[atrybuty].min().values, "max_przed": zbior[atrybuty].max().values,
        "srednia_przed": zbior[atrybuty].mean().values, "odchylenie_przed": zbior[atrybuty].std().values,
        "min_po": po.min().values, "max_po": po.max().values,
        "srednia_po": po.mean().values, "odchylenie_po": po.std().values,
    })
    return po.add_suffix("_minmax"), porownanie


# ---------------------------------------------------------------------------
# 5. Dyskretyzacja
# ---------------------------------------------------------------------------
# a) przedziały wyznaczone wiedzą dziedzinową (progi odczuwalne dla zapotrzebowania)
PROGI_TEMPERATURY = [-np.inf, 0, 10, 18, 25, np.inf]
KLASY_TEMPERATURY = ["mróz (< 0°C)", "chłodno (0–10°C)", "umiarkowanie (10–18°C)", "ciepło (18–25°C)",
                     "upał (≥ 25°C)"]
# b) przedziały o równej szerokości, c) przedziały o równej liczności (kwantyle)
KLASY_WIATRU = ["bardzo słaby", "słaby", "umiarkowany", "silny", "bardzo silny"]
KLASY_CENY = ["niska", "średnia", "wysoka"]


def dyskretyzuj(zbior):
    """Zwraca tabelę z atrybutami dyskretnymi (klasa_*) oraz opis utworzonych przedziałów."""
    klasy = pd.DataFrame(index=zbior.index)
    klasy["klasa_temperatury"] = pd.cut(zbior["temperatura_c"], PROGI_TEMPERATURY, labels=KLASY_TEMPERATURY,
                                        right=False)
    klasy["klasa_wiatru"], granice_wiatru = pd.cut(zbior["wiatr_100m_ms"], bins=5, labels=KLASY_WIATRU,
                                                   retbins=True)
    klasy["klasa_ceny"], granice_ceny = pd.qcut(zbior["cena_pln_mwh"], q=3, labels=KLASY_CENY, retbins=True)

    definicje = [
        ("temperatura_c", "przedziały dziedzinowe (pd.cut, progi ustalone)", "klasa_temperatury",
         PROGI_TEMPERATURY),
        ("wiatr_100m_ms", "równa szerokość przedziałów (pd.cut, 5 przedziałów)", "klasa_wiatru", granice_wiatru),
        ("cena_pln_mwh", "równa liczność przedziałów (pd.qcut, tercyle)", "klasa_ceny", granice_ceny),
    ]
    wiersze = []
    for atrybut, metoda, kolumna, granice in definicje:
        for nr, klasa in enumerate(klasy[kolumna].cat.categories):
            w_klasie = klasy[kolumna] == klasa
            wiersze.append({
                "atrybut": atrybut, "metoda": metoda, "nr_klasy": nr, "klasa": klasa,
                "dolna_granica": None if np.isinf(granice[nr]) else float(granice[nr]),
                "gorna_granica": None if np.isinf(granice[nr + 1]) else float(granice[nr + 1]),
                "liczba_godzin": int(w_klasie.sum()),
                "srednia_atrybutu": zbior.loc[w_klasie, atrybut].mean(),
                "srednie_zapotrzebowanie_mw": zbior.loc[w_klasie, "zapotrzebowanie_mw"].mean(),
                "srednia_cena_pln_mwh": zbior.loc[w_klasie, "cena_pln_mwh"].mean(),
            })
    return klasy, pd.DataFrame(wiersze)


# ---------------------------------------------------------------------------
# Wykonanie etapu
# ---------------------------------------------------------------------------
def wykonaj():
    zbior = wczytaj_zbior_z_czasem()
    atrybuty = klasyfikacja_atrybutow(zbior)
    print(atrybuty.groupby("typ").size().rename("liczba atrybutów"))
    statystyki = statystyki_opisowe(zbior)

    kontrola = kontrola_poprawnosci(zbior)
    zbior, poprawki = popraw_bledne_wartosci(zbior)
    print(f"Naruszenia reguł poprawności: {kontrola['naruszenia'].sum()}, poprawione wartości: {poprawki}")

    imputacja = porownaj_imputacje(zbior)
    print(imputacja.round(1))

    znormalizowane, normalizacja = normalizuj_min_max(zbior)
    klasy, dyskretyzacja = dyskretyzuj(zbior)

    # zbiór przygotowany: dane oczyszczone + atrybuty znormalizowane + atrybuty dyskretne
    przygotowany = pd.concat([zbior, znormalizowane, klasy], axis=1)
    przygotowany["czas_utc"] = przygotowany["czas_utc"].dt.strftime("%Y-%m-%d %H:%M:%S")
    PLIK_CSV.parent.mkdir(parents=True, exist_ok=True)
    # kodowanie UTF-8 z BOM – poprawne polskie znaki także po otwarciu pliku w programie Excel
    przygotowany.to_csv(PLIK_CSV, index=False, encoding="utf-8-sig", float_format="%.4f")
    print(f"Zapisano {PLIK_CSV.relative_to(KATALOG_PROJEKTU)}: {przygotowany.shape[0]} wierszy, "
          f"{przygotowany.shape[1]} kolumn")

    print("Zapis wyników do bazy danych...")
    baza_danych.wyczysc("statystyki_opisowe")  # tabela zależna od tabeli atrybuty
    baza_danych.zapisz("atrybuty", atrybuty)
    baza_danych.zapisz("statystyki_opisowe", statystyki)
    baza_danych.zapisz("kontrola_poprawnosci", kontrola)
    baza_danych.zapisz("imputacja_porownanie", imputacja)
    baza_danych.zapisz("normalizacja_porownanie", normalizacja)
    baza_danych.zapisz("dyskretyzacja_klasy", dyskretyzacja)
    return przygotowany


if __name__ == "__main__":
    wykonaj()
