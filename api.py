"""
API REST BookWorld

Met à disposition les ventes par pays stockées dans data/bookworld_final.db.

Endpoints :
  GET /health            -> indique si l'API et la base de données fonctionnent (accès libre)
  GET /sales-by-country  -> renvoie les ventes agrégées par pays (token obligatoire)

Pour la lancer en local :      uvicorn api:app --reload
Pour la rendre publique :      ngrok http 8000      (dans un 2e terminal)
Documentation interactive :    http://127.0.0.1:8000/docs
"""

import os
import secrets
import sqlite3

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


# ---------------------------------------------------------------------------
# Paramètres
# ---------------------------------------------------------------------------
BASE_FINALE = "data/bookworld_final.db"

# Le token est lu dans le fichier .env (jamais écrit en dur dans le code,
# pour ne pas le publier sur GitHub)
load_dotenv()
API_TOKEN = os.getenv("API_TOKEN")

if not API_TOKEN:
    raise RuntimeError("API_TOKEN manquant : créez un fichier .env (voir .env.example)")


app = FastAPI(
    title="API BookWorld",
    description="Ventes de livres agrégées par pays.",
    version="1.0",
)


# ---------------------------------------------------------------------------
# Authentification par token
# ---------------------------------------------------------------------------
# Le client doit envoyer l'en-tête :  Authorization: Bearer <token>
securite = HTTPBearer()


def verifier_token(identifiants: HTTPAuthorizationCredentials = Depends(securite)):
    """Refuse la requête si le token envoyé n'est pas le bon."""
    # compare_digest compare les deux textes en temps constant :
    # un attaquant ne peut pas deviner le token en mesurant le temps de réponse
    if not secrets.compare_digest(identifiants.credentials, API_TOKEN):
        raise HTTPException(status_code=401, detail="Token invalide")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    """Vérifie que l'API répond et que la base finale est lisible."""
    if not os.path.exists(BASE_FINALE):
        raise HTTPException(status_code=503, detail="Base finale introuvable : lancez d'abord pipeline.py")

    try:
        connexion = sqlite3.connect(BASE_FINALE)
        connexion.execute("SELECT COUNT(*) FROM sales_by_country")
        connexion.close()
    except sqlite3.Error as erreur:
        raise HTTPException(status_code=503, detail=f"Base de données inaccessible : {erreur}")

    return {"status": "ok", "database": "ok"}


@app.get("/sales-by-country", dependencies=[Depends(verifier_token)])
def sales_by_country():
    """Renvoie les ventes agrégées par pays, du chiffre d'affaires le plus élevé au plus faible."""
    connexion = sqlite3.connect(BASE_FINALE)
    connexion.row_factory = sqlite3.Row   # pour obtenir chaque ligne sous forme de dictionnaire

    lignes = connexion.execute("""
        SELECT country_code, country_name, total_orders, total_quantity,
               total_revenue_gbp, total_revenue_eur
        FROM sales_by_country
        ORDER BY total_revenue_eur DESC
    """).fetchall()

    connexion.close()
    return [dict(ligne) for ligne in lignes]
