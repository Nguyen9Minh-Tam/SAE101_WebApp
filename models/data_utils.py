# models/data_utils.py

# modules nécessaires
from re import sub
from sklearn.linear_model import LinearRegression

import config               # importer la configuration de l'application
from models.db_utils import get_db_connection # pour se connecter à la base de données
import json                 # pour manipuler les données GeoJSON
import plotly.express as px # pour la création de graphiques interactifs
import pandas as pd         # pour la manipulation et l'analyse des données 
import folium               # pour la création de cartes interactives



###################################################################
# Population mondiale par sexe et par année (item "Population mondiale")
def get_world_population_by_year(year_min=1950, year_max=2023):
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir la population mondiale par sexe et par année en additionnant chaque région
    query = """
        SELECT
            year,
            SUM(CASE WHEN   fp."MALE POPULATION. AS OF 1 JULY (THOUSANDS)" IS NOT NULL
                     THEN fp."MALE POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000
                     ELSE 0 END) AS male_population,
            SUM(CASE WHEN   fp."FEMALE POPULATION. AS OF 1 JULY (THOUSANDS)" IS NOT NULL
                     THEN fp."FEMALE POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000   
                     ELSE 0 END) AS female_population,
            SUM(CASE WHEN fp."MALE POPULATION. AS OF 1 JULY (THOUSANDS)" IS NOT NULL
                     THEN fp."MALE POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000
                     ELSE 0 END) +
            SUM(CASE WHEN fp."FEMALE POPULATION. AS OF 1 JULY (THOUSANDS)" IS NOT NULL
                     THEN fp."FEMALE POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000
                     ELSE 0 END) AS total_population
        FROM
            fact_population fp
        WHERE
            fp.location_code IN (SELECT location_code FROM region)
            AND fp.year BETWEEN ? AND ?
        GROUP BY
            fp.year
        ORDER BY
            fp.year;
    """

    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, (year_min, year_max))
    results = cursor.fetchall()
    conn.close()
    return results

# Génération du graphe de la population mondiale par sexe et par année avec Plotly
# courbes empilées + population totale (H+F)
def generate_population_plot(year_min=1950, year_max=2023):
    # Récupérer les données
    data = get_world_population_by_year(year_min, year_max)

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Année", "Hommes", "Femmes", "Total"])

    # Créer le graphe par sexe avec Plotly
    fig = px.area(
        df,
        x="Année",
        y=["Hommes", "Femmes"],
        title=f"Évolution de la population mondiale par sexe de {year_min} à {year_max}",
        labels={"value": "Population", "Année": "Année", "variable": "Sexe"},
    )

    # Ajouter la courbe de la population totale sur le graphe
    fig.add_scatter(
        x=df["Année"],
        y=df["Total"],
        mode="lines",
        name="Total (H+F)",
        line=dict(color="black", width=4),
        opacity=0.7,
    )

    # Mettre à jour la mise en page du graphe
    fig.update_layout(
        xaxis_title="Année",
        yaxis_title="Population mondiale",
        hovermode="x unified",
    )

    # Rendre le graphe en HTML
    return fig.to_html(full_html=False)

# Génération du graphe de la population mondiale par sexe avec prévisions

