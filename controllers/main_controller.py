# controllers/main_controller.py

# importer les modules nécessaires
from flask import Blueprint, render_template, request # pour gérer les routes et les requêtes
from models import data_utils as du                   # pour accéder aux fonctions de manipulation des données

# Créer un Blueprint pour regrouper les routes
# Le Blueprint 'main' gère la route principale de l'application
# Le Blueprint sera enregistré dans l'application principale dans app.py
main = Blueprint('main', __name__)

# Route principale pour afficher les données
## Il n'y a qu'une seule route qui gère toutes les vues en fonction des paramètres d'URL 'query' et 'view'
## 'query' peut être 'world', 'region', 'top10', 'europe', ou 'about'
## 'view' peut être 'table', 'graph' ou 'map' suivant le type de 'query'
## Par défaut, 'query' est 'world' et 'view' est 'table'
## Exemple d'URL : /?query=region&view=graph
## Cela affichera la population par région sous forme de graphe
## Exemple d'URL : /?query=top10&view=table
## Cela affichera le top 10 des pays les plus peuplés en 2023 sous forme d'un tableau
@main.route('/')
def index():
    # Récupérer les paramètres d'URL
    query_type = request.args.get('query', 'world') # Par défaut : population mondiale
    view_type = request.args.get('view', 'table')  # Par défaut : tableau

    # Paramètres pour filtrer avec les régions et pays
    selected_subregion = request.args.get('sousregion', 'Toutes')
    selected_region = request.args.get('region', 'Toutes')
    selected_country = request.args.get('country', 'Tous')

    all_subregions = du.get_unique_subregions()
    all_regions = du.get_unique_regions()
    all_countries = du.get_countries_by_region(selected_region)
    all_europe = du.get_countries_by_region('Europe')

    # Nouveaux paramètres pour les années (avec valeurs par défaut)
    y_min = request.args.get('year_min', 1950, type=int)
    y_max = request.args.get('year_max', 2023, type=int)
    y_maxpre = request.args.get('year_maxpre', 2100, type=int)
    selected_year = request.args.get('year', 2023, type=int)

    # Récupérer les données selon le type de requête
    # Génération des titres et en-têtes des colonnes du tableau selon le type de requête

    #Mortalité par pays et par année
    if query_type == 'mortalite':
        data = du.get_country_mortalite_by_year(selected_country, y_min, y_max)
        title = "Mortalité par pays et par année"
        headers = ["Pays","Mortalité (‰)", "Année"]

    #Variation démographique par pays et par année
    elif query_type == 'variation':
        data = du.get_country_change_by_year(selected_country, y_min, y_max)
        title = "Variation démographique par pays et par année"
        headers = ["Pays","Variaion démographique (milliers)","Année"]

    #Taux de croissance par pays et par année
    elif query_type == 'croissance':
        data = du.get_country_growth_by_year(selected_country, y_min, y_max )
        title = "Taux de croissance par pays et par année"
        headers = ["Pays", "Taux de croissance (%)", "Année"]

    #Espérance de vie par pays et par année
    elif query_type == 'esperance':
        data = du.get_country_esperance_by_year(selected_country, y_min, y_max)
        title = "Espérance de vie par pays et par année"
        headers = ["Pays","Esperance de vie (ans)","Année"]

    #Populatiopn par sous-région
    elif query_type == 'sousregion':
        data = du.get_population_by_subregion(selected_subregion, y_min, y_max)
        title = "Population par sous-région"
        headers = ["Sous-région", "Année","Population"] 

    # Population mondiale par année
    elif query_type == 'world': 
        data = du.get_world_population_by_year(y_min, y_max)
        title = "Population mondiale par année"
        headers = ["Année", "Hommes", "Femmes", "Total"]

    # Population par région et par année
    elif query_type == 'region': 
        data = du.get_population_by_region(selected_region, y_min, y_max)
        title = "Population par région et par année"
        headers = ["Région", "Année", "Population"]

    # Top 10 des pays les plus peuplés par année
    elif query_type == 'top10': 
        selected_year = request.args.get('year', 'Toutes les années')
        data = du.get_top_10_countries(selected_year)
        title = "Top 10 des pays les plus peuplés par année"
        headers = ["Année", "Pays", "Sous-région", "Région", "Continent", "Population"]

    # Population européenne
    elif query_type == 'europe':
        data = du.get_europe_population_by_year(selected_country, y_min, y_max,)
        title = "Population des pays d'Europe par année"
        headers = ["Année", "Pays", "Population", "Densité (hab/km²)"]

    # Page "A propos"
    elif query_type == 'about':
        data = du.get_about_data()
        title = "Informations sur le projet"
        headers = []
    
    else: # Type de requête inconnu
        data = []
        title = "Aucune donnée"
        headers = []

    # Génération des représentations selon le type de requête et le type de vue (graphique, carte)
    plot_html = None

    # graphe de la population mondiale par année
    if query_type == 'world' and view_type == 'graph': 
        plot_html = du.generate_population_plot(y_min, y_max)

    elif query_type == 'world' and view_type == 'graphpre': 
        plot_html = du.generate_population_prevision_plot(y_min, y_maxpre)

    # graphe de la population par région et par année
    elif query_type == 'region' and view_type == 'graph': 
        plot_html = du.generate_region_plot(selected_region, y_min, y_max)  

    elif query_type == 'region' and view_type == 'graphpre': 
        plot_html = du.generate_region_prevision_plot(selected_region, y_min, y_maxpre)    

    # graphe camembert de la population par région
    elif query_type == 'region' and view_type == 'camembert':
       selected_year = request.args.get('year', 2023, type=int)
       plot_html = du.generate_region_camembert(selected_year)

    # graphe du top 10 des pays les plus peuplés
    elif query_type == 'top10' and view_type == 'histogramme': 
        plot_html = du.generate_top_10_bar_plot()

    # Carte choroplèthe de la densité de population des pays européens en 2023
    elif query_type == 'europe' and view_type == 'dens_map':
        plot_html = du.generate_europe_dens_map(selected_year)
    # Graphe de la population par sous-région
    elif query_type == 'sousregion' and view_type == 'graph': 
        plot_html = du.generate_subregion_plot(selected_subregion, y_min, y_max)

    elif query_type == 'sousregion' and view_type == 'graphpre': 
        plot_html = du.generate_subregion_prevision_plot(selected_subregion, y_min, y_maxpre)

    # Graphe camembert de la population par sous-région
    elif query_type == 'sousregion' and view_type == 'camembert':
       selected_year = request.args.get('year', 2023, type=int)
       plot_html = du.generate_subregion_camembert(selected_year)

    # Rendre le template avec les données, le titre, les en-têtes, le type de requête, le type de vue et le graphe (si applicable)
    return render_template(
        'index.html',
        data=data,
        title=title,
        headers=headers,
        query_type=query_type,
        view_type=view_type,
        year_min=y_min,
        year_max=y_max,
        year_maxpre=y_maxpre,
        plot_html=plot_html,
        all_regions=all_regions,
        all_subregions=all_subregions,
        all_countries=all_countries,
        all_europe=all_europe,
        selected_region=selected_region,
        selected_subregion=selected_subregion,
        selected_year=selected_year,
        selected_country=selected_country
    )
