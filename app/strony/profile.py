import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy.cluster.hierarchy import dendrogram

from wspolne import (AKCENT, DNI, MORSKI, NIEBIESKI, POMARANCZOWY, ZOLTY, liczba, naglowek, wniosek, wykres,
                     zapytanie)

# cztery klastry – pierwsze cztery sloty palety kategorycznej
KOLORY_KLASTROW = [NIEBIESKI, POMARANCZOWY, MORSKI, ZOLTY]

naglowek("Analiza danych · pytanie P5", "Typowe profile dobowe",
         "Grupowanie dobowych przebiegów zapotrzebowania i cen (każda doba = wektor 24 wartości) metodą "
         "k-średnich (K-means) oraz metodą hierarchiczną – porównanie obu metod.")

wybor = st.segmented_control("Profile", ["zapotrzebowanie", "ceny"], default="zapotrzebowanie",
                             format_func=lambda k: {"zapotrzebowanie": "Zapotrzebowanie na moc",
                                                    "ceny": "Ceny energii"}[k], key="profile_wybor")
wybor = wybor or "zapotrzebowanie"
jednostka = "MW" if wybor == "zapotrzebowanie" else "PLN/MWh"

doby = zapytanie("SELECT * FROM v_klastry_doby WHERE zmienna = ? ORDER BY data", (wybor,))
opis = zapytanie("SELECT * FROM klastry_opis WHERE zmienna = ? ORDER BY klaster", (wybor,)).set_index("klaster")
profile = zapytanie("SELECT * FROM klastry_profile WHERE zmienna = ? ORDER BY klaster, godzina", (wybor,))
sylwetki = zapytanie("SELECT * FROM klastry_sylwetka WHERE zmienna = ? ORDER BY k", (wybor,))
kolor = {k: KOLORY_KLASTROW[i % 4] for i, k in enumerate(opis.index)}

lewa, prawa = st.columns([1, 1], gap="large")
with lewa:
    st.subheader("Profile przeciętne klastrów")
    fig = go.Figure()
    for k, wiersz in opis.iterrows():
        czesc = profile[profile["klaster"] == k]
        fig.add_scatter(x=czesc["godzina"], y=czesc["wartosc"], mode="lines", name=wiersz["nazwa"],
                        line=dict(color=kolor[k], width=2.5),
                        hovertemplate=f"{wiersz['nazwa']}: %{{y:,.0f}} {jednostka}<extra></extra>")
    fig.update_layout(xaxis_title="godzina doby", yaxis_title=f"średnia wartość [{jednostka}]", xaxis_dtick=2)
    wykres(fig, 430)

with prawa:
    st.subheader("Charakterystyka klastrów")
    sklad = pd.crosstab(doby["klaster"], doby["typ_dnia"], normalize="index").mul(100)
    tabela = pd.DataFrame({
        "Klaster": opis["nazwa"],
        "Liczba dób": opis["liczba_dob"],
        f"Średni poziom [{jednostka}]": opis["sredni_poziom"].map(liczba),
        "Dni wolne [%]": (100 * opis["udzial_dni_wolnych"]).map(liczba),
    })
    st.dataframe(tabela, hide_index=True, width="stretch")
    sezony = pd.crosstab(doby["klaster"].map(opis["nazwa"]), doby["sezon"], normalize="index").mul(100).round(0)
    st.markdown("**Udział sezonów w klastrach [%]**")
    st.dataframe(sezony[[s for s in ["zima", "wiosna", "lato", "jesień"] if s in sezony]],
                 width="stretch")

st.subheader("Kalendarz przynależności dób do klastrów")
rok = st.segmented_control("Rok", sorted(doby["data"].dt.year.unique()), default=2025, key="profile_rok") or 2025
rok_doby = doby[doby["data"].dt.year == rok].copy()
rok_doby["tydzien"] = rok_doby["data"].dt.isocalendar().week.astype(int)
# dni z przełomu roku należące do tygodnia ISO sąsiedniego roku
rok_doby.loc[(rok_doby["data"].dt.month == 1) & (rok_doby["tydzien"] > 50), "tydzien"] = 0
rok_doby.loc[(rok_doby["data"].dt.month == 12) & (rok_doby["tydzien"] == 1), "tydzien"] = 53
rok_doby["dzien"] = rok_doby["data"].dt.dayofweek
rok_doby["opis"] = rok_doby["data"].dt.strftime("%d.%m.%Y") + "<br>" + rok_doby["klaster"].map(opis["nazwa"])
siatka = rok_doby.pivot(index="dzien", columns="tydzien", values="klaster")
opisy = rok_doby.pivot(index="dzien", columns="tydzien", values="opis").fillna("")