def generate_population_prevision_plot(year_min=1950, year_max=2100):
    # --- 1. DONNÉES ET FILTRES ---
    data = get_world_population_by_year(year_min, year_max)
    df = pd.DataFrame(data, columns=["Année", "Hommes", "Femmes", "Total"])
    df = df[df["Année"] >= year_min]
    
    # On coupe l'historique pour le dessin de base
    # (On prend 2023 comme référence fixe de "réel")
    derniere_annee_reelle = 2023 
    df_hist = df[df["Année"] <= min(year_max, derniere_annee_reelle)]
    
    # --- 2. DESSIN DE BASE (HISTORIQUE) ---
    # On formate les données pour px.area (format long)
    df_melt = df_hist.melt(id_vars="Année", value_vars=["Hommes", "Femmes"], 
                           var_name="Sexe", value_name="Population")
    
    # Création du graph avec les aires pleines (L'ordre des couleurs est géré ici)
    fig = px.area(df_melt, x="Année", y="Population", color="Sexe",
                  title=f"Population mondiale ({year_min}-{year_max})",
                  color_discrete_map={"Hommes": "#636EFA", "Femmes": "#EF553B"})

    # Ajout ligne Total Historique
    fig.add_scatter(x=df_hist["Année"], y=df_hist["Total"], mode="lines", 
                    name="Total", line=dict(color="black", width=3))

    # --- 3. PRÉDICTIONS (Si nécessaire) ---
    if year_max > derniere_annee_reelle:
        # Période à prédire (de 2023 à year_max pour assurer la soudure)
        annees_input = [[y] for y in range(derniere_annee_reelle, year_max + 1)]
        annees_flat = [y[0] for y in annees_input]
        
        # --- A. PRÉDICTION HOMMES (Empilée) ---
        model = LinearRegression()
        model.fit(df[["Année"]], df["Hommes"]) # Entraînement
        pred_h = model.predict(annees_input)
        
        # L'astuce magique : on utilise stackgroup dans add_scatter sans importer 'go'
        fig.add_scatter(x=annees_flat, y=pred_h, mode="lines", 
                        name="Hommes (Préd)", stackgroup="prediction", # On crée un groupe 'prediction'
                        line=dict(color="#636EFA", dash="dash"), showlegend=False)

        # --- B. PRÉDICTION FEMMES (Empilée sur Hommes) ---
        model.fit(df[["Année"]], df["Femmes"])
        pred_f = model.predict(annees_input)
        
        fig.add_scatter(x=annees_flat, y=pred_f, mode="lines", 
                        name="Femmes (Préd)", stackgroup="prediction", # Même groupe = ça s'empile !
                        line=dict(color="#EF553B", dash="dash"), showlegend=False)

        # --- C. PRÉDICTION TOTAL (Ligne au dessus) ---
        model.fit(df[["Année"]], df["Total"])
        pred_t = model.predict(annees_input)
        
        fig.add_scatter(x=annees_flat, y=pred_t, mode="lines", 
                        name="Total (Préd)", 
                        line=dict(color="black", width=3, dash="dot"), showlegend=False)

    return fig.to_html(full_html=False)

###################################################################
# Récupérer la population par région et par année (item "Population par région")
def get_population_by_region(selected_region, year_min=1950, year_max=2100):
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir la population par région et par année
    query = """
        SELECT
            r.name AS region_name,
            fp.year,
            SUM(fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000) AS total_population
        FROM
            fact_population fp
        JOIN
            region r ON fp.location_code = r.location_code
        WHERE
            fp.year BETWEEN ? AND ?
    """
    parametres = [year_min, year_max]

    if selected_region and selected_region != 'Toutes':
        query += """
        AND r.name = ?
        """
        parametres.append(selected_region)
    
    query += """
        GROUP BY
            r.name, fp.year
        ORDER BY
            r.name, fp.year;
    """
        
    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    # Récupérer toutes les lignes de résultats
    results = cursor.fetchall()
    # Fermer la connexion
    conn.close()
    return results

# Génération du graphe des populations par région et année avec Plotly
def generate_region_plot(selected_region, year_min=1950, year_max=2023):
    # Récupérer les données de population par région
    data = get_population_by_region(selected_region, year_min, year_max)

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Région", "Année", "Population"])

    # Créer le graphe avec Plotly
    fig = px.line(df, x="Année", y="Population", color="Région",
                  title=f"Évolution de la population par région de {year_min} à {year_max}",
                  markers=True)    
    fig.update_layout(
        xaxis_title="Année",
        yaxis_title="Population",
        hovermode="x unified",
    )

    # Rendre le graphe en HTML
    return fig.to_html(full_html=False)

def generate_region_camembert(selected_year):
    # Récupérer les données de population par sous-région
    data = get_population_by_region('Toutes', selected_year, selected_year)

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Région", "Année", "Population"])

    #Créer le camemebert avec plotly
    fig = px.pie(
    df,
    names="Région",
    values="Population",
    title="Répartition de la population par région"
    )

    fig.update_layout(
    width=1200,
    height=750,
    )

    #Rendre le graphe en html
    return fig.to_html(full_html=False)

