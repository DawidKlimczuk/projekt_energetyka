"""Klasteryzacja dobowych profili zapotrzebowania i cen (pytanie P5).

Każda doba opisana jest wektorem 24 wartości (godziny czasu lokalnego).
Profile są normalizowane, aby grupować doby według kształtu przebiegu,
a nie według poziomu:
    * zapotrzebowanie – podzielone przez średnią dobową,
    * cena – standaryzacja w obrębie doby (odjęcie średniej, podzielenie przez
      odchylenie standardowe), ponieważ ceny mogą być ujemne.
Liczba klastrów: współczynnik sylwetki maleje wraz z k i jest najwyższy dla k = 2,
jednak taki podział rozdziela wyłącznie dni robocze i wolne, co jest znane z góry.
Przyjęto k = 4 – sylwetka jest praktycznie równa wartości dla k = 3, a klastry
są lepiej interpretowalne (np. oddzielenie sobót od niedziel i świąt).

Dla porównania te same profile grupowane są hierarchicznie (aglomeracyjnie, metodą Warda).
Metoda Warda w każdym kroku łączy dwie grupy, których połączenie najmniej zwiększa sumę
kwadratów odległości od środków grup – minimalizuje więc to samo kryterium co k-średnie,
ale nie wymaga losowego wyboru środków początkowych i daje pełną hierarchię podziałów
(dendrogram), z której można odczytać podział na dowolną liczbę grup.
"""
import pandas as pd
from scipy.cluster.hierarchy import linkage
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score

from src import baza_danych


def profile_dobowe(zbior, kolumna):
    """Tabela doba × godzina (0–23). Doby 23-godzinne uzupełniane interpolacją,
    w dobach 25-godzinnych powtórzona godzina jest uśredniana."""
    tabela = zbior.pivot_table(index="data", columns="godzina", values=kolumna, aggfunc="mean")
    tabela = tabela.interpolate(axis=1, limit_direction="both")
    return tabela.dropna()


def dobierz_k(macierz, zakres=range(2, 9)):
    wyniki = []
    for k in zakres:
        etykiety = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(macierz)
        wyniki.append({"k": k, "sylwetka": silhouette_score(macierz, etykiety, sample_size=1500, random_state=42)})
    return pd.DataFrame(wyniki)


KOLEJNOSC_SEZONOW = ["zima", "wiosna", "lato", "jesień"]


def opisz_klaster(doby_klastra):
    """Nazwa klastra na podstawie udziału typów dni i sezonów wśród jego dób."""
    wolne = doby_klastra["typ_dnia"].isin(["weekend", "święto"]).mean()
    soboty = (doby_klastra["dzien_tygodnia"] == 5).mean()
    if wolne > 0.6:
        typ = "soboty" if soboty > 0.6 else ("niedziele i święta" if soboty < 0.25 else "dni wolne")
    elif wolne > 0.3:
        typ = "dni robocze i wolne"
    else:
        poniedzialki = (doby_klastra["dzien_tygodnia"] == 0).mean()
        if poniedzialki > 0.6:
            typ = "poniedziałki"
        elif poniedzialki < 0.1 and doby_klastra["dzien_tygodnia"].between(1, 4).mean() > 0.85:
            typ = "wtorki–piątki"
        else:
            typ = "dni robocze"

    udzialy = doby_klastra["sezon"].value_counts(normalize=True)
    if udzialy.iloc[0] >= 0.6:
        sezon = udzialy.index[0]
    elif udzialy.iloc[:2].sum() >= 0.7:
        sezon = "–".join(sorted(udzialy.index[:2], key=KOLEJNOSC_SEZONOW.index))
    else:
        return typ
    return f"{typ} · {sezon}"


def macierz_profili(profile, normalizacja):
    """Normalizacja profili: „srednia” – podzielenie przez średnią dobową,
    „standaryzacja” – odjęcie średniej i podzielenie przez odchylenie standardowe doby."""
    if normalizacja == "srednia":
        return profile.div(profile.mean(axis=1), axis=0)
    return profile.sub(profile.mean(axis=1), axis=0).div(profile.std(axis=1) + 1e-9, axis=0)


