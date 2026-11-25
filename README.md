# BookWorld — Pipeline de données

Projet de certification RNCP (Databird).

BookWorld est une librairie en ligne fictive dont les données sont dispersées entre plusieurs sources.
Ce projet construit un pipeline qui :

1. **collecte** les données depuis 4 sources : un fichier CSV de ventes, une base SQLite de référentiels,
   le site [books.toscrape.com](https://books.toscrape.com/) (scraping) et l'API de taux de change
   [Frankfurter](https://frankfurter.dev/) ;
2. **nettoie** les ventes et supprime les données personnelles (RGPD) ;
3. **calcule** le chiffre d'affaires par vente, en livres sterling et en euros ;
4. **agrège** les ventes par pays ;
5. **enregistre** le résultat dans une base SQLite finale ;
6. **expose** l'indicateur via une API REST protégée par token.

---

## Structure du projet

| Fichier / dossier | Rôle |
|---|---|
| `pipeline.py` | Pipeline complet : extraction, nettoyage, calcul, agrégation, chargement en base |
| `api.py` | API REST (FastAPI) qui expose les ventes par pays |
| `queries.sql` | Requêtes SQL d'extraction utilisées sur la base de référence |
| `schema_final.sql` | Structure de la base finale (tables, clés, contraintes) |
| `requirements.txt` | Liste des bibliothèques Python nécessaires |
| `.env.example` | Modèle du fichier de configuration (token de l'API) |
| `data/sales_raw.csv` | Source : ventes brutes (**non publié**, voir « Récupérer les données ») |
| `data/bookworld_reference.db` | Source : référentiels pays et canaux de vente |
| `data/bookworld_final.db` | Résultat : base finale créée par le pipeline |
| `notebooks/01_exploration.ipynb` | Exploration des données sources avant l'écriture du pipeline |
| `docs/schema_base_finale.drawio` | Schéma de la base finale (à ouvrir sur [app.diagrams.net](https://app.diagrams.net)) |

---

## 1. Installation

Prérequis : **Python 3.10 ou plus récent** et **Git**.

```bash
# Récupérer le projet (via SSH, voir la section « Clé SSH » plus bas)
git clone git@github.com:jason-heng/bookworld-data-pipeline.git
cd bookworld-data-pipeline

# Créer un environnement virtuel
python -m venv .venv

# L'activer
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # macOS / Linux

# Installer les dépendances
pip install -r requirements.txt
```

### Récupérer les données de ventes

Le fichier `sales_raw.csv` contient les noms et prénoms des clients. Même fictives, des données
personnelles brutes ne doivent pas être publiées dans un historique Git : il n'est donc **pas inclus
dans ce dépôt** (voir `.gitignore`).

1. Le télécharger depuis le lien fourni dans l'énoncé du projet :
   [sales_raw.csv (Google Drive)](https://drive.google.com/file/d/11X07gfQQaXsGgVgYVj6HgcRc3O0NMgMX/view)
2. Le placer dans le dossier `data/`, sous le nom exact **`sales_raw.csv`**
   (le renommer s'il a été téléchargé sous un autre nom, par exemple `base_de_donnees_bookworld.csv`).

La base finale `data/bookworld_final.db`, qui ne contient aucune donnée personnelle, est publiée :
l'API peut donc être lancée sans exécuter le pipeline.

### Configurer le token de l'API

Le token n'est pas publié sur GitHub : chacun crée le sien.

```bash
# 1. Copier le modèle
copy .env.example .env          # Windows
cp .env.example .env            # macOS / Linux

# 2. Générer un token aléatoire
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Puis coller le token obtenu dans `.env` :

```
API_TOKEN=le-token-généré
```

---

## 2. Exécuter le pipeline

```bash
python pipeline.py
```

Le script affiche chaque étape puis le tableau des ventes par pays, et crée (ou recrée) la base
`data/bookworld_final.db`. Une connexion Internet est nécessaire pour le scraping et le taux de change.
Si l'API de change ne répond pas, un taux de secours est utilisé et un message l'indique.

---

## 3. Lancer l'API

> L'API lit `data/bookworld_final.db`, fournie dans le dépôt et recréée à chaque exécution du pipeline.

```bash
uvicorn api:app --reload
```

L'API est disponible sur http://127.0.0.1:8000 et sa documentation interactive sur
http://127.0.0.1:8000/docs.

### Rendre l'API accessible depuis Internet (ngrok)

[ngrok](https://ngrok.com/) crée une adresse publique qui redirige vers l'API locale.

```bash
# Une seule fois : installer ngrok puis enregistrer son authtoken (tableau de bord ngrok)
ngrok config add-authtoken <votre-authtoken-ngrok>

# Dans un 2e terminal, pendant que l'API tourne :
ngrok http 8000
```

ngrok affiche une adresse du type `https://xxxx.ngrok-free.dev`. L'API reste accessible tant que
les deux terminaux sont ouverts.

### Endpoints

| Méthode | Endpoint | Token | Description |
|---|---|---|---|
| GET | `/health` | non | Indique si l'API et la base de données fonctionnent |
| GET | `/sales-by-country` | **oui** | Ventes agrégées par pays, triées par chiffre d'affaires décroissant |

**`GET /health`**

```json
{"status": "ok", "database": "ok"}
```

Renvoie une erreur `503` si la base finale est absente ou illisible.

**`GET /sales-by-country`**

```json
[
  {
    "country_code": "DE",
    "country_name": "Germany",
    "total_orders": 40,
    "total_quantity": 110,
    "total_revenue_gbp": 4014.7,
    "total_revenue_eur": 4796.36
  }
]
```

Renvoie une erreur `401` si le token est absent ou invalide.

---

## 4. Authentification

Le projet utilise deux authentifications différentes.

### Token de l'API

L'endpoint `/sales-by-country` exige un token, envoyé dans l'en-tête HTTP `Authorization` :

```
Authorization: Bearer <votre-token>
```

**Avec curl :**

```bash
curl -H "Authorization: Bearer <votre-token>" http://127.0.0.1:8000/sales-by-country
```

**Depuis un navigateur :** ouvrir `/docs`, cliquer sur **Authorize**, coller le token, puis tester
l'endpoint avec **Try it out → Execute**.

Le token est lu dans le fichier `.env`, qui est exclu de Git (`.gitignore`) : il n'est jamais publié.

### Clé SSH (GitHub)

La clé SSH permet de cloner et de publier le dépôt sans saisir de mot de passe.

```bash
# 1. Générer une paire de clés (clé privée + clé publique)
ssh-keygen -t ed25519 -C "votre-email@exemple.com"

# 2. Afficher la clé publique et la copier
cat ~/.ssh/id_ed25519.pub
```

3. Sur GitHub : **Settings → SSH and GPG keys → New SSH key**, coller la clé publique.
4. Vérifier la connexion :

```bash
ssh -T git@github.com
# Réponse attendue : "Hi <utilisateur>! You've successfully authenticated..."
```

La clé privée (`id_ed25519`, sans `.pub`) ne doit jamais être partagée.

---

## 5. Données personnelles (RGPD)

Les ventes brutes contiennent le nom et le prénom des clients. Ces informations ne servent pas à
l'indicateur « ventes par pays » : le pipeline les supprime dès le début du nettoyage et elles ne sont
**jamais stockées** dans la base finale (principe de minimisation des données, RGPD art. 5.1.c).