#Génération du graphe des prévisions de populations par région
def generate_region_prevision_plot(selected_region, year_min=1950, year_max=2100):
    
    #Récupération des données
    data = get_population_by_region(selected_region, year_min, year_max)
    df = pd.DataFrame(data, columns=["Région", "Année", "Population"])
    
    # FILTRE
    df = df[df["Année"] >= year_min]

    data_frames_list = []
    regions = df["Région"].unique()

    for region in regions:
        df_region = df[df["Région"] == region].copy()
        
        # Filtre
        df_region = df_region[df_region["Année"] <= year_max]
        
        df_region["Type"] = "Historique"
        data_frames_list.append(df_region)

        # Récupération du dernier point réel pour le raccordement
        last_real_year = df_region["Année"].max()
        # Attention : si df_region est vide ici, la ligne suivante plantera
        last_real_pop = df_region.loc[df_region["Année"] == last_real_year, "Population"].values[0]

        # --- PRÉDICTIONS ---
        if year_max > last_real_year:
            
            # Entraînement sur les données filtrées
            annees_train = [[annee] for annee in df_region["Année"]]
            population_train = df_region["Population"].tolist()
            
            model = LinearRegression()
            model.fit(annees_train, population_train)
            
            # Génération des années futures
            start_pred = int(last_real_year) + 1
            annees_futures_flat = [annee for annee in range(start_pred, year_max + 1)]
            
            if annees_futures_flat:
                annees_futures_input = [[annee] for annee in annees_futures_flat]
                population_predic = model.predict(annees_futures_input)
                
                df_pred = pd.DataFrame({
                    "Région": region,
                    "Année": annees_futures_flat,
                    "Population": population_predic,
                    "Type": "Prédiction"
                })
                
                # Raccordement
                raccord = pd.DataFrame({
                    "Région": [region],
                    "Année": [last_real_year],
                    "Population": [last_real_pop],
                    "Type": ["Prédiction"]
                })
                df_pred = pd.concat([raccord, df_pred], ignore_index=True)
                data_frames_list.append(df_pred)
    df_final = pd.concat(data_frames_list, ignore_index=True)

    # 4. Graphique
    fig = px.line(df_final, 
                  x="Année", 
                  y="Population", 
                  color="Région", 
                  line_dash="Type", 
                  title=f"Population par région ({year_min} - {year_max})",
                  markers=False)
    return fig.to_html(full_html=False)

###################################################################

#Population par sous-région
def get_population_by_subregion(selected_subregion, year_min=1950, year_max=2023):
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()
    # SQL pour obtenir la population des pays européens par année
    query = """
        SELECT
            sr.name AS sousregion,
            f.year AS annee,
            SUM("TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)") as population_totale
        FROM 
            fact_population f
        JOIN
            subregion sr ON f.location_code = sr.location_code
        WHERE
            f.year BETWEEN ? AND ?
    """
    
    parametres = [year_min, year_max]

    if selected_subregion and selected_subregion != 'Toutes':
        query += """
        AND sr.name = ?
        """
        parametres.append(selected_subregion)

    query += """
        GROUP BY
            sousregion,
            annee
        ORDER BY 
            sousregion;
    """

    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results

def generate_subregion_plot(selected_subregion, year_min=1950, year_max=2023):
    # Récupérer les données de population par sous-région
    data = get_population_by_subregion(selected_subregion, year_min, year_max)

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Sous-région", "Année", "Population"])

    # Créer le graphe avec Plotly
    fig = px.line(df, x="Année", y="Population", color="Sous-région",
                  title=f"Évolution de la population par sous-région de {year_min} à {year_max}",
                  markers=True)
    fig.update_layout(
        xaxis_title="Année",
        yaxis_title="Population",
        hovermode="x unified",
    )

    # Rendre le graphe en HTML
    return fig.to_html(full_html=False)

