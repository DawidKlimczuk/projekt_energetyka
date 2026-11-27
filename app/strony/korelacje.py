import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.korelacje_pca import ATRYBUTY_KORELACJI, najsilniejsze_pary
from wspolne import (AKCENT, MORSKI, NIEBIESKI, POMARANCZOWY, SKALA_ROZBIEZNA, ZOLTY, liczba, naglowek, wniosek,
                     wykres, zapytanie)

METODY = {"pearson": "Pearsona", "spearman": "Spearmana", "kendall": "Kendalla"}
KOLORY_SEZONOW = {"zima": NIEBIESKI, "wiosna": MORSKI, "lato": ZOLTY, "jesień": POMARANCZOWY}

naglowek("Analiza danych", "Korelacje i redukcja wymiarowości",
         "Zależności między atrybutami mierzone trzema współczynnikami korelacji oraz analiza składowych głównych (PCA).")

korelacje = zapytanie("SELECT * FROM korelacje")
z_korelacje, z_pca = st.tabs(["Korelacje", "Analiza składowych głównych (PCA)"])

with z_korelacje:
    st.markdown("""
- **Pearsona (r)** – mierzy siłę zależności **liniowej**; wrażliwy na wartości odstające.
- **Spearmana (ρ)** – korelacja rang; mierzy zależność **monotoniczną** (także nieliniową), odporny na wartości skrajne.
- **Kendalla (τ)** – oparty na zgodności uporządkowania par obserwacji; również rangowy, przyjmuje zwykle mniejsze
  wartości bezwzględne niż ρ, ale ma prostszą interpretację (różnica prawdopodobieństw zgodnego i niezgodnego
  uporządkowania pary).

Współczynniki obliczono metodą `DataFrame.corr()` biblioteki pandas dla 41 615 obserwacji godzinowych.
""")
    metoda = st.segmented_control("Współczynnik", list(METODY), default="spearman",
                                  format_func=lambda m: METODY[m], key="korelacje_metoda") or "spearman"
    macierz = (korelacje[korelacje["metoda"] == metoda]
               .pivot(index="atrybut_1", columns="atrybut_2", values="wspolczynnik")
               .reindex(index=list(ATRYBUTY_KORELACJI), columns=list(ATRYBUTY_KORELACJI)))
    nazwy = list(ATRYBUTY_KORELACJI.values())
    fig = go.Figure(go.Heatmap(
        z=macierz.values, x=nazwy, y=nazwy, zmin=-1, zmax=1, colorscale=SKALA_ROZBIEZNA, xgap=2, ygap=2,
        text=[[liczba(v, 2) for v in wiersz] for wiersz in macierz.values], texttemplate="%{text}",
        textfont_size=11, colorbar=dict(title="współczynnik"),
        hovertemplate="%{y} × %{x}: %{z:.3f}<extra></extra>"))
    fig.update_layout(yaxis=dict(autorange="reversed"), hovermode="closest", xaxis_tickangle=-35)
    wykres(fig, 560)

    st.subheader("Najsilniejsze zależności – porównanie trzech metod")
    pary = najsilniejsze_pary(korelacje)
    pary["atrybut_1"] = pary["atrybut_1"].map(ATRYBUTY_KORELACJI)
    pary["atrybut_2"] = pary["atrybut_2"].map(ATRYBUTY_KORELACJI)
    st.dataframe(pary.rename(columns={"atrybut_1": "Atrybut 1", "atrybut_2": "Atrybut 2", "pearson": "r Pearsona",
                                      "spearman": "ρ Spearmana", "kendall": "τ Kendalla", "sila": "Siła zależności"}),
                 hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format="%.3f")
                                for c in ["r Pearsona", "ρ Spearmana", "τ Kendalla"]})
    wniosek("Najsilniejsze zależności dotyczą par <b>pogoda → generacja OZE</b> (promieniowanie – PV, wiatr – "
            "generacja wiatrowa: ρ ≈ 0,94). Cena energii jest silniej związana z <b>zapotrzebowaniem netto</b> "
            "(po odjęciu wiatru i PV) i udziałem węgla niż z samym zapotrzebowaniem – to zapotrzebowanie netto musi "
            "pokryć droższa generacja konwencjonalna. Dla zależności nieliniowych (krzywa mocy, cena) ρ Spearmana "
            "jest wyższy od r Pearsona. Silnie skorelowane pary (udział OZE i węgla, r = −0,92) niosą niemal tę samą "
            "informację – w modelowaniu wystarczy jeden z atrybutów, a redundancję tę wykorzystuje PCA.")
    st.caption("Ograniczenia: współczynniki korelacji mierzą wyłącznie zależność liniową lub monotoniczną. Korelacja "
               "temperatury z zapotrzebowaniem jest słaba (r ≈ −0,24), choć zależność jest wyraźna – ma kształt "
               "litery U (strona „Pogoda a system”). Korelacja nie oznacza też związku przyczynowego – część "
               "zależności wynika ze wspólnej sezonowości atrybutów.")

