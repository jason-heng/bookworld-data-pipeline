-- =============================================================================
-- queries.sql — Requêtes utilisées par pipeline.py
-- pour lire la base de référence data/bookworld_reference.db
-- =============================================================================


-- 1. Requête d'enrichissement : les pays
--    Sert à ajouter le nom du pays (country_name) à chaque vente.
--    On prend tous les pays, même inactifs : le Portugal est inactif
--    aujourd'hui mais a bien eu des ventes en 2025.
SELECT country_code, country_name, currency_code, vat_rate, region, is_active
FROM countries;


-- 2. Requête d'enrichissement : les canaux de vente
--    Même logique que pour les pays : on prend tous les canaux, même inactifs,
--    pour ne perdre aucune vente passée par un canal aujourd'hui fermé.
SELECT channel_code, channel_name, channel_group, acquisition_cost_gbp
FROM channels;


-- 3. Requête avec filtre : les canaux inactifs
--    Sert à un contrôle qualité : le pipeline signale les ventes passées
--    par un canal inactif (elles sont conservées, comme pour les pays).
SELECT channel_code
FROM channels
WHERE is_active = 0;