def generate_subregion_camembert(selected_year):
    # Récupérer les données de population par sous-région
    data = get_population_by_subregion('Toutes', selected_year, selected_year)

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Sous-région", "Année", "Population"])

    #Créer le camemebert avec plotly
    fig = px.pie(
    df,
    names="Sous-région",
    values="Population",
    title=f"Répartition de la population par sous-région en {selected_year}"
    )

    fig.update_layout(
    width=1200,
    height=750,
    )

    #Rendre le graphe en html
    return fig.to_html(full_html=False)

#Génération du graphe des populations par sous-région
def generate_subregion_prevision_plot(selected_subregion, year_min=1950, year_max=2100):
    
    #Récupération des données
    data = get_population_by_subregion(selected_subregion, year_min, year_max)
    df = pd.DataFrame(data, columns=["Sous-Région", "Année", "Population"])
    
    # FILTRE
    df = df[df["Année"] >= year_min]

    data_frames_list = []
    subregions = df["Sous-Région"].unique()

    for subregion in subregions:
        df_subregion = df[df["Sous-Région"] == subregion].copy()
        
        # Filtre
        df_subregion = df_subregion[df_subregion["Année"] <= year_max]
        
        df_subregion["Type"] = "Historique"
        data_frames_list.append(df_subregion)

        # Récupération du dernier point réel pour le raccordement
        last_real_year = df_subregion["Année"].max()
        # Attention : si df_subregion est vide ici, la ligne suivante plantera
        last_real_pop = df_subregion.loc[df_subregion["Année"] == last_real_year, "Population"].values[0]

        # --- PRÉDICTIONS ---
        if year_max > last_real_year:
            
            # Entraînement sur les données filtrées
            annees_train = [[annee] for annee in df_subregion["Année"]]
            population_train = df_subregion["Population"].tolist()
            
            model = LinearRegression()
            model.fit(annees_train, population_train)
            
            # Génération des années futures
            start_pred = int(last_real_year) + 1
            annees_futures_flat = [annee for annee in range(start_pred, year_max + 1)]
            
            if annees_futures_flat:
                annees_futures_input = [[annee] for annee in annees_futures_flat]
                population_predic = model.predict(annees_futures_input)
                
                df_pred = pd.DataFrame({
                    "Sous-Région": subregion,
                    "Année": annees_futures_flat,
                    "Population": population_predic,
                    "Type": "Prédiction"
                })
                
                # Raccordement
                raccord = pd.DataFrame({
                    "Sous-Région": [subregion],
                    "Année": [last_real_year],
                    "Population": [last_real_pop],
                    "Type": ["Prédiction"]
                })
                df_pred = pd.concat([raccord, df_pred], ignore_index=True)
                data_frames_list.append(df_pred)
    df_final = pd.concat(data_frames_list, ignore_index=True)

    # 4. Graphique
    fig = px.line(df_final, 
                  x="Année", 
                  y="Population", 
                  color="Sous-Région", 
                  line_dash="Type", 
                  title=f"Population par sous-région ({year_min} - {year_max})",
                  markers=False)
    return fig.to_html(full_html=False)

###################################################################
# Récupérer le top 10 des pays les plus peuplés en 2023 (item "Top 10 des pays par année")
def get_top_10_countries(selected_year):
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir le top 10 des pays les plus peuplés en 2023
    query = """
        SELECT
            year,
            country_name,
            subregion_name,
            region_name,
            continent_name,
            population
        FROM (
            SELECT
                fp.year,
                c.name AS country_name,
                sr.name AS subregion_name,
                r.name AS region_name,
                ct.name AS continent_name,
                fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 AS population,
                ROW_NUMBER() OVER (
                    PARTITION BY fp.year
                    ORDER BY fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 DESC
                ) AS rn
            FROM fact_population fp
            JOIN country c ON fp.location_code = c.location_code
            JOIN subregion sr ON c.parent_code = sr.location_code
            JOIN region r ON sr.parent_code = r.location_code
            JOIN continent ct ON r.parent_code = ct.location_code
        )
        WHERE rn <= 10
    """

    parametres = []

    if selected_year != 'Toutes les années':
        query += """
        AND year = ?
        """
        parametres.append(selected_year)
    
    query += """
        ORDER BY year, population DESC;
    """

    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    # Récupérer toutes les lignes de résultats
    results = cursor.fetchall()
    # Fermer la connexion
    conn.close()
    return results

