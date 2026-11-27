import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.klasyfikacja import KLASY_CENY
from wspolne import (AKCENT, NIEBIESKI, POMARANCZOWY, SKALA_SEKWENCYJNA, TUSZ_WYCISZONY, liczba, naglowek, wniosek,
                     wykres, zapytanie)

ZADANIA = {
    "cena_godzinowa": "Klasa ceny godzinowej (tania / przeciętna / droga)",
    "klaster_cen": "Klaster profilu cen doby (K-means → drzewo decyzyjne)",
}

naglowek("Uczenie maszynowe", "Klasyfikacja – drzewo decyzyjne",
         "Metody nadzorowane i nienadzorowane, klasyfikacja i regresja oraz ich połączenie w analizie danych KSE.")

st.subheader("Uczenie maszynowe w projekcie")
st.markdown("""
**Uczenie maszynowe** to dziedzina metod, w których algorytm samodzielnie wyznacza zależności na podstawie danych
(zamiast reguł zapisanych ręcznie), a następnie stosuje je do nowych obserwacji.

- **Metody nadzorowane** uczą się na danych z **etykietą** – znaną wartością zmiennej objaśnianej. Służą do
  **predykcji**, czyli przewidywania wartości dla nowych obserwacji. Gdy zmienna objaśniana jest **liczbą**,
  zadanie to **regresja**; gdy jest **kategorią** – **klasyfikacja**.
- **Metody nienadzorowane** nie korzystają z etykiet – wykrywają strukturę danych: grupy podobnych obserwacji
  (**grupowanie**, np. K-means) lub kierunki największej zmienności (**redukcja wymiarowości**, np. PCA).
""")
st.dataframe(pd.DataFrame([
    ("Prognoza zapotrzebowania na moc [MW]", "nadzorowana", "regresja (predykcja wartości liczbowej)",
     "regresja liniowa, drzewo decyzyjne, Random Forest, HistGradientBoosting", "Model prognostyczny (P4)"),
    ("Klasa ceny godzinowej: tania / przeciętna / droga", "nadzorowana", "klasyfikacja (predykcja kategorii)",
     "drzewo decyzyjne", "ta strona"),
    ("Typowe profile dobowe zapotrzebowania i cen", "nienadzorowana", "grupowanie",
     "K-means, grupowanie hierarchiczne (Ward)", "Profile dobowe (P5)"),
    ("Struktura zależności między 11 atrybutami", "nienadzorowana", "redukcja wymiarowości", "PCA",
     "Korelacje i PCA"),
    ("Klaster profilu cen doby następnej", "połączenie metod", "grupowanie → klasyfikacja",
     "K-means (etykiety) + drzewo decyzyjne", "ta strona"),
], columns=["Problem", "Rodzaj uczenia", "Zadanie", "Algorytmy", "Strona aplikacji"]), hide_index=True,
    width="stretch")
st.caption("Ograniczenia: metody nadzorowane wymagają etykiet i oceniają się jednoznacznie (błąd na zbiorze testowym), "
           "ale uczą się tylko tego, co zawiera etykieta. Metody nienadzorowane nie wymagają etykiet, lecz ich wynik "
           "(liczba i znaczenie grup) wymaga interpretacji i nie ma jednej „poprawnej” odpowiedzi.")

st.subheader("Drzewo decyzyjne")
st.markdown("""
Drzewo decyzyjne dzieli dane kolejnymi warunkami „jeżeli cecha ≤ próg”, wybierając w każdym węźle podział, który
najbardziej zwiększa jednorodność klas (kryterium Giniego). Liść drzewa wskazuje klasę dominującą wśród obserwacji
uczących, które do niego trafiły. Zaletą jest **czytelność reguł**, wadą – skłonność do **przeuczenia** przy dużej
głębokości. Maksymalną głębokość dobrano **walidacją chronologiczną** (`TimeSeriesSplit`, 5 okresów) na latach
2022–2025; ocenę wykonano na danych z 2026 r. Wykorzystano wyłącznie cechy znane w dobie poprzedzającej
(kalendarz i pogoda). Implementacja: `sklearn.tree.DecisionTreeClassifier`, moduł `src/klasyfikacja.py`.
""")

zadanie = st.segmented_control("Zadanie klasyfikacji", list(ZADANIA), default="cena_godzinowa",
                               format_func=ZADANIA.get, key="klasyfikacja_zadanie") or "cena_godzinowa"
metryki = zapytanie("SELECT * FROM klasyfikacja_metryki WHERE zadanie = ?", (zadanie,))
macierz = zapytanie("SELECT * FROM klasyfikacja_macierz WHERE zadanie = ?", (zadanie,))
waznosc = zapytanie("SELECT * FROM klasyfikacja_waznosc WHERE zadanie = ? ORDER BY waznosc", (zadanie,))
glebokosc = zapytanie("SELECT * FROM klasyfikacja_glebokosc WHERE zadanie = ? ORDER BY glebokosc", (zadanie,))
reguly = zapytanie("SELECT reguly FROM klasyfikacja_reguly WHERE zadanie = ?", (zadanie,))["reguly"].iloc[0]

