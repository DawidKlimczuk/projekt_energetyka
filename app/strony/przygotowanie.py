import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.przygotowanie import PLIK_CSV
from wspolne import (AKCENT, MORSKI, NIEBIESKI, POMARANCZOWY, TUSZ_WYCISZONY, ZOLTY, liczba, naglowek, wniosek,
                     wykres, zapytanie, zbior)

KOLORY_TYPOW = {"numeryczny": NIEBIESKI, "kategoryczny": POMARANCZOWY, "binarny": MORSKI, "czasowy": ZOLTY}
KOLORY_IMPUTACJI = {"średnia": TUSZ_WYCISZONY, "mediana": "#b4b2a9", "regresja liniowa": POMARANCZOWY,
                    "interpolacja liniowa": NIEBIESKI}
NAZWY = {"zapotrzebowanie_mw": "Zapotrzebowanie [MW]", "temperatura_c": "Temperatura [°C]",
         "cena_pln_mwh": "Cena [PLN/MWh]", "wiatr_100m_ms": "Wiatr 100 m [m/s]"}


@st.cache_data
def plik_csv():
    return PLIK_CSV.read_bytes()


naglowek("Przetwarzanie danych", "Przygotowanie danych do analizy",
         "Struktura zbioru i klasyfikacja atrybutów, kontrola poprawności, techniki imputacji, "
         "normalizacja Min-Max, dyskretyzacja oraz zapis przygotowanego zbioru do pliku CSV.")

dane = zbior()
atrybuty = zapytanie("SELECT * FROM atrybuty")

z_struktura, z_jakosc, z_imputacja, z_normalizacja, z_dyskretyzacja = st.tabs([
    "Struktura i atrybuty", "Kontrola poprawności", "Imputacja braków", "Normalizacja Min-Max", "Dyskretyzacja"])