with z_pca:
    wariancja = zapytanie("SELECT * FROM pca_wariancja ORDER BY skladowa")
    ladunki = zapytanie("SELECT * FROM pca_ladunki")
    doby = zapytanie("SELECT p.*, k.sezon, k.rok FROM pca_doby AS p JOIN dim_kalendarz AS k ON k.data = p.data")
    st.markdown("""
**Analiza składowych głównych (PCA)** zastępuje skorelowane atrybuty mniejszą liczbą nowych, nieskorelowanych zmiennych
(składowych głównych) – kombinacji liniowych atrybutów pierwotnych, uporządkowanych według wyjaśnianej wariancji.
Wybrano PCA, a nie LDA, ponieważ PCA jest metodą **nienadzorowaną** – opisuje strukturę samych danych, podczas gdy
LDA wymaga zmiennej klasy i szuka kierunków najlepiej ją rozdzielających. Obserwacją jest **doba** (średnie dobowe
11 atrybutów, 1 734 doby); atrybuty zostały **standaryzowane** (`StandardScaler`), ponieważ mają różne jednostki.
Obliczenia: `sklearn.decomposition.PCA`.
""")
    dwie = wariancja.loc[wariancja["skladowa"] == 2, "wariancja_skumulowana_proc"].iloc[0]
    trzy = wariancja.loc[wariancja["skladowa"] == 3, "wariancja_skumulowana_proc"].iloc[0]
    lewa, prawa = st.columns(2, gap="large")
    with lewa:
        st.subheader("Wariancja wyjaśniana przez składowe")
        fig = go.Figure()
        fig.add_bar(x=wariancja["skladowa"], y=wariancja["wariancja_proc"], name="składowa", marker_color=AKCENT,
                    hovertemplate="PC%{x}: %{y:.1f}%<extra></extra>")
        fig.add_scatter(x=wariancja["skladowa"], y=wariancja["wariancja_skumulowana_proc"], name="skumulowana",
                        mode="lines+markers", line=dict(color=POMARANCZOWY, width=2),
                        hovertemplate="PC1–PC%{x}: %{y:.1f}%<extra></extra>")
        fig.update_layout(xaxis=dict(title="składowa główna", dtick=1), yaxis_title="wariancja wyjaśniona [%]",
                          hovermode="x unified")
        wykres(fig, 360)
    with prawa:
        st.subheader("Ładunki trzech pierwszych składowych")
        macierz = (ladunki[ladunki["skladowa"] <= 3].pivot(index="atrybut", columns="skladowa", values="ladunek")
                   .reindex(list(ATRYBUTY_KORELACJI)))
        fig = go.Figure(go.Heatmap(
            z=macierz.values, x=[f"PC{s}" for s in macierz.columns], y=list(ATRYBUTY_KORELACJI.values()),
            zmin=-0.6, zmax=0.6, colorscale=SKALA_ROZBIEZNA, xgap=2, ygap=2,
            text=[[liczba(v, 2) for v in w] for w in macierz.values], texttemplate="%{text}",
            hovertemplate="%{y} → %{x}: %{z:.3f}<extra></extra>", colorbar=dict(title="ładunek")))
        fig.update_layout(yaxis=dict(autorange="reversed"), hovermode="closest")
        wykres(fig, 360)

    st.subheader("Doby w przestrzeni dwóch pierwszych składowych")
    fig = go.Figure()
    for sezon, kolor in KOLORY_SEZONOW.items():
        czesc = doby[doby["sezon"] == sezon]
        fig.add_scatter(x=czesc["pc1"], y=czesc["pc2"], mode="markers", name=sezon,
                        marker=dict(color=kolor, size=6, opacity=0.6),
                        customdata=czesc["data"].dt.strftime("%d.%m.%Y"),
                        hovertemplate="%{customdata}<br>PC1 %{x:.2f} · PC2 %{y:.2f}<extra></extra>")
    fig.update_layout(xaxis_title="PC1 – „sezon słoneczny ↔ sezon węglowy”",
                      yaxis_title="PC2 – „pogoda wietrzna”", hovermode="closest")
    wykres(fig, 460)
    wniosek(f"Dwie pierwsze składowe wyjaśniają <b>{liczba(dwie, 1)}%</b>, a trzy – <b>{liczba(trzy, 1)}%</b> "
            "zmienności 11 atrybutów, więc dane można opisać trzema zmiennymi zamiast jedenastu. "
            "<b>PC1</b> przeciwstawia doby słoneczne i ciepłe (wysoka generacja PV, promieniowanie, udział OZE) "
            "dobom z wysokim zapotrzebowaniem netto i udziałem węgla – na wykresie oddziela lato od zimy. "
            "<b>PC2</b> to oś wiatru (prędkość wiatru i generacja wiatrowa): zimą doby są przeciętnie bardziej wietrzne, "
            "ale w każdym sezonie rozrzut wzdłuż PC2 jest duży, ponieważ wiatr zależy od bieżącej sytuacji synoptycznej. <b>PC3</b> łączy zapotrzebowanie i cenę z małym zachmurzeniem. "
            "Wynik potwierdza, że pogoda wpływa na system dwoma odrębnymi kanałami: słońcem (głównie sezonowo) i wiatrem "
            "(głównie synoptycznie).")
