"""Analiza korelacji i redukcja wymiarowości.

Korelacje: współczynniki Pearsona (zależność liniowa), Spearmana i Kendalla (zależność
monotoniczna, oparte na rangach – odporne na wartości odstające i nieliniowość),
obliczone biblioteką pandas dla atrybutów numerycznych zbioru godzinowego.

Redukcja wymiarowości: analiza składowych głównych (PCA, scikit-learn). Wybrano PCA,
a nie LDA, ponieważ PCA jest metodą nienadzorowaną – opisuje strukturę samych danych
i nie wymaga zmiennej klasy, którą LDA maksymalnie rozdziela. Obserwacją jest doba
(średnie dobowe), co ogranicza wpływ cyklu dobowego i pozwala czytelnie przedstawić
doby na wykresie. Atrybuty standaryzowane są przed PCA, ponieważ mają różne jednostki
(MW, °C, PLN/MWh) – bez tego pierwsza składowa odzwierciedlałaby wyłącznie atrybut
o największej wariancji.
"""
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

from src import baza_danych

ATRYBUTY_KORELACJI = {
    "zapotrzebowanie_mw": "Zapotrzebowanie",
    "zapotrzebowanie_netto_mw": "Zapotrzebowanie netto",
    "generacja_wiatr_mw": "Generacja wiatrowa",
    "generacja_pv_mw": "Generacja PV",
    "udzial_oze_proc": "Udział OZE",
    "udzial_wegla_proc": "Udział węgla",
    "cena_pln_mwh": "Cena energii",
    "temperatura_c": "Temperatura",
    "wiatr_100m_ms": "Wiatr 100 m",
    "promieniowanie_wm2": "Promieniowanie",
    "zachmurzenie_proc": "Zachmurzenie",
}
ATRYBUTY_PCA = list(ATRYBUTY_KORELACJI)
METODY = ["pearson", "spearman", "kendall"]


def korelacje(zbior):
    """Macierze korelacji trzema metodami w formacie długim (metoda, atrybut_1, atrybut_2)."""
    czesci = []
    for metoda in METODY:
        macierz = zbior[ATRYBUTY_PCA].corr(method=metoda)
        dlugi = macierz.rename_axis(index="atrybut_1", columns="atrybut_2").stack().rename("wspolczynnik")
        czesci.append(dlugi.reset_index().assign(metoda=metoda))
    return pd.concat(czesci, ignore_index=True)


def sila_zaleznosci(r):
    """Interpretacja wartości bezwzględnej współczynnika korelacji."""
    r = abs(r)
    if r < 0.2:
        return "brak lub bardzo słaba"
    if r < 0.4:
        return "słaba"
    if r < 0.6:
        return "umiarkowana"
    if r < 0.8:
        return "silna"
    return "bardzo silna"


def najsilniejsze_pary(tabela, liczba=10):
    """Pary atrybutów o największej |ρ Spearmana| z wartościami wszystkich trzech metod."""
    szeroka = tabela.pivot_table(index=["atrybut_1", "atrybut_2"], columns="metoda", values="wspolczynnik")
    szeroka = szeroka.reset_index()
    # każda para raz, bez przekątnej
    kolejnosc = {a: i for i, a in enumerate(ATRYBUTY_PCA)}
    szeroka = szeroka[szeroka["atrybut_1"].map(kolejnosc) < szeroka["atrybut_2"].map(kolejnosc)]
    szeroka = szeroka.reindex(szeroka["spearman"].abs().sort_values(ascending=False).index).head(liczba)
    szeroka["sila"] = szeroka["spearman"].map(sila_zaleznosci)
    return szeroka[["atrybut_1", "atrybut_2", *METODY, "sila"]]


def srednie_dobowe(zbior):
    return zbior.groupby("data")[ATRYBUTY_PCA].mean().dropna()


def pca(zbior):
    """PCA na standaryzowanych średnich dobowych. Zwraca: wariancję wyjaśnianą przez
    składowe, ładunki (wkład atrybutów w składowe) i współrzędne dób (PC1–PC3)."""
    doby = srednie_dobowe(zbior)
    standaryzowane = StandardScaler().fit_transform(doby)
    model = PCA().fit(standaryzowane)

    wariancja = pd.DataFrame({
        "skladowa": range(1, model.n_components_ + 1),
        "wariancja_proc": 100 * model.explained_variance_ratio_,
        "wariancja_skumulowana_proc": 100 * model.explained_variance_ratio_.cumsum(),
    })
    ladunki = (pd.DataFrame(model.components_, columns=ATRYBUTY_PCA,
                            index=pd.Index(range(1, model.n_components_ + 1), name="skladowa"))
               .stack().rename("ladunek").rename_axis(["skladowa", "atrybut"]).reset_index())
    wspolrzedne = model.transform(standaryzowane)[:, :3]
    doby_pca = pd.DataFrame(wspolrzedne, columns=["pc1", "pc2", "pc3"], index=doby.index).reset_index()
    return wariancja, ladunki, doby_pca


def wykonaj():
    zbior = baza_danych.wczytaj_zbior()
    print("Korelacje (Pearson, Spearman, Kendall)...")
    tabela = korelacje(zbior)
    print(najsilniejsze_pary(tabela).round(2).to_string(index=False))

    print("Analiza składowych głównych (PCA)...")
    wariancja, ladunki, doby_pca = pca(zbior)
    print(wariancja.head(5).round(1).to_string(index=False))

    baza_danych.wyczysc("pca_ladunki")  # tabela zależna od pca_wariancja
    baza_danych.zapisz("korelacje", tabela)
    baza_danych.zapisz("pca_wariancja", wariancja)
    baza_danych.zapisz("pca_ladunki", ladunki)
    baza_danych.zapisz("pca_doby", doby_pca)
    return tabela, wariancja, ladunki, doby_pca


if __name__ == "__main__":
    wykonaj()
