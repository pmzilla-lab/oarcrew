"""Messages de tools/mesures_auteur.py par langue.

Les phrases clés sont vérifiées mot pour mot par les tests. Aucun message ne contient de chemin ni de nom de personne ; les noms de branche des fusions
sont des données, pas des messages.
Retrait : avec `tools/mesures_auteur.py`.
"""

CATALOGS = {
    "fr": {
        "merges": "Fusions depuis la veille d'hier : {n} (automatiques {a}, de l'auteur {m})",
        "merge_item": "  {time} {branch} ({mode})",
        "mode_auto": "auto",
        "mode_author": "auteur",
        "merges_unknown": "Fusions depuis la veille d'hier : inconnu",
        "delay": "Délai spec → production sur 14 jours : besoin {need} ; change {change}",
        "delay_part": "médiane {median} h, p90 {p90} h ({n})",
        "delay_part_none": "aucune mesure",
        "delay_none": "Délai spec → production sur 14 jours : aucune fusion mesurée",
        "delay_unknown": "Délai spec → production sur 14 jours : inconnu",
        "gestures": "Gestes de l'auteur le {day} : {total} (trains {trains}, questions {questions}, scripts {scripts}, réponses {answers})",
        "gesture_rule": "  {n} × {rule}",
        "gestures_unknown": "Gestes de l'auteur le {day} : inconnu",
        "no_rule": "cause non imprimée",
        "invalid_day": "mesures_auteur : jour invalide (attendu AAAA-MM-JJ)",
        "usage": "mesures_auteur : usage incorrect",
        "measure_failed": "mesures_auteur : lecture impossible ({kind})",
        "settings_refused": "mesures_auteur : réglages refusés ({place})",
    },
    "en": {
        "merges": "Merges since yesterday's watch: {n} (automatic {a}, by the author {m})",
        "merge_item": "  {time} {branch} ({mode})",
        "mode_auto": "auto",
        "mode_author": "author",
        "merges_unknown": "Merges since yesterday's watch: unknown",
        "delay": "Spec to production delay over 14 days: need {need}; change {change}",
        "delay_part": "median {median} h, p90 {p90} h ({n})",
        "delay_part_none": "no measure",
        "delay_none": "Spec to production delay over 14 days: no measured merge",
        "delay_unknown": "Spec to production delay over 14 days: unknown",
        "gestures": "Author's gestures on {day}: {total} (trains {trains}, questions {questions}, scripts {scripts}, answers {answers})",
        "gesture_rule": "  {n} × {rule}",
        "gestures_unknown": "Author's gestures on {day}: unknown",
        "no_rule": "cause not printed",
        "invalid_day": "mesures_auteur: invalid day (expected YYYY-MM-DD)",
        "usage": "mesures_auteur: incorrect usage",
        "measure_failed": "mesures_auteur: read failed ({kind})",
        "settings_refused": "mesures_auteur: settings refused ({place})",
    },
}