# dyskretna skala kolorów: każdy numer klastra ma stały kolor
n = len(opis)
skala = []
for i, k in enumerate(opis.index):
    skala += [[i / n, kolor[k]], [(i + 1) / n, kolor[k]]]
fig = go.Figure(go.Heatmap(
    z=siatka.values, x=siatka.columns, y=[DNI[d] for d in siatka.index], colorscale=skala,
    zmin=-0.5, zmax=n - 0.5, showscale=False, xgap=2, ygap=2,
    text=opisy.values, hovertemplate="%{text}<extra></extra>"))
fig.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="tydzień roku", hovermode="closest")
wykres(fig, 300)
st.markdown(" · ".join(f'<span style="color:{kolor[k]}">■</span> {w["nazwa"]}' for k, w in opis.iterrows()),
            unsafe_allow_html=True)

st.subheader("Dobór liczby klastrów")
fig = go.Figure(go.Scatter(x=sylwetki["k"], y=sylwetki["sylwetka"], mode="lines+markers",
                           line=dict(color=NIEBIESKI, width=2), marker_size=8,
                           hovertemplate="k = %{x}: %{y:.3f}<extra></extra>"))
fig.add_vline(x=len(opis), line=dict(color="#898781", width=1))
fig.update_layout(xaxis_title="liczba klastrów k", yaxis_title="współczynnik sylwetki", hovermode="closest")
wykres(fig, 300)

if wybor == "zapotrzebowanie":
    wniosek("Klasteryzacja samodzielnie, bez informacji o kalendarzu, rozdzieliła doby na <b>wtorki–piątki, "
            "poniedziałki, soboty oraz niedziele i święta</b>. Poniedziałki tworzą odrębny klaster, ponieważ "
            "noc poprzedzona weekendem ma wyraźnie niższe zapotrzebowanie, a amplituda dobowa jest największa.")
else:
    wniosek("Profile cen różnicują się przede wszystkim sezonowo: zimą dominuje szczyt poranny i wieczorny, "
            "natomiast wiosną i latem w godzinach południowych występuje głęboki spadek cen związany "
            "z generacją fotowoltaiczną.")
st.caption(f"Współczynnik sylwetki dla przyjętego k = {len(opis)}: "
           f"{liczba(sylwetki.set_index('k').loc[len(opis), 'sylwetka'], 3)}. Uzasadnienie wyboru k – "
           "zob. zakładka „Dane i metodyka”.")

# ---------------------------------------------------------------------------
st.divider()
st.subheader("Grupowanie hierarchiczne i porównanie z metodą k-średnich")
st.markdown("""
| | K-means | Grupowanie hierarchiczne (aglomeracyjne, metoda Warda) |
|---|---|---|
| **Zasada działania** | iteracyjne przypisywanie obserwacji do najbliższego z *k* środków i przeliczanie środków | każda doba jest początkowo osobną grupą; w kolejnych krokach łączone są dwie grupy, których połączenie najmniej zwiększa zmienność wewnątrzgrupową |
| **Liczba grup** | trzeba podać z góry | wybierana po obliczeniach – przez „przecięcie” dendrogramu na wybranej wysokości |
| **Wynik** | podział na *k* grup i ich środki | pełna hierarchia podziałów (dendrogram) |
| **Losowość** | zależy od środków początkowych (wiele startów) | deterministyczne |
| **Złożoność** | mała – nadaje się do dużych zbiorów | duża (macierz odległości wszystkich par) |

Obie metody zastosowano do tych samych, znormalizowanych profili dobowych (`sklearn.cluster.AgglomerativeClustering`,
dendrogram: `scipy.cluster.hierarchy.linkage`). Jakość grupowania oceniono **współczynnikiem sylwetki**
(*silhouette score*) – porównuje on średnią odległość obserwacji od jej grupy z odległością od najbliższej innej grupy
(zakres −1…1, im wyżej, tym lepiej rozdzielone grupy). Warunki jego zastosowania są spełnione: atrybuty są liczbowe,
w tej samej skali (po normalizacji), a odległość euklidesowa jest właściwa dla obu metod.
""")
zgodnosc = zapytanie("SELECT * FROM grupowanie_zgodnosc WHERE zmienna = ?", (wybor,)).iloc[0]
sylwetki_obu = zapytanie("SELECT * FROM grupowanie_sylwetka WHERE zmienna = ? ORDER BY k", (wybor,))
hier = zapytanie("SELECT h.*, k.typ_dnia, k.sezon FROM grupowanie_hierarchiczne_doby AS h "
                 "JOIN dim_kalendarz AS k ON k.data = h.data WHERE h.zmienna = ?", (wybor,))