if zadanie == "cena_godzinowa":
    st.markdown("""
**Cel:** wskazać z wyprzedzeniem, czy dana godzina doby następnej będzie **tania, przeciętna czy droga** w porównaniu
z pozostałymi godzinami tej doby. Zmienną klasy utworzono przez **dyskretyzację** ceny standaryzowanej w obrębie doby
(odjęcie średniej dobowej i podzielenie przez odchylenie) według tercyli – klasy są równoliczne, a podział nie zależy
od ogólnego poziomu cen w danym roku. Cechy: godzina, dzień tygodnia, miesiąc, święto, temperatura, wiatr,
promieniowanie, zachmurzenie.
""")
else:
    st.markdown("""
**Cel:** połączyć metodę **nienadzorowaną** z **nadzorowaną**. Metoda k-średnich (K-means) podzieliła doby na cztery
typowe kształty krzywej cen (strona „Profile dobowe”) bez żadnej wiedzy o pogodzie. Numer klastra posłużył następnie
jako **etykieta** dla drzewa decyzyjnego, które uczy się przewidywać kształt krzywej cen doby następnej na podstawie
średnich dobowych prognoz pogody i kalendarza. Grupowanie dostarcza więc kategorii, których nie było w danych, a model
nadzorowany – sposobu ich przewidywania.
""")

najlepszy = metryki.iloc[-1]
bazowy = metryki.iloc[1]
st.dataframe(metryki[["model", "dokladnosc", "dokladnosc_zrownowazona", "f1_makro"]].rename(columns={
    "model": "Model", "dokladnosc": "Dokładność", "dokladnosc_zrownowazona": "Dokładność zrównoważona",
    "f1_makro": "F1 (makro)"}), hide_index=True, width="stretch",
    column_config={c: st.column_config.ProgressColumn(format="%.3f", min_value=0, max_value=1)
                   for c in ["Dokładność", "Dokładność zrównoważona", "F1 (makro)"]})
st.caption(f"Zbiór testowy: {liczba(najlepszy['liczba_obserwacji'])} "
           f"{'godzin' if zadanie == 'cena_godzinowa' else 'dób'} z 2026 r. Dokładność – odsetek poprawnych "
           "przypisań; dokładność zrównoważona – średnia czułość klas (odporna na nierówną liczność klas); "
           "F1 (makro) – średnia harmoniczna precyzji i czułości, uśredniona po klasach.")

lewa, prawa = st.columns(2, gap="large")
with lewa:
    st.subheader("Dobór głębokości drzewa")
    fig = go.Figure()
    fig.add_scatter(x=glebokosc["glebokosc"], y=glebokosc["dokladnosc_uczenie"], name="zbiór uczący",
                    mode="lines+markers", line=dict(color=TUSZ_WYCISZONY, width=2))
    fig.add_scatter(x=glebokosc["glebokosc"], y=glebokosc["dokladnosc_walidacja"], name="walidacja",
                    mode="lines+markers", line=dict(color=NIEBIESKI, width=2.5))
    wybrana = int(glebokosc.loc[glebokosc["dokladnosc_walidacja"].idxmax(), "glebokosc"])
    fig.add_vline(x=wybrana, line=dict(color=AKCENT, width=1, dash="dash"))
    fig.update_layout(xaxis=dict(title="maksymalna głębokość drzewa", dtick=1), yaxis_title="dokładność",
                      hovermode="x unified", yaxis_tickformat=".0%")
    wykres(fig, 360)
    st.caption(f"Wybrana głębokość: {wybrana}. Dalsze zwiększanie głębokości poprawia wynik na zbiorze uczącym, "
               "ale nie na walidacyjnym – drzewo zaczyna zapamiętywać dane (przeuczenie).")
with prawa:
    st.subheader("Macierz pomyłek (zbiór testowy 2026)")
    klasy = KLASY_CENY if zadanie == "cena_godzinowa" else sorted(macierz["rzeczywista"].unique())
    tabela = macierz.pivot(index="rzeczywista", columns="przewidziana", values="liczba").reindex(
        index=klasy, columns=klasy).fillna(0)
    procent = tabela.div(tabela.sum(axis=1), axis=0).mul(100)
    fig = go.Figure(go.Heatmap(
        z=procent.values, x=klasy, y=klasy, colorscale=SKALA_SEKWENCYJNA, zmin=0, zmax=100, xgap=2, ygap=2,
        text=[[f"{int(n)}<br>({liczba(p, 0)}%)" for n, p in zip(wn, wp)] for wn, wp in
              zip(tabela.values, procent.values)], texttemplate="%{text}", showscale=False,
        hovertemplate="rzeczywista: %{y}<br>przewidziana: %{x}<br>%{z:.1f}% wiersza<extra></extra>"))
    fig.update_layout(xaxis_title="klasa przewidziana", yaxis=dict(title="klasa rzeczywista", autorange="reversed"),
                      hovermode="closest", xaxis_tickangle=-15 if zadanie != "cena_godzinowa" else 0)
    wykres(fig, 360)