# Récupérer le top 10 des pays les plus peuplés en 2023 (item "Top 10 des pays par année")
def get_top_10_countries2():
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir le top 10 des pays les plus peuplés en 2023
    query = """
        SELECT
            year,
            country_name,
            subregion_name,
            region_name,
            continent_name,
            population
        FROM (
            SELECT
                fp.year,
                c.name AS country_name,
                sr.name AS subregion_name,
                r.name AS region_name,
                ct.name AS continent_name,
                fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 AS population,
                ROW_NUMBER() OVER (
                    PARTITION BY fp.year
                    ORDER BY fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 DESC
                ) AS rn
            FROM fact_population fp
            JOIN country c ON fp.location_code = c.location_code
            JOIN subregion sr ON c.parent_code = sr.location_code
            JOIN region r ON sr.parent_code = r.location_code
            JOIN continent ct ON r.parent_code = ct.location_code
        )
        WHERE rn <= 10
        ORDER BY year, population DESC;
    """

    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query)
    # Récupérer toutes les lignes de résultats
    results = cursor.fetchall()
    # Fermer la connexion
    conn.close()
    return results

# Génération du graphe en barres du top 10 des pays les plus peuplés en 2023 avec Plotly
def generate_top_10_bar_plot():
    # Récupérer les données du top 10 des pays les plus peuplés en 2023
    data = get_top_10_countries2()

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=[ "Année", "Pays", "Sous-région", "Région", "Continent", "Population"])

    # Créer le graphe en barres avec Plotly
    fig = px.bar(
        df,
        x="Pays",
        y="Population",
        labels={"Population": "Population", "Pays": "Pays"},
        color_discrete_sequence=["#F3B94E"],
        animation_frame="Année",
        title="Top 10 des pays les plus peuplés suivant l'année",
    )
    ymax = 1.2*df["Population"].max()
    fig.update_layout(
        xaxis_title="Pays",
        yaxis_title="Population",
        xaxis={
            'categoryorder': 'total descending',
            'tickangle': 10   # noms horizontaux
        },
        yaxis=dict(range=[0, ymax]) # Axe fixe du bas à 0 et du haut au max global
    )

    # Rendre le graphe en HTML
    return fig.to_html(full_html=False)

###################################################################
# Population et densité par pays d'Europe et par année (item "Démographie européenne")
def get_europe_population_by_year(selected_country, year_min=1950, year_max=2023):
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir la population des pays européens par année
    query = """
    SELECT
        fp.year,
        c.name AS country_name,
        fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 AS population,
        fp."POPULATION DENSITY. AS OF 1 JULY (PERSONS PER SQUARE KM)" AS population_density
    FROM
        fact_population fp
    JOIN
        country c ON fp.location_code = c.location_code
    JOIN
        subregion s ON c.parent_code = s.location_code
    JOIN
        region r ON s.parent_code = r.location_code
    WHERE
        r.name = 'Europe'
        AND fp.year BETWEEN ? AND ?
    """

    parametres = [year_min, year_max]

    if selected_country and selected_country != 'Tous':
        query += """
        AND c.name = ?
        """
        parametres.append(selected_country)

    query += """
    ORDER BY
        c.name, fp.year;
    """

    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results

# Population et densité par pays d'Europe et par année (item "Démographie européenne")
def get_europe_population_by_year2():
    # Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor()

    # SQL pour obtenir la population des pays européens par année
    query = """
    SELECT
        fp.year,
        c.name AS country_name,
        fp."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)" * 1000 AS population,
        fp."POPULATION DENSITY. AS OF 1 JULY (PERSONS PER SQUARE KM)" AS population_density
    FROM
        fact_population fp
    JOIN
        country c ON fp.location_code = c.location_code
    JOIN
        subregion s ON c.parent_code = s.location_code
    JOIN
        region r ON s.parent_code = r.location_code
    WHERE
        r.name = 'Europe'
    ORDER BY
        c.name, fp.year;
    """

    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query)
    results = cursor.fetchall()
    conn.close()
    return results