def informacje_o_dobach(zbior, kolumna):
    return zbior.groupby("data").agg(typ_dnia=("typ_dnia", "first"), sezon=("sezon", "first"),
                                     dzien_tygodnia=("dzien_tygodnia", "first"), poziom=(kolumna, "mean"))


def nazwy_klastrow(doby):
    """Nazwa każdego klastra (opisz_klaster); gdy dwa klastry mają tę samą nazwę,
    rozróżnia je średni poziom zmiennej."""
    nazwy = pd.Series({k: opisz_klaster(grupa) for k, grupa in doby.groupby("klaster")})
    poziomy = doby.groupby("klaster")["poziom"].mean()
    for nazwa in nazwy[nazwy.duplicated(keep=False)].unique():
        for i, k in enumerate(poziomy[nazwy == nazwa].sort_values().index):
            nazwy[k] = f"{nazwa} ({'niższy' if i == 0 else 'wyższy'} poziom)"
    return nazwy


def klasteryzuj(zbior, kolumna, normalizacja, k=4):
    profile = profile_dobowe(zbior, kolumna)
    macierz = macierz_profili(profile, normalizacja)

    sylwetki = dobierz_k(macierz.values)
    model = KMeans(n_clusters=k, n_init=20, random_state=42).fit(macierz.values)

    doby = pd.DataFrame({"data": profile.index, "klaster": model.labels_})
    doby = doby.merge(informacje_o_dobach(zbior, kolumna), left_on="data", right_index=True)

    opis = doby.groupby("klaster").agg(
        liczba_dob=("data", "size"),
        sredni_poziom=("poziom", "mean"),
        udzial_dni_wolnych=("typ_dnia", lambda s: s.isin(["weekend", "święto"]).mean()),
    )
    opis["nazwa"] = nazwy_klastrow(doby)
    doby["nazwa_klastra"] = doby["klaster"].map(opis["nazwa"])

    # profil przeciętny każdego klastra w jednostkach oryginalnych
    srodki = profile.groupby(doby.set_index("data")["klaster"]).mean()
    srodki = srodki.reset_index().melt(id_vars="klaster", var_name="godzina", value_name="wartosc")
    srodki["nazwa_klastra"] = srodki["klaster"].map(opis["nazwa"])
    return doby, opis, srodki, sylwetki


def grupowanie_hierarchiczne(zbior, kolumna, normalizacja, doby_kmeans, k=4, zakres=range(2, 9)):
    """Grupowanie hierarchiczne (Ward) tych samych profili i porównanie z wynikiem k-średnich.
    Zwraca: przynależność dób, sylwetkę obu metod dla kolejnych k, miary zgodności
    oraz macierz połączeń do narysowania dendrogramu."""
    profile = profile_dobowe(zbior, kolumna)
    macierz = macierz_profili(profile, normalizacja).values

    # współczynnik sylwetki obu metod dla tych samych k (pełny zbiór dób, bez próbkowania)
    sylwetki = []
    for kk in zakres:
        etykiety = {
            "K-means": KMeans(n_clusters=kk, n_init=10, random_state=42).fit_predict(macierz),
            "hierarchiczne": AgglomerativeClustering(n_clusters=kk, linkage="ward").fit_predict(macierz),
        }
        for metoda, et in etykiety.items():
            sylwetki.append({"metoda": metoda, "k": kk, "sylwetka": silhouette_score(macierz, et)})
    sylwetki = pd.DataFrame(sylwetki)

    hier = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(macierz)
    doby = pd.DataFrame({"data": profile.index, "klaster": hier})
    doby = doby.merge(informacje_o_dobach(zbior, kolumna), left_on="data", right_index=True)
    doby["nazwa_klastra"] = doby["klaster"].map(nazwy_klastrow(doby))
    doby = doby.merge(doby_kmeans[["data", "klaster"]].rename(columns={"klaster": "klaster_kmeans"}), on="data")

    # numery klastrów obu metod są dowolne – odpowiadające sobie klastry dobierane są tak,
    # aby liczba dób przypisanych zgodnie była największa (algorytm węgierski)
    tablica = pd.crosstab(doby["klaster"], doby["klaster_kmeans"])
    wiersze, kolumny = linear_sum_assignment(-tablica.values)
    zgodne = tablica.values[wiersze, kolumny].sum()
    wybrane = sylwetki[sylwetki["k"] == k].set_index("metoda")["sylwetka"]
    zgodnosc = pd.DataFrame([{
        "k": k, "sylwetka_kmeans": wybrane["K-means"], "sylwetka_hier": wybrane["hierarchiczne"],
        "ari": adjusted_rand_score(doby["klaster_kmeans"], doby["klaster"]),
        "zgodnosc_proc": 100 * zgodne / len(doby),
    }])

    polaczenia = linkage(macierz, method="ward")
    dendrogram = pd.DataFrame(polaczenia, columns=["grupa_a", "grupa_b", "odleglosc", "liczebnosc"])
    dendrogram = dendrogram.astype({"grupa_a": int, "grupa_b": int, "liczebnosc": int})
    dendrogram.insert(0, "krok", range(1, len(dendrogram) + 1))
    return doby, sylwetki, zgodnosc, dendrogram