lewa, prawa = st.columns([2, 3], gap="large")
with lewa:
    st.subheader("Ważność cech")
    fig = go.Figure(go.Bar(x=waznosc["waznosc"], y=waznosc["cecha"], orientation="h", marker_color=POMARANCZOWY,
                           text=[f"{liczba(100 * v, 1)}%" for v in waznosc["waznosc"]], textposition="outside",
                           cliponaxis=False, hovertemplate="%{y}: %{x:.3f}<extra></extra>"))
    fig.update_layout(xaxis=dict(title="ważność (spadek nieczystości Giniego)", tickformat=".0%",
                                 range=[0, waznosc["waznosc"].max() * 1.25]), hovermode="closest", bargap=0.35)
    wykres(fig, 360)
with prawa:
    st.subheader("Reguły decyzyjne (drzewo o głębokości 3)")
    st.code(reguly, language=None)

if zadanie == "cena_godzinowa":
    wniosek(f"Drzewo decyzyjne poprawnie wskazuje klasę ceny w <b>{liczba(100 * najlepszy['dokladnosc'], 0)}%</b> "
            f"godzin 2026 r., wobec {liczba(100 * bazowy['dokladnosc'], 0)}% dla reguły „klasa typowa dla danej "
            "godziny” i 33% dla losowego wyboru. Najważniejsze są <b>godzina doby</b> i <b>promieniowanie "
            "słoneczne</b>: przy dużym nasłonecznieniu godziny południowe są tanie (generacja PV), a wieczorne – "
            "drogie. Pomyłki dotyczą niemal wyłącznie klas sąsiednich (tania ↔ przeciętna, przeciętna ↔ droga). "
            "<b>Zastosowanie praktyczne:</b> planowanie zużycia elastycznego – ładowania samochodów elektrycznych, "
            "pracy pomp ciepła i magazynów energii – w godzinach przewidywanej niskiej ceny, zwłaszcza przy taryfach "
            "dynamicznych powiązanych z cenami RDN.")
else:
    wniosek(f"Drzewo przewiduje kształt krzywej cen doby następnej poprawnie w <b>"
            f"{liczba(100 * najlepszy['dokladnosc'], 0)}%</b> dób 2026 r. (dokładność zrównoważona "
            f"{liczba(100 * najlepszy['dokladnosc_zrownowazona'], 0)}%), wobec "
            f"{liczba(100 * bazowy['dokladnosc'], 0)}% dla reguły „klaster typowy dla miesiąca”. Decyduje przede "
            "wszystkim <b>promieniowanie słoneczne</b> – wyznacza, czy w południe wystąpi głęboki spadek cen – oraz "
            "dzień tygodnia i wiatr. Pomyłki dotyczą głównie par klastrów z tej samej pory roku (dwa klastry "
            "wiosenno-letnie różnią się głębokością południowego spadku cen); klastry letnie i zimowe praktycznie nie są mylone. "
            "<b>Zastosowanie:</b> wstępna ocena kształtu krzywej cen przed publikacją wyników RDN, np. przy planowaniu "
            "pracy magazynu energii (ładowanie w południe, rozładowanie wieczorem).")

st.subheader("Drzewo decyzyjne w regresji – porównanie z innymi modelami")
metryki_reg = zapytanie("SELECT * FROM metryki_modeli ORDER BY mape_proc")
fig = go.Figure(go.Bar(
    x=metryki_reg["mape_proc"], y=metryki_reg["model"], orientation="h",
    marker_color=[POMARANCZOWY if m == "Drzewo decyzyjne" else "#9ec5f4" for m in metryki_reg["model"]],
    text=[f"{liczba(v, 2)}%" for v in metryki_reg["mape_proc"]], textposition="outside", cliponaxis=False,
    hovertemplate="%{y}: MAPE %{x:.2f}%<extra></extra>"))
fig.update_layout(xaxis=dict(title="MAPE prognozy zapotrzebowania – 2026 [%]",
                             range=[0, metryki_reg["mape_proc"].max() * 1.2]),
                  yaxis=dict(autorange="reversed"), hovermode="closest", bargap=0.35)
wykres(fig, 300)
drzewo = metryki_reg.set_index("model").loc["Drzewo decyzyjne", "mape_proc"]
wniosek(f"W zadaniu regresji (prognoza zapotrzebowania) pojedyncze drzewo decyzyjne osiąga MAPE "
        f"{liczba(drzewo, 2)}% – podobnie jak regresja liniowa, ale wyraźnie gorzej niż zespoły drzew "
        "(Random Forest, HistGradientBoosting). Pojedyncze drzewo przewiduje wartości „schodkowo” (jedna wartość na "
        "liść), a zespoły uśredniają wiele drzew i dzięki temu lepiej odwzorowują ciągłą zmienność zapotrzebowania. "
        "Drzewo pozostaje jednak najłatwiejsze do wyjaśnienia – stanowi punkt wyjścia metod zespołowych.")
