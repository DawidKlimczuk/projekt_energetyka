-- =============================================================================
-- Tabele wyników kolejnych etapów analizy (uzupełnienie schematu z pliku schemat.sql)
--
--   * przygotowanie danych  – klasyfikacja atrybutów, statystyki opisowe, kontrola
--                             poprawności, porównanie technik imputacji, normalizacja
--                             Min-Max, dyskretyzacja (moduł src/przygotowanie.py),
--   * korelacje i PCA       – macierze korelacji trzema metodami, redukcja wymiarowości
--                             metodą składowych głównych (src/korelacje_pca.py),
--   * klasyfikacja          – drzewa decyzyjne: klasa ceny godzinowej oraz łączenie
--                             metody nienadzorowanej z nadzorowaną (src/klasyfikacja.py),
--   * grupowanie hierarchiczne i porównanie z metodą k-średnich (src/klasteryzacja.py).
--
-- Skrypt usuwa i tworzy od nowa wyłącznie tabele wymienione poniżej.
-- =============================================================================
PRAGMA foreign_keys = OFF;

DROP TABLE IF EXISTS atrybuty;
DROP TABLE IF EXISTS statystyki_opisowe;
DROP TABLE IF EXISTS kontrola_poprawnosci;
DROP TABLE IF EXISTS imputacja_porownanie;
DROP TABLE IF EXISTS normalizacja_porownanie;
DROP TABLE IF EXISTS dyskretyzacja_klasy;
DROP TABLE IF EXISTS korelacje;
DROP TABLE IF EXISTS pca_wariancja;
DROP TABLE IF EXISTS pca_ladunki;
DROP TABLE IF EXISTS pca_doby;
DROP TABLE IF EXISTS klasyfikacja_metryki;
DROP TABLE IF EXISTS klasyfikacja_macierz;
DROP TABLE IF EXISTS klasyfikacja_waznosc;
DROP TABLE IF EXISTS klasyfikacja_glebokosc;
DROP TABLE IF EXISTS klasyfikacja_reguly;
DROP TABLE IF EXISTS grupowanie_sylwetka;
DROP TABLE IF EXISTS grupowanie_zgodnosc;
DROP TABLE IF EXISTS grupowanie_hierarchiczne_doby;
DROP TABLE IF EXISTS grupowanie_dendrogram;

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- Przygotowanie danych
-- -----------------------------------------------------------------------------
-- klasyfikacja atrybutów zintegrowanego zbioru godzinowego (widok v_kse_godzinowy)
CREATE TABLE atrybuty (
    atrybut        TEXT PRIMARY KEY,
    opis           TEXT NOT NULL,
    typ            TEXT NOT NULL CHECK (typ IN ('numeryczny', 'kategoryczny', 'binarny', 'czasowy')),
    podtyp         TEXT NOT NULL,                     -- np. ciągły, dyskretny, nominalny, porządkowy
    skala          TEXT NOT NULL,                     -- skala pomiarowa
    jednostka      TEXT,
    zrodlo         TEXT NOT NULL,
    liczba_unikalnych  INTEGER NOT NULL,
    braki          INTEGER NOT NULL
);

CREATE TABLE statystyki_opisowe (
    atrybut      TEXT PRIMARY KEY REFERENCES atrybuty (atrybut),
    liczba       INTEGER NOT NULL,
    srednia      REAL NOT NULL,
    odchylenie   REAL NOT NULL,
    minimum      REAL NOT NULL,
    kwartyl_1    REAL NOT NULL,
    mediana      REAL NOT NULL,
    kwartyl_3    REAL NOT NULL,
    maksimum     REAL NOT NULL,
    skosnosc     REAL NOT NULL,
    kurtoza      REAL NOT NULL,
    wartosci_odstajace INTEGER NOT NULL               -- poza przedziałem [Q1 − 1,5·IQR; Q3 + 1,5·IQR]
);

-- reguły poprawności (dopuszczalne zakresy, duplikaty) i liczba naruszeń
CREATE TABLE kontrola_poprawnosci (
    regula      TEXT PRIMARY KEY,
    opis        TEXT NOT NULL,
    naruszenia  INTEGER NOT NULL,
    dzialanie   TEXT NOT NULL
);

-- błąd odtworzenia sztucznie usuniętych wartości różnymi technikami imputacji
CREATE TABLE imputacja_porownanie (
    atrybut   TEXT NOT NULL,
    metoda    TEXT NOT NULL,
    mae       REAL NOT NULL,
    rmse      REAL NOT NULL,
    PRIMARY KEY (atrybut, metoda)
);

CREATE TABLE normalizacja_porownanie (
    atrybut          TEXT PRIMARY KEY,
    min_przed        REAL NOT NULL,
    max_przed        REAL NOT NULL,
    srednia_przed    REAL NOT NULL,
    odchylenie_przed REAL NOT NULL,
    min_po           REAL NOT NULL,
    max_po           REAL NOT NULL,
    srednia_po       REAL NOT NULL,
    odchylenie_po    REAL NOT NULL
);