def wykonaj():
    zbior = baza_danych.wczytaj_zbior()
    wyniki = {}
    for nazwa, kolumna, normalizacja in (("zapotrzebowanie", "zapotrzebowanie_mw", "srednia"),
                                         ("ceny", "cena_pln_mwh", "standaryzacja")):
        doby, opis, srodki, sylwetki = klasteryzuj(zbior, kolumna, normalizacja)
        print(f"{nazwa}: k = {len(opis)}")
        print(opis)
        wyniki[nazwa] = (doby, opis, srodki, sylwetki)

    # zapis do bazy: wyniki obu analiz w jednej tabeli, rozróżnione kolumną „zmienna”
    def polacz(numer, kolumny):
        return pd.concat([w[numer].reset_index()[kolumny].assign(zmienna=n) for n, w in wyniki.items()])

    baza_danych.wyczysc("klastry_doby", "klastry_profile")  # tabele zależne od klastry_opis
    baza_danych.zapisz("klastry_opis", polacz(1, ["klaster", "nazwa", "liczba_dob", "sredni_poziom",
                                                  "udzial_dni_wolnych"]))
    baza_danych.zapisz("klastry_doby", polacz(0, ["data", "klaster", "poziom"]))
    baza_danych.zapisz("klastry_profile", polacz(2, ["klaster", "godzina", "wartosc"]))
    baza_danych.zapisz("klastry_sylwetka", polacz(3, ["k", "sylwetka"]))

    print("Grupowanie hierarchiczne (Ward) i porównanie z K-means...")
    hierarchiczne = {}
    for nazwa, kolumna, normalizacja in (("zapotrzebowanie", "zapotrzebowanie_mw", "srednia"),
                                         ("ceny", "cena_pln_mwh", "standaryzacja")):
        hierarchiczne[nazwa] = grupowanie_hierarchiczne(zbior, kolumna, normalizacja, wyniki[nazwa][0])
        print(f"{nazwa}:")
        print(hierarchiczne[nazwa][2].round(3).to_string(index=False))

    def polacz_h(numer, kolumny):
        return pd.concat([w[numer][kolumny].assign(zmienna=n) for n, w in hierarchiczne.items()])

    baza_danych.zapisz("grupowanie_hierarchiczne_doby",
                       polacz_h(0, ["data", "klaster", "nazwa_klastra", "klaster_kmeans"]))
    baza_danych.zapisz("grupowanie_sylwetka", polacz_h(1, ["metoda", "k", "sylwetka"]))
    baza_danych.zapisz("grupowanie_zgodnosc", polacz_h(2, ["k", "sylwetka_kmeans", "sylwetka_hier", "ari",
                                                           "zgodnosc_proc"]))
    baza_danych.zapisz("grupowanie_dendrogram", polacz_h(3, ["krok", "grupa_a", "grupa_b", "odleglosc",
                                                             "liczebnosc"]))
    return wyniki


if __name__ == "__main__":
    wykonaj()