# Génération de la carte de la densité de population des pays d'Europe en 2023 avec Folium
def generate_europe_dens_map(selected_year=2023):
    # Récupérer les données de population des pays d'Europe par année
    data = get_europe_population_by_year2()

    # Créer un DataFrame Pandas avec les données
    df = pd.DataFrame(data, columns=["Année", "Pays", "Population", "Densité"])


    # Choisir une année (changement pour le filtre des années pour la carte)
    df_latest = df[df["Année"] == int(selected_year)] # Filtrer pour l'année sélectionnée

    # on supprime les pays suivants car ils faussent la carte (densité trop élevée pour leur petite surface)
    df_latest = df_latest[df_latest["Pays"] != "Monaco"]
    df_latest = df_latest[df_latest["Pays"] != "Gibraltar"]    
    df_latest = df_latest[df_latest["Pays"] != "Holy See"]
    df_latest = df_latest[df_latest["Pays"] != "Malta"]
    df_latest = df_latest[df_latest["Pays"] != "San Marino"]
    df_latest = df_latest[df_latest["Pays"] != "Guernsey"]
    df_latest = df_latest[df_latest["Pays"] != "Jersey"]

    # Charger le GeoJSON des pays du monde entier (frontières avec une précision variable)
    geojson_url = config.GEOJSON_10M # Choix de la résolution 10M pour un bon compromis
    with open(geojson_url, 'r', encoding='utf-8') as f:
        geojson_data = json.load(f)

    # Liste des pays concernés (Europe)
    europe_countries = df_latest["Pays"].unique().tolist()

    # Injecter la densité dans les propriétés du GeoJSON
    dens_dict = df_latest.set_index("Pays")["Densité"].to_dict()

    # Filtrer les features du GeoJSON pour ne garder que les pays européens
    filtered_features = []
    for feature in geojson_data["features"]:
        country_name = feature["properties"].get("NAME_ENGL")
        if country_name in europe_countries:
            feature["properties"]["DENSITÉ"] = float(dens_dict[country_name])
            filtered_features.append(feature)

    geojson_data["features"] = filtered_features

    # Construire la carte
    m = folium.Map(
        location=[60, 74],
        zoom_start=3,
        width="100%",
        height="450px"
    )

    # Carte choroplèthe pour la densité 2023
    folium.Choropleth(
        geo_data=geojson_data,
        name="Densité de population",
        data=df_latest,
        columns=["Pays", "Densité"],
        key_on="feature.properties.NAME_ENGL",
        fill_color="YlGnBu",                       # Palette de couleurs, jaune à bleu
        # échelle logarithmique pour mieux visualiser les différences de densité
        bins=[0, 50, 100, 200, 400, 1000],
        fill_opacity=0.6,
        line_opacity=0.4,
        nan_fill_color="white",
        legend_name=f"Densité de population en {selected_year} (hab/km²)",
    ).add_to(m)

    # ---Contours + Tooltip avec population---
    folium.GeoJson(
        geojson_data,                                # Données GeoJSON, filtrées pour l'Europe
        name="Limites des pays européens",           # Nom de la couche
        style_function=lambda x: {'weight': 1,       # Épaisseur des contours
                                  'color': 'black',  # Couleur des contours
                                  'fillOpacity': 0}, # Opacité de remplissage
        tooltip=folium.GeoJsonTooltip(               # Tooltip avec nom du pays et population
            fields=["NAME_ENGL", "DENSITÉ"],      # Champs à afficher dans le tooltip
            aliases=["Pays :", f"Densité en {selected_year} (hab/km²) :"], # Alias pour les champs
            localize=True, 
            labels=True
        )
    ).add_to(m) # Ajouter à la carte

    # Ajout d'un titre superposé à la carte en haut à gauche
    title_html = f'''
            <div style="position: fixed;
                        top: 10px; left: 50px; width: auto; height: auto;
                        z-index:9999;
                        font-size:16px;
                        background-color: #f8eaca77;
                        padding: 5px;
                        border-radius: 5px;
                        border: 1px solid grey;
                        box-shadow: 3px 3px 5px rgba(0,0,0,0.4);">
                Densité de population des pays d'Europe en {selected_year}
            </div>
             '''
    m.get_root().html.add_child(folium.Element(title_html))


    # Rendre la carte en HTML
    return m._repr_html_()

