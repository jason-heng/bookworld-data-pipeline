"""
Pipeline de données BookWorld

Ce script :
  1. récupère les données (CSV, base SQLite, site web, API de taux de change)
  2. nettoie les ventes et retire les noms/prénoms des clients (RGPD)
  3. calcule le chiffre d'affaires de chaque vente
  4. regroupe les ventes par pays
  5. enregistre le tout dans une nouvelle base : data/bookworld_final.db

Pour le lancer :  python pipeline.py
"""

import sqlite3
import sys

import pandas as pd
import requests
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------------
# Paramètres
# ---------------------------------------------------------------------------
FICHIER_VENTES = "data/sales_raw.csv"
BASE_REFERENCE = "data/bookworld_reference.db"
BASE_FINALE = "data/bookworld_final.db"
FICHIER_SCHEMA = "schema_final.sql"

URL_SITE = "https://books.toscrape.com/"
URL_API_CHANGE = "https://api.frankfurter.dev/v1/latest?base=GBP&symbols=EUR"

# Taux utilisé si l'API de change ne répond pas
TAUX_DE_SECOURS = 1.17


# ---------------------------------------------------------------------------
# ÉTAPE 1 : récupérer les données
# ---------------------------------------------------------------------------
def lire_ventes():
    """Lit le fichier CSV des ventes."""
    ventes = pd.read_csv(FICHIER_VENTES)
    print(f"Ventes lues : {len(ventes)} lignes")
    return ventes


def lire_referentiels():
    """Lit les tables pays et canaux de vente dans la base SQLite."""
    connexion = sqlite3.connect(BASE_REFERENCE)

    # Requête d'enrichissement : on récupère tous les pays (même inactifs)
    pays = pd.read_sql("""
        SELECT country_code, country_name, currency_code, vat_rate, region, is_active
        FROM countries
    """, connexion)

    # Requête d'enrichissement : tous les canaux (même inactifs), pour la même raison que les pays :
    # une vente passée par un canal aujourd'hui fermé reste une vraie vente
    canaux = pd.read_sql("""
        SELECT channel_code, channel_name, channel_group, acquisition_cost_gbp
        FROM channels
    """, connexion)

    # Requête avec filtre : la liste des canaux inactifs, utilisée pour un contrôle qualité
    canaux_inactifs = pd.read_sql("""
        SELECT channel_code
        FROM channels
        WHERE is_active = 0
    """, connexion)["channel_code"].tolist()

    connexion.close()
    print(f"Référentiels lus : {len(pays)} pays, {len(canaux)} canaux (inactifs : {canaux_inactifs})")
    return pays, canaux, canaux_inactifs


def scraper_catalogue():
    """Récupère le titre et le prix des livres de la 1re page du site."""
    reponse = requests.get(URL_SITE, timeout=15)
    reponse.raise_for_status()  # arrête le script si la page ne répond pas

    page = BeautifulSoup(reponse.content, "html.parser")

    livres = []
    for bloc in page.find_all("article", class_="product_pod"):
        lien = bloc.find("h3").find("a")
        prix = bloc.find("p", class_="price_color").text   # exemple : "£51.77"

        livres.append({
            "title": lien["title"],                          # titre complet (le texte affiché est coupé)
            "price_gbp": float(prix.replace("£", "")),
            "product_url": URL_SITE + lien["href"],
        })

    print(f"Livres scrapés : {len(livres)}")
    return pd.DataFrame(livres)


def recuperer_taux_de_change():
    """Récupère le taux livre sterling -> euro. Utilise un taux de secours en cas d'erreur."""
    try:
        reponse = requests.get(URL_API_CHANGE, timeout=15)
        reponse.raise_for_status()
        donnees = reponse.json()
        taux = donnees["rates"]["EUR"]
        date_taux = donnees["date"]
        source = "frankfurter"
        print(f"Taux de change : 1 GBP = {taux} EUR (date : {date_taux})")
    except Exception as erreur:
        taux = TAUX_DE_SECOURS
        date_taux = pd.Timestamp.today().strftime("%Y-%m-%d")
        source = "secours"
        print(f"ATTENTION : API de change indisponible ({erreur}). Taux de secours utilisé : {taux}")

    return {
        "rate_date": date_taux,
        "base_currency": "GBP",
        "target_currency": "EUR",
        "rate": taux,
        "source": source,
    }