polaczenia = zapytanie("SELECT grupa_a, grupa_b, odleglosc, liczebnosc FROM grupowanie_dendrogram "
                       "WHERE zmienna = ? ORDER BY krok", (wybor,)).to_numpy(dtype=float)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Sylwetka – K-means (k = 4)", liczba(zgodnosc["sylwetka_kmeans"], 3))
k2.metric("Sylwetka – hierarchiczne (k = 4)", liczba(zgodnosc["sylwetka_hier"], 3))
k3.metric("Skorygowany indeks Randa", liczba(zgodnosc["ari"], 3), help="1 = identyczne podziały, 0 = zgodność losowa")
k4.metric("Doby w odpowiadających klastrach", f"{liczba(zgodnosc['zgodnosc_proc'], 1)}%")

lewa, prawa = st.columns(2, gap="large")
with lewa:
    st.markdown("**Dendrogram (30 ostatnich połączeń)**")
    drzewo = dendrogram(polaczenia, no_plot=True, truncate_mode="lastp", p=30)
    prog = (polaczenia[-4, 2] + polaczenia[-3, 2]) / 2  # wysokość cięcia dająca 4 grupy
    fig = go.Figure()
    for x, y in zip(drzewo["icoord"], drzewo["dcoord"]):
        fig.add_scatter(x=x, y=y, mode="lines", line=dict(color=AKCENT, width=1.5), hoverinfo="skip",
                        showlegend=False)
    fig.add_hline(y=prog, line=dict(color=POMARANCZOWY, width=2, dash="dash"),
                  annotation_text="cięcie: 4 grupy", annotation_position="top left")
    fig.update_layout(xaxis=dict(showticklabels=False, title="grupy dób (w nawiasach – liczba dób)",
                                 showgrid=False),
                      yaxis_title="odległość łączenia (Ward)", hovermode="closest")
    wykres(fig, 380)
with prawa:
    st.markdown("**Współczynnik sylwetki obu metod dla kolejnych k**")
    fig = go.Figure()
    for metoda, kolor in (("K-means", NIEBIESKI), ("hierarchiczne", POMARANCZOWY)):
        czesc = sylwetki_obu[sylwetki_obu["metoda"] == metoda]
        fig.add_scatter(x=czesc["k"], y=czesc["sylwetka"], name=metoda, mode="lines+markers",
                        line=dict(color=kolor, width=2), marker_size=7)
    fig.update_layout(xaxis_title="liczba grup k", yaxis_title="współczynnik sylwetki", hovermode="x unified")
    wykres(fig, 380)

st.markdown("**Tabela krzyżowa: klastry hierarchiczne × klastry K-means (liczba dób)**")
krzyzowa = pd.crosstab(hier["nazwa_klastra"], hier["klaster_kmeans"].map(opis["nazwa"]))
krzyzowa.index.name, krzyzowa.columns.name = "grupowanie hierarchiczne", "K-means"
st.dataframe(krzyzowa, width="stretch")

if wybor == "zapotrzebowanie":
    wniosek("Obie metody wyodrębniły te same cztery typy dób (wtorki–piątki, poniedziałki, soboty, niedziele i "
            f"święta) – {liczba(zgodnosc['zgodnosc_proc'], 0)}% dób trafiło do odpowiadających sobie klastrów. "
            "K-means uzyskuje nieco wyższy współczynnik sylwetki dla każdego k, ponieważ bezpośrednio minimalizuje "
            "zmienność wewnątrz grup. Dendrogram pokazuje dodatkowo strukturę, której K-means nie daje: najpierw "
            "(najwyżej) oddzielają się dni robocze od wolnych, a dopiero później soboty od niedziel i poniedziałki "
            "od pozostałych dni roboczych. Zgodność wyników dwóch różnych algorytmów potwierdza, że znalezione "
            "profile są cechą danych, a nie artefaktem metody.")
else:
    wniosek(f"Dla profili cen zgodność obu metod jest mniejsza ({liczba(zgodnosc['zgodnosc_proc'], 0)}% dób, "
            f"indeks Randa {liczba(zgodnosc['ari'], 2)}), a sylwetka niższa niż dla zapotrzebowania – kształty "
            "krzywych cen zmieniają się płynnie między sezonami i nie tworzą wyraźnie rozdzielonych grup. Struktura "
            "sezonowa jest jednak wspólna: najwyżej w dendrogramie oddzielają się doby zimowe (bez południowego "
            "spadku cen), a kolejne podziały wyodrębniają doby wiosenno-letnie z głębokim spadkiem cen w południe "
            "(generacja PV); klastry obu metod z tej samej pory roku w większości się pokrywają. K-means daje wyższą sylwetkę dla każdego "
            "k i został przyjęty jako metoda podstawowa; grupowanie hierarchiczne służy jako weryfikacja wyniku.")