# ---------------------------------------------------------------------------
with z_struktura:
    st.subheader("Zbiory danych i ich rodzaje")
    st.markdown("""
Projekt łączy **pięć zbiorów źródłowych** (szczegóły – strona „Dane i metodyka”). Wszystkie mają charakter
**szeregów czasowych**; dane pogodowe są dodatkowo **przestrzenne** (10 lokalizacji o znanych współrzędnych
geograficznych), a zintegrowany zbiór godzinowy jest **zbiorem tabelarycznym** (wiersz = godzina, kolumna = atrybut).
""")
    st.dataframe(pd.DataFrame([
        ("PSE – archiwum", "CSV (separator „;”, kodowanie cp1250)", "strukturalne", "szereg czasowy",
         "data + godzina doby handlowej"),
        ("PSE – API raporty.pse.pl", "JSON (OData)", "półstrukturalne", "szereg czasowy", "czas UTC (koniec okresu 15 min)"),
        ("ENTSO-E / energy-charts", "JSON", "półstrukturalne", "szereg czasowy", "znacznik czasu UNIX"),
        ("Ceny RDN + kurs NBP", "JSON", "półstrukturalne", "szereg czasowy", "czas UTC; data (kurs dzienny)"),
        ("Open-Meteo (ERA5)", "JSON", "półstrukturalne", "szereg czasowy + przestrzenny",
         "czas UTC + współrzędne lokalizacji"),
        ("Kalendarz świąt (holidays)", "generowany w Pythonie", "strukturalne", "tabelaryczny", "data"),
    ], columns=["Zbiór", "Format źródłowy", "Rodzaj danych", "Rodzaj zbioru", "Atrybut czasu (wspólny)"]),
        hide_index=True, width="stretch")
    wniosek("<b>Wspólnym atrybutem</b> wszystkich zbiorów jest czas. Po sprowadzeniu go do jednej postaci – początku "
            "godziny w UTC (<b>czas_utc</b>) – zbiory łączone są relacją 1 : 1 w jeden zbiór godzinowy. Dane "
            "pogodowe łączone są dodatkowo przez identyfikator lokalizacji (<b>id_stacji</b>), a kalendarz – przez "
            "datę (<b>data</b>). Danych niestrukturalnych (tekst, obrazy) projekt nie wykorzystuje; jedynie "
            "odpowiedzi HTML serwera PSE są rozpoznawane jako błąd i pobieranie jest ponawiane.")

    st.subheader("Klasyfikacja atrybutów zbioru godzinowego")
    lewa, prawa = st.columns([1, 3], gap="large")
    with lewa:
        liczby = atrybuty.groupby("typ").size().reindex(list(KOLORY_TYPOW)).fillna(0)
        fig = go.Figure(go.Bar(x=liczby.values, y=liczby.index, orientation="h",
                               marker_color=[KOLORY_TYPOW[t] for t in liczby.index], text=liczby.values.astype(int),
                               textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: %{x} atrybutów<extra></extra>"))
        fig.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="liczba atrybutów", hovermode="closest",
                          bargap=0.4)
        wykres(fig, 280)
        st.caption("**Numeryczne** – wartości liczbowe, na których wykonuje się działania arytmetyczne. "
                   "**Kategoryczne** – skończony zbiór kategorii (nominalne lub porządkowe). "
                   "**Binarne** – dwie wartości (0/1). **Czasowe** – znaczniki czasu, klucze łączące zbiory.")
    with prawa:
        st.dataframe(atrybuty.rename(columns={
            "atrybut": "Atrybut", "opis": "Opis", "typ": "Typ", "podtyp": "Podtyp", "skala": "Skala pomiarowa",
            "jednostka": "Jednostka", "zrodlo": "Źródło", "liczba_unikalnych": "Wartości unikalne",
            "braki": "Braki"}), hide_index=True, width="stretch", height=420)
    st.caption("Atrybuty godzina, dzień tygodnia i miesiąc zapisane są liczbami, ale mają charakter kategorii "
               "porządkowych i cyklicznych (po godzinie 23 następuje 0) – w modelu liniowym kodowane są metodą "
               "one-hot. Braki w prognozach PSE są strukturalne (każda z dwóch prognoz publikowana była w innym "
               "okresie) i nie są uzupełniane.")

    st.subheader("Statystyki opisowe atrybutów numerycznych")
    statystyki = zapytanie("SELECT * FROM statystyki_opisowe").set_index("atrybut")
    st.dataframe(statystyki.rename(columns={
        "liczba": "N", "srednia": "Średnia", "odchylenie": "Odch. std.", "minimum": "Min", "kwartyl_1": "Q1",
        "mediana": "Mediana", "kwartyl_3": "Q3", "maksimum": "Max", "skosnosc": "Skośność", "kurtoza": "Kurtoza",
        "wartosci_odstajace": "Odstające (IQR)"}).rename_axis("Atrybut"),
        width="stretch", column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                        ["Średnia", "Odch. std.", "Min", "Q1", "Mediana", "Q3", "Max", "Skośność",
                                         "Kurtoza"]})
    st.caption("Skośność > 0 – rozkład prawostronnie asymetryczny (np. generacja PV: wiele godzin nocnych z zerem). "
               "Wartości odstające wyznaczono regułą 1,5 · IQR; są to rzeczywiste zjawiska (np. ceny ujemne i skoki "
               "cen w 2022 r.), dlatego nie są usuwane.")