# ---------------------------------------------------------------------------
# ÉTAPE 2 : nettoyer les ventes
# ---------------------------------------------------------------------------
def nettoyer_ventes(ventes):
    """Nettoie les ventes. Les données actuelles sont propres, mais on vérifie quand même."""
    nb_depart = len(ventes)

    # RGPD : on supprime les noms et prénoms, inutiles pour calculer les ventes par pays
    ventes = ventes.drop(columns=["customer_first_name", "customer_last_name"])

    # Enlever les espaces et mettre les codes en majuscules (ex : " fr" -> "FR")
    for colonne in ["order_id", "book_id", "country_code", "channel_code"]:
        ventes[colonne] = ventes[colonne].astype(str).str.strip().str.upper()

    # Supprimer les commandes en double
    ventes = ventes.drop_duplicates(subset="order_id")

    # Supprimer les lignes avec une valeur manquante
    ventes = ventes.dropna()

    # Garder seulement les quantités positives et les remises entre 0 et 1
    ventes = ventes[ventes["quantity"] > 0]
    ventes = ventes[(ventes["discount_rate"] >= 0) & (ventes["discount_rate"] <= 1)]

    print(f"Ventes après nettoyage : {len(ventes)} / {nb_depart} lignes conservées")
    return ventes


def completer_pays(pays):
    """Ajoute les Pays-Bas, présents dans les ventes mais absents du référentiel."""
    pays["source"] = "reference_db"

    pays_bas = {
        "country_code": "NL",
        "country_name": "Netherlands",
        "currency_code": "EUR",
        "vat_rate": 21.0,
        "region": "Europe",
        "is_active": 1,
        "source": "ajout_pipeline",   # pour savoir que cette ligne a été ajoutée par nous
    }
    pays = pd.concat([pays, pd.DataFrame([pays_bas])], ignore_index=True)

    print("Pays-Bas (NL) ajouté au référentiel des pays")
    return pays


def verifier_canaux(ventes, canaux_inactifs):
    """Signale les ventes passées par un canal inactif. Elles sont conservées, comme pour les pays inactifs."""
    ventes_concernees = ventes[ventes["channel_code"].isin(canaux_inactifs)]

    if len(ventes_concernees) > 0:
        print(f"ATTENTION : {len(ventes_concernees)} vente(s) via un canal inactif "
              f"{sorted(ventes_concernees['channel_code'].unique())} (conservées)")
    else:
        print(f"Contrôle canaux : aucune vente via un canal inactif {canaux_inactifs}")


# ---------------------------------------------------------------------------
# ÉTAPE 3 : enrichir les ventes et calculer le chiffre d'affaires
# ---------------------------------------------------------------------------
def creer_table_livres(ventes, catalogue):
    """Associe chaque book_id des ventes à son prix scrapé, grâce au titre du livre."""
    livres = ventes[["book_id", "book_name"]].drop_duplicates()
    livres = livres.merge(catalogue, left_on="book_name", right_on="title")

    print(f"Livres associés à un prix : {len(livres)}")
    return livres[["book_id", "title", "price_gbp", "product_url"]]


def calculer_chiffre_affaires(ventes, livres, taux):
    """Ajoute le prix unitaire et calcule le chiffre d'affaires en livres et en euros."""
    # Contrôle : les ventes dont le livre n'a pas été trouvé sur le site n'ont pas de prix.
    # La jointure ci-dessous les retire : on les signale pour qu'elles ne disparaissent pas en silence.
    sans_prix = ventes[~ventes["book_id"].isin(livres["book_id"])]
    if len(sans_prix) > 0:
        print(f"ATTENTION : {len(sans_prix)} vente(s) retirée(s), livre absent du site (donc sans prix) : "
              f"{sorted(sans_prix['book_id'].unique())}")

    ventes = ventes.merge(livres[["book_id", "price_gbp"]], on="book_id")
    ventes = ventes.rename(columns={"price_gbp": "unit_price_gbp"})

    # Chiffre d'affaires = quantité x prix x (1 - remise)
    ventes["revenue_gbp"] = ventes["quantity"] * ventes["unit_price_gbp"] * (1 - ventes["discount_rate"])
    ventes["revenue_gbp"] = ventes["revenue_gbp"].round(2)
    ventes["revenue_eur"] = (ventes["revenue_gbp"] * taux).round(2)

    # On garde seulement les colonnes prévues dans la base finale
    return ventes[["order_id", "order_date", "book_id", "country_code", "channel_code",
                   "quantity", "discount_rate", "unit_price_gbp", "revenue_gbp", "revenue_eur"]]