###################################################################
# Récupérer les informations sur le projet (item "À propos")
def get_about_data():
    # Informations sur le projet sous forme de liste de listes
    # Une liste interne par information (clé, valeur)
    about = [
        ["Projet", "Cette application visualise l'évolution de la population mondiale de 1950 à 2023 et propose des prévisions jusqu'en 2100 par régression linéaire. Elle combine graphiques interactifs, cartes et indicateurs de santé (mortalité, espérance de vie) pour analyser les dynamiques démographiques. L'interface est optimisée avec des barres de défilement pour faciliter l'exploration fluide des données."],
        ["Source(s) des données", "Base de données World Population Prospects 2024 de l'ONU"],
        ["Lien(s) vers les données", "<a href='https://population.un.org/wpp/downloads?folder=Standard' target='_blank'>https://population.un.org/wpp/downloads?folder=Standard</a>"],
        ["Auteur(s) du projet", "ROJ Adrien, ZHOU David, BOUSSAIDI Malik, NGUYEN Minh-Tam, BOUAFIA Sabiledine"],
        ["Institution", "IUT de Créteil-Vitry, département Informatique"],
        ["Formation", "BUT Informatique - 1ère année - Semestre 1"],
        ["Année", "2025-2026"],
        ["Description", "Cette application permet de visualiser les données de population mondiale par année, par région, de consulter le top 10 des pays les plus peuplés, ou d'explorer la démographie européenne."],
        ["Fonctionnalités", "Analyse dynamique via tableaux, graphiques et cartes interactives. Inclut le suivi d'indicateurs clés (mortalité, espérance de vie) et un module de prévisions démographiques jusqu'en 2100."],
        ["Technologies utilisées", "<a class=\"site\" href='https://www.python.org/' target='_blank'>Python</a>, \
                                    <a class=\"site\" href='https://flask.palletsprojects.com/' target='_blank'>Flask</a>, \
                                    <a class=\"site\" href='https://www.sqlite.org/index.html' target='_blank'>SQLite</a>, \
                                    <a class=\"site\" href='https://plotly.com/' target='_blank'>Plotly</a>, \
                                    <a class=\"site\" href='https://pandas.pydata.org/' target='_blank'>Pandas</a>, \
                                    <a class=\"site\" href='https://datatables.net/' target='_blank'>DataTables</a>, \
                                    <a class=\"site\" href='https://python-visualization.github.io/folium/' target='_blank'>Folium</a>. "],
    ]

    # Renvoyer les informations
    return about

###################################################################
# Fonctions pour les filtres de régions de sous-régions et pays

def get_unique_regions():
    conn = get_db_connection()
    cursor = conn.cursor()
    query = """
    SELECT name 
    FROM region
    ORDER BY name;
    """
    cursor.execute(query)
    regions = [row[0] for row in cursor.fetchall()]
    conn.close()   
    return regions

def get_countries_by_region(region_name):
    conn= get_db_connection()
    cursor = conn.cursor()
    if region_name and region_name != 'Toutes':
        query = """
        SELECT c.name
        FROM country c
        JOIN subregion sr ON c.parent_code = sr.location_code
        JOIN region r ON sr.parent_code = r.location_code
        WHERE r.name = ?
        ORDER BY c.name;
        """
        cursor.execute(query, (region_name,))
    else:
        query = """
        SELECT name
        FROM country
        ORDER BY name;
        """
        cursor.execute(query)
    countries = [row[0] for row in cursor.fetchall()]
    conn.close()
    return countries

def get_unique_subregions():
    conn = get_db_connection()
    cursor = conn.cursor()
    query = """
    SELECT name 
    FROM subregion
    ORDER BY name;
    """
    cursor.execute(query)
    subregions = [row[0] for row in cursor.fetchall()]
    conn.close()   
    return subregions