# ---------------------------------------------------------------------------
with z_jakosc:
    st.subheader("Reguły poprawności danych")
    kontrola = zapytanie("SELECT * FROM kontrola_poprawnosci")
    st.dataframe(kontrola.rename(columns={"regula": "Reguła", "opis": "Warunek", "naruszenia": "Naruszenia",
                                          "dzialanie": "Działanie przy naruszeniu"}),
                 hide_index=True, width="stretch")
    wniosek(f"Zintegrowany zbiór nie zawiera duplikatów ani wartości spoza dopuszczalnych zakresów "
            f"(łącznie <b>{int(kontrola['naruszenia'].sum())}</b> naruszeń). Błędy występujące w danych "
            "surowych usunięto wcześniej, na etapie integracji: powtórzone godziny przy zmianie czasu (praca w UTC), "
            "duplikaty rekordów API (usuwane po kluczu czasu), liczby zapisane ze spacją jako separatorem tysięcy "
            "(„15 231”) oraz krótkie luki – uzupełnione interpolacją liniową (do 3 godzin).")
    jakosc = zapytanie("SELECT * FROM jakosc_danych")
    st.markdown("**Braki danych przed i po uzupełnieniu krótkich luk**")
    st.dataframe(jakosc.rename(columns={"zmienna": "Atrybut", "liczba_godzin": "Liczba godzin",
                                        "braki_przed": "Braki przed", "braki_po": "Braki po",
                                        "kompletnosc_proc": "Kompletność [%]"}), hide_index=True, width="stretch")
    st.subheader("Wpływ jakości danych na wyniki analizy")
    st.markdown("""
- **Duplikaty** zawyżają wagę powtórzonych okresów – np. podwójna godzina przy zmianie czasu zniekształciłaby
  profil dobowy i średnie dobowe.
- **Błędne wartości** (np. zapotrzebowanie równe 0 po awarii eksportu) zaniżają średnie, zawyżają odchylenie
  standardowe i silnie wpływają na metody oparte na odległości (K-means) oraz na współczynnik Pearsona.
- **Braki danych** usuwane wierszami skracają szereg i przerywają ciągłość, przez co cechy opóźnione modelu
  (wartość sprzed 48 h i 7 dni) byłyby niedostępne także dla kolejnych godzin.
- **Niespójne jednostki** (ceny w EUR i PLN, rozdzielczość 15 min i 1 h) uniemożliwiają porównanie okresów –
  dlatego ceny przeliczono na PLN po kursie NBP, a dane 15-minutowe zagregowano do godzin.
""")

# ---------------------------------------------------------------------------
with z_imputacja:
    st.subheader("Porównanie technik uzupełniania brakujących wartości")
    st.markdown("Z kompletnych atrybutów usunięto losowo **5% wartości**, a następnie odtworzono je czterema "
                "metodami. Ponieważ wartości prawdziwe są znane, można zmierzyć błąd każdej techniki.")
    imputacja = zapytanie("SELECT * FROM imputacja_porownanie")
    kolumny = st.columns(3)
    for kolumna, (atrybut, czesc) in zip(kolumny, imputacja.groupby("atrybut", sort=False)):
        with kolumna:
            czesc = czesc.sort_values("mae", ascending=False)
            fig = go.Figure(go.Bar(
                x=czesc["mae"], y=czesc["metoda"], orientation="h",
                marker_color=[KOLORY_IMPUTACJI[m] for m in czesc["metoda"]],
                text=[liczba(v, 1) for v in czesc["mae"]], textposition="outside", cliponaxis=False,
                hovertemplate="%{y}: MAE %{x:,.1f}<extra></extra>"))
            fig.update_layout(title=dict(text=NAZWY[atrybut], font_size=14), xaxis_title="MAE odtworzenia",
                              hovermode="closest", bargap=0.35, xaxis_range=[0, czesc["mae"].max() * 1.3])
            wykres(fig, 260)
    st.dataframe(imputacja.pivot(index="metoda", columns="atrybut", values="rmse").rename(columns=NAZWY)
                 .rename_axis("RMSE odtworzenia"), width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.1f") for c in NAZWY.values()})
    wniosek("<b>Średnia i mediana</b> ignorują strukturę szeregu – wstawiają tę samą wartość niezależnie od godziny "
            "i pory roku, co dodatkowo zaniża zmienność atrybutu. <b>Regresja</b> wykorzystuje zależność od godziny, "
            "kalendarza i pogody i zmniejsza błąd 1,2–2,6 razy. Najdokładniejsza jest <b>interpolacja liniowa</b>, "
            "ponieważ sąsiednie godziny szeregu czasowego są silnie skorelowane – dlatego zastosowano ją w projekcie "
            "do uzupełniania krótkich luk (do 3 godzin). Przy długich lukach interpolacja traci tę przewagę, więc "
            "dłuższe braki pozostawiono jako braki.")

# ---------------------------------------------------------------------------
with z_normalizacja:
    st.subheader("Normalizacja metodą Min-Max")
    st.latex(r"x' = \frac{x - x_{\min}}{x_{\max} - x_{\min}} \in [0;\,1]")
    st.markdown("Normalizacja sprowadza atrybuty o różnych jednostkach i zakresach (MW, °C, PLN/MWh, %) do wspólnego "
                "przedziału [0; 1]. Jest konieczna w metodach opartych na odległości (K-means, grupowanie "
                "hierarchiczne) i w PCA – bez niej o wyniku decydowałby atrybut o największym zakresie liczbowym "
                "(np. zapotrzebowanie w MW przy temperaturze w °C). Kształt rozkładu nie zmienia się – przekształcenie "
                "jest liniowe.")
    normalizacja = zapytanie("SELECT * FROM normalizacja_porownanie").set_index("atrybut")
    lewa, prawa = st.columns([3, 2], gap="large")
    with lewa:
        st.dataframe(normalizacja.rename(columns={
            "min_przed": "Min przed", "max_przed": "Max przed", "srednia_przed": "Średnia przed",
            "odchylenie_przed": "Odch. przed", "min_po": "Min po", "max_po": "Max po", "srednia_po": "Średnia po",
            "odchylenie_po": "Odch. po"}).rename_axis("Atrybut"), width="stretch",
            column_config={c: st.column_config.NumberColumn(format="%.3f") for c in
                           ["Min po", "Max po", "Średnia po", "Odch. po"]})
    with prawa:
        wybrany = st.selectbox("Atrybut", list(normalizacja.index), index=list(normalizacja.index).index("cena_pln_mwh"))
        x = dane[wybrany]
        x_norm = (x - x.min()) / (x.max() - x.min())
        fig = go.Figure()
        fig.add_histogram(x=x_norm, nbinsx=60, name="po normalizacji", marker_color=NIEBIESKI,
                          hovertemplate="%{x:.2f}: %{y} godzin<extra></extra>")
        fig.update_layout(xaxis_title=f"{wybrany} po normalizacji Min-Max", yaxis_title="liczba godzin",
                          hovermode="closest", showlegend=False, bargap=0.05)
        wykres(fig, 300)
        st.caption(f"Przed normalizacją: od {liczba(x.min(), 1)} do {liczba(x.max(), 1)}; po – od 0 do 1. "
                   "Wrażliwość na wartości skrajne: pojedyncze ekstremum (np. cena 3 678 PLN/MWh w 2022 r.) "
                   "„ściska” pozostałe obserwacje w wąskim przedziale.")

# ---------------------------------------------------------------------------
with z_dyskretyzacja:
    st.subheader("Dyskretyzacja – przekształcenie atrybutów ciągłych w dyskretne")
    st.markdown("""
Dyskretyzacja dzieli zakres atrybutu ciągłego na przedziały i zastępuje wartość etykietą przedziału. Upraszcza
interpretację, ogranicza wpływ szumu i wartości odstających oraz pozwala zastosować metody wymagające kategorii
(np. tabele krzyżowe, klasyfikacja). Porównano trzy metody podziału:
- **temperatura** – progi ustalone wiedzą dziedzinową (mróz, chłodno, umiarkowanie, ciepło, upał),
- **wiatr na 100 m** – 5 przedziałów o **równej szerokości** (`pd.cut`),
- **cena energii** – 3 przedziały o **równej liczności** – tercyle (`pd.qcut`).
""")
    klasy = zapytanie("SELECT * FROM dyskretyzacja_klasy")
    wybor = st.segmented_control("Atrybut", ["temperatura_c", "wiatr_100m_ms", "cena_pln_mwh"],
                                 default="temperatura_c", format_func=lambda a: NAZWY[a], key="dyskretyzacja")
    wybor = wybor or "temperatura_c"
    czesc = klasy[klasy["atrybut"] == wybor].sort_values("nr_klasy")

    lewa, prawa = st.columns(2, gap="large")
    with lewa:
        st.markdown("**Przed: rozkład wartości ciągłych i granice przedziałów**")
        fig = go.Figure(go.Histogram(x=dane[wybor], nbinsx=80, marker_color=TUSZ_WYCISZONY,
                                     hovertemplate="%{x}: %{y} godzin<extra></extra>"))
        for granica in czesc["gorna_granica"].dropna().iloc[:-1] if wybor != "temperatura_c" else \
                czesc["gorna_granica"].dropna():
            fig.add_vline(x=granica, line=dict(color=AKCENT, width=2, dash="dash"))
        fig.update_layout(xaxis_title=NAZWY[wybor], yaxis_title="liczba godzin", hovermode="closest", bargap=0.05)
        wykres(fig, 330)
    with prawa:
        st.markdown("**Po: liczba godzin w przedziałach**")
        fig = go.Figure(go.Bar(x=czesc["klasa"], y=czesc["liczba_godzin"], marker_color=AKCENT,
                               text=[liczba(v) for v in czesc["liczba_godzin"]], textposition="outside",
                               cliponaxis=False, hovertemplate="%{x}: %{y:,} godzin<extra></extra>"))
        fig.update_layout(yaxis_title="liczba godzin", hovermode="closest", bargap=0.35)
        wykres(fig, 330)

    tabela = czesc[["klasa", "dolna_granica", "gorna_granica", "liczba_godzin", "srednia_atrybutu",
                    "srednie_zapotrzebowanie_mw", "srednia_cena_pln_mwh"]].rename(columns={
        "klasa": "Klasa", "dolna_granica": "Od", "gorna_granica": "Do", "liczba_godzin": "Liczba godzin",
        "srednia_atrybutu": "Średnia atrybutu", "srednie_zapotrzebowanie_mw": "Śr. zapotrzebowanie [MW]",
        "srednia_cena_pln_mwh": "Śr. cena [PLN/MWh]"})
    st.dataframe(tabela, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.1f") for c in
                                ["Od", "Do", "Średnia atrybutu", "Śr. zapotrzebowanie [MW]", "Śr. cena [PLN/MWh]"]})
    opisy = {
        "temperatura_c": "Przedziały dziedzinowe mają różną liczność (najwięcej godzin „chłodnych”), ale każdy ma "
                         "jasną interpretację. Zapotrzebowanie jest najwyższe przy mrozie, najniższe w klasie "
                         "„umiarkowanie” i ponownie rośnie przy upale (klimatyzacja) – zależność ma kształt litery U, "
                         "co dyskretyzacja pokazuje bez budowy modelu.",
        "wiatr_100m_ms": "Przedziały o równej szerokości są łatwe do wyznaczenia, ale przy rozkładzie skośnym "
                         "skrajne klasy zawierają bardzo mało obserwacji (klasa „bardzo silny” – kilkadziesiąt godzin). "
                         "Średnia cena spada z ok. 590 PLN/MWh przy bardzo słabym wietrze do ok. 310–350 PLN/MWh przy "
                         "silnym – efekt generacji wiatrowej (pytanie P3).",
        "cena_pln_mwh": "Tercyle dają klasy równoliczne, ale granice zależą od rozkładu danych (w tym od wysokich "
                        "cen z 2022 r.). Ten sam sposób podziału – w obrębie każdej doby – wykorzystano jako zmienną "
                        "klasy w klasyfikacji drzewem decyzyjnym.",
    }
    wniosek(f"<b>Porównanie przed i po przekształceniu.</b> Zamiast {liczba(dane[wybor].nunique())} różnych "
            f"wartości atrybut przyjmuje {len(czesc)} kategorie – kosztem utraty informacji o różnicach wewnątrz "
            f"przedziału. {opisy[wybor]}")

st.subheader("Zapis przygotowanego zbioru")
st.markdown(f"Oczyszczony zbiór godzinowy wraz z atrybutami znormalizowanymi (`*_minmax`) i dyskretnymi "
            f"(`klasa_*`) zapisano w pliku **`data/csv/zbior_przygotowany.csv`** (UTF-8, separator przecinek, "
            f"{liczba(len(dane))} wierszy). Plik tworzy funkcja `src/przygotowanie.py → wykonaj()`.")
st.download_button("Pobierz zbior_przygotowany.csv", plik_csv(), "zbior_przygotowany.csv", "text/csv",
                   icon=":material/download:")