# ---------------------------------------------------------------------------
# ÉTAPE 4 : regrouper les ventes par pays
# ---------------------------------------------------------------------------
def ventes_par_pays(ventes, pays):
    """Calcule le nombre de commandes, la quantité et le chiffre d'affaires par pays."""
    resultat = ventes.groupby("country_code").agg(
        total_orders=("order_id", "count"),
        total_quantity=("quantity", "sum"),
        total_revenue_gbp=("revenue_gbp", "sum"),
        total_revenue_eur=("revenue_eur", "sum"),
    ).reset_index()

    # Ajouter le nom du pays
    resultat = resultat.merge(pays[["country_code", "country_name"]], on="country_code")

    resultat["total_revenue_gbp"] = resultat["total_revenue_gbp"].round(2)
    resultat["total_revenue_eur"] = resultat["total_revenue_eur"].round(2)
    resultat = resultat.sort_values("total_revenue_eur", ascending=False)

    return resultat[["country_code", "country_name", "total_orders", "total_quantity",
                     "total_revenue_gbp", "total_revenue_eur"]]


# ---------------------------------------------------------------------------
# ÉTAPE 5 : enregistrer dans la base finale
# ---------------------------------------------------------------------------
def enregistrer_base_finale(pays, canaux, livres, taux_change, ventes, resultat):
    """Crée les tables avec schema_final.sql puis les remplit."""
    connexion = sqlite3.connect(BASE_FINALE)

    # Création des tables (le script supprime d'abord les anciennes)
    with open(FICHIER_SCHEMA, encoding="utf-8") as fichier:
        connexion.executescript(fichier.read())

    # Remplissage des tables
    pays.to_sql("countries", connexion, if_exists="append", index=False)
    canaux.to_sql("channels", connexion, if_exists="append", index=False)
    livres.to_sql("books", connexion, if_exists="append", index=False)
    pd.DataFrame([taux_change]).to_sql("exchange_rates", connexion, if_exists="append", index=False)
    ventes.to_sql("sales", connexion, if_exists="append", index=False)
    resultat.to_sql("sales_by_country", connexion, if_exists="append", index=False)

    connexion.close()
    print(f"Base finale enregistrée : {BASE_FINALE}")


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------
def main():
    print("--- 1. Récupération des données ---")
    ventes = lire_ventes()
    nb_ventes_lues = len(ventes)   # retenu dès le départ, pour le contrôle final
    pays, canaux, canaux_inactifs = lire_referentiels()
    catalogue = scraper_catalogue()
    taux_change = recuperer_taux_de_change()

    print("\n--- 2. Nettoyage ---")
    ventes = nettoyer_ventes(ventes)
    pays = completer_pays(pays)
    verifier_canaux(ventes, canaux_inactifs)

    print("\n--- 3. Calcul du chiffre d'affaires ---")
    livres = creer_table_livres(ventes, catalogue)
    ventes = calculer_chiffre_affaires(ventes, livres, taux_change["rate"])

    print("\n--- 4. Regroupement par pays ---")
    resultat = ventes_par_pays(ventes, pays)
    print(resultat.to_string(index=False))

    # Vérification : on compare au nombre de ventes du fichier de départ,
    # AVANT nettoyage et jointures, sinon une vente perdue en route ne serait pas détectée
    total = resultat["total_orders"].sum()
    if total == nb_ventes_lues:
        print(f"\nContrôle : {total} ventes agrégées sur {nb_ventes_lues} lues, aucune vente perdue")
    else:
        print(f"\nATTENTION : {total} ventes agrégées sur {nb_ventes_lues} lues, "
              f"{nb_ventes_lues - total} vente(s) perdue(s) (voir les messages ci-dessus)")

    print("\n--- 5. Enregistrement ---")
    enregistrer_base_finale(pays, canaux, livres, taux_change, ventes, resultat)


if __name__ == "__main__":
    try:
        main()
    # En cas d'erreur, on quitte avec le code 1 (= échec) : un outil de planification
    # comme cron ou Airflow peut ainsi détecter que le pipeline n'a pas fonctionné
    except FileNotFoundError as erreur:
        print(f"ERREUR : fichier introuvable -> {erreur}")
        sys.exit(1)
    except requests.RequestException as erreur:
        print(f"ERREUR : le site ou l'API ne répond pas -> {erreur}")
        sys.exit(1)
    except Exception as erreur:
        print(f"ERREUR : le pipeline s'est arrêté -> {erreur}")
        sys.exit(1)