def get_unique_countries():
    conn = get_db_connection()
    cursor = conn.cursor()
    query = """
    SELECT name 
    FROM country
    ORDER BY name;
    """
    cursor.execute(query)
    countries = [row[0] for row in cursor.fetchall()]
    conn.close()   
    return countries

###################################################################
#Espérance de vie par pays et par année
def get_country_esperance_by_year(selected_country, year_min=1950, year_max=2023):

    #Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor() 

    #SQL pour obtenir la mortalité par pays et par année en calculer avec le formule : (mortalité totale)/(population totale)*1000
    query = """
        SELECT 
            c.name as pays,
            ROUND(f."LIFE EXPECTANCY AT BIRTH. BOTH SEXES (YEARS)",1) as Esperance_de_vie,
            f.year as annee
        FROM
            fact_population f
        JOIN 
            country c ON c.location_code = f.location_code
        WHERE
            f.year BETWEEN ? AND ?
    """
    parametres = [year_min, year_max]

    if selected_country and selected_country != 'Tous':
        query += """
        AND c.name = ?
        """
        parametres.append(selected_country)

    query += """
        GROUP BY 
            pays,
            annee
        ORDER BY
            annee;
    """
    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results

################################################################### 
#Variation démographique par pays et par année
def get_country_change_by_year(selected_country, year_min=1950, year_max=2023):
    #Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor() 

    #SQL pour obtenir la mortalité par pays et par année en calculer avec le formule : (mortalité totale)/(population totale)*1000
    query = """
        SELECT 
            c.name as pays,
            ROUND(f."POPULATION CHANGE (THOUSANDS)",3)as variation_demographique,
            f.year as annee
        FROM
            fact_population f
        JOIN
            country c ON f.location_code = c.location_code
        WHERE
            f.year BETWEEN ? AND ?
    """
    parametres = [year_min, year_max]
    if selected_country and selected_country != 'Tous':
        query += """
        AND c.name = ?
        """
        parametres.append(selected_country)

    query += """
        GROUP BY
            pays,
            annee
        ORDER BY 
            annee;
    """
    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results

###################################################################
#Taux de croissance par pays et par année
def get_country_growth_by_year(selected_country, year_min=1950, year_max=2023):
    #Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor() 

    #SQL pour obtenir la mortalité par pays et par année en calculer avec le formule : (mortalité totale)/(population totale)*1000
    query = """
        SELECT 
            c.name as pays,
            ROUND(f."POPULATION GROWTH RATE (PERCENTAGE)",2)as taux_de_croissance,
            f.year as annee
        FROM
            fact_population f
        JOIN
            country c ON f.location_code = c.location_code
        WHERE
            f.year BETWEEN ? AND ?
    """

    parametres = [year_min, year_max]

    if selected_country and selected_country != 'Tous':
        query += """
        AND c.name = ?
        """

        parametres.append(selected_country)

    query += """
        GROUP BY
            pays,
            annee
        ORDER BY 
            annee;
    """
    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results

###################################################################
#Mortalité par pays et par année
def get_country_mortalite_by_year(selected_country=None, year_min=1950, year_max=2023):
    #Connection à la base de données
    conn = get_db_connection()
    cursor = conn.cursor() 

    #SQL pour obtenir la mortalité par pays et par année en calculer avec le formule : (mortalité totale)/(population totale)*1000
    query = """
        SELECT 
            c.name as pays,
            ROUND(SUM(f."TOTAL DEATHS (THOUSANDS)")/SUM(f."TOTAL POPULATION. AS OF 1 JULY (THOUSANDS)")*1000,0) as Mortalite_par_1000,
            f.year as annee
        FROM
            fact_population f
        JOIN
            country c ON f.location_code = c.location_code
        WHERE
            f.year BETWEEN ? AND ?
    """

    parametres = [year_min, year_max]

    if selected_country and selected_country != 'Tous':
        query += """
        AND c.name = ?
        """
        parametres.append(selected_country)

    query += """
        GROUP BY
            pays,
            annee
        ORDER BY 
            annee
    """
    # Exécuter la requête, récupérer et renvoyer les résultats
    cursor.execute(query, parametres)
    results = cursor.fetchall()
    conn.close()
    return results