-- przedziały utworzone w dyskretyzacji i charakterystyka obserwacji w każdym z nich
CREATE TABLE dyskretyzacja_klasy (
    atrybut           TEXT NOT NULL,
    metoda            TEXT NOT NULL,
    nr_klasy          INTEGER NOT NULL,
    klasa             TEXT NOT NULL,
    dolna_granica     REAL,
    gorna_granica     REAL,
    liczba_godzin     INTEGER NOT NULL,
    srednia_atrybutu  REAL NOT NULL,
    srednie_zapotrzebowanie_mw REAL NOT NULL,
    srednia_cena_pln_mwh       REAL NOT NULL,
    PRIMARY KEY (atrybut, nr_klasy)
);

-- -----------------------------------------------------------------------------
-- Korelacje i redukcja wymiarowości (PCA)
-- -----------------------------------------------------------------------------
CREATE TABLE korelacje (
    metoda       TEXT NOT NULL CHECK (metoda IN ('pearson', 'spearman', 'kendall')),
    atrybut_1    TEXT NOT NULL,
    atrybut_2    TEXT NOT NULL,
    wspolczynnik REAL NOT NULL,
    PRIMARY KEY (metoda, atrybut_1, atrybut_2)
);

CREATE TABLE pca_wariancja (
    skladowa            INTEGER PRIMARY KEY,
    wariancja_proc      REAL NOT NULL,
    wariancja_skumulowana_proc REAL NOT NULL
);

CREATE TABLE pca_ladunki (
    skladowa  INTEGER NOT NULL REFERENCES pca_wariancja (skladowa),
    atrybut   TEXT NOT NULL,
    ladunek   REAL NOT NULL,
    PRIMARY KEY (skladowa, atrybut)
);

-- współrzędne dób w przestrzeni trzech pierwszych składowych głównych
CREATE TABLE pca_doby (
    data  TEXT PRIMARY KEY REFERENCES dim_kalendarz (data),
    pc1   REAL NOT NULL,
    pc2   REAL NOT NULL,
    pc3   REAL NOT NULL
);

-- -----------------------------------------------------------------------------
-- Klasyfikacja – drzewa decyzyjne; zadanie = 'cena_godzinowa' lub 'klaster_cen'
-- -----------------------------------------------------------------------------
CREATE TABLE klasyfikacja_metryki (
    zadanie            TEXT NOT NULL,
    model              TEXT NOT NULL,
    dokladnosc         REAL NOT NULL,
    dokladnosc_zrownowazona REAL NOT NULL,
    f1_makro           REAL NOT NULL,
    liczba_obserwacji  INTEGER NOT NULL,
    PRIMARY KEY (zadanie, model)
);

CREATE TABLE klasyfikacja_macierz (
    zadanie      TEXT NOT NULL,
    rzeczywista  TEXT NOT NULL,
    przewidziana TEXT NOT NULL,
    liczba       INTEGER NOT NULL,
    PRIMARY KEY (zadanie, rzeczywista, przewidziana)
);

CREATE TABLE klasyfikacja_waznosc (
    zadanie  TEXT NOT NULL,
    cecha    TEXT NOT NULL,
    waznosc  REAL NOT NULL,                           -- ważność Giniego (suma = 1)
    PRIMARY KEY (zadanie, cecha)
);

-- dobór maksymalnej głębokości drzewa walidacją chronologiczną
CREATE TABLE klasyfikacja_glebokosc (
    zadanie     TEXT NOT NULL,
    glebokosc   INTEGER NOT NULL,
    dokladnosc_uczenie   REAL NOT NULL,
    dokladnosc_walidacja REAL NOT NULL,
    PRIMARY KEY (zadanie, glebokosc)
);

-- reguły decyzyjne drzewa (tekst z funkcji sklearn.tree.export_text)
CREATE TABLE klasyfikacja_reguly (
    zadanie  TEXT PRIMARY KEY,
    reguly   TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- Grupowanie hierarchiczne i porównanie z metodą k-średnich
-- -----------------------------------------------------------------------------
CREATE TABLE grupowanie_sylwetka (
    zmienna   TEXT NOT NULL,
    metoda    TEXT NOT NULL CHECK (metoda IN ('K-means', 'hierarchiczne')),
    k         INTEGER NOT NULL,
    sylwetka  REAL NOT NULL,
    PRIMARY KEY (zmienna, metoda, k)
);

CREATE TABLE grupowanie_zgodnosc (
    zmienna            TEXT PRIMARY KEY,
    k                  INTEGER NOT NULL,
    sylwetka_kmeans    REAL NOT NULL,
    sylwetka_hier      REAL NOT NULL,
    ari                REAL NOT NULL,                 -- skorygowany indeks Randa
    zgodnosc_proc      REAL NOT NULL                  -- odsetek dób w odpowiadających sobie klastrach
);

CREATE TABLE grupowanie_hierarchiczne_doby (
    zmienna         TEXT NOT NULL,
    data            TEXT NOT NULL REFERENCES dim_kalendarz (data),
    klaster         INTEGER NOT NULL,
    nazwa_klastra   TEXT NOT NULL,
    klaster_kmeans  INTEGER NOT NULL,
    PRIMARY KEY (zmienna, data)
);

-- macierz połączeń metody Warda (scipy.cluster.hierarchy.linkage) – podstawa dendrogramu
CREATE TABLE grupowanie_dendrogram (
    zmienna     TEXT NOT NULL,
    krok        INTEGER NOT NULL,
    grupa_a     INTEGER NOT NULL,
    grupa_b     INTEGER NOT NULL,
    odleglosc   REAL NOT NULL,
    liczebnosc  INTEGER NOT NULL,
    PRIMARY KEY (zmienna, krok)
);
