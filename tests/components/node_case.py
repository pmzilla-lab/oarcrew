"""Aide des tests de Node of the shop : faux fichier de version, entrée d'inventaire, titre de procédure et
définition d'image d'une forme réaliste.

Les numéros de version des tests sont fictifs ; aucun n'est le Node réel de la boutique.
"""
from component_case import DIGEST_BASE_CI, DOCKERFILE_CI, GUIDE, entree, entrees_ci, inventaire_complet

FICHIER = "shop/.node-version"
IMAGE = "ci/Dockerfile"
PROCEDURE = "Update the Node of the shop"
DIGEST = DIGEST_BASE_CI
BASE_IMAGE = f"FROM node:26-slim@{DIGEST_BASE_CI}"   # ligne de base de la définition inventée de component_case


def shop_entry() -> dict:
    return entree("node-shop", "node-runtime", FICHIER, "Node.js releases", PROCEDURE, flags=["major-watch-only"])


def definition_image(etiquette: str, prefixe: str = "", empreinte: str | None = DIGEST) -> str:
    """Définition de l'image de la CI dans sa forme complète (base, uv copié, Python de .python-version, CLI OpenSpec épinglée), dont
    seule la base change : `FROM <prefixe>node:<etiquette>-slim@<empreinte>` (sans empreinte : `FROM <prefixe>node:<etiquette>`)."""
    base = f"FROM {prefixe}node:{etiquette}-slim" + (f"@{empreinte}" if empreinte else "")
    assert BASE_IMAGE in DOCKERFILE_CI, BASE_IMAGE
    return DOCKERFILE_CI.replace(BASE_IMAGE, base)


def with_shop_node(depot, version: str | None = "90.1.0", entree_presente: bool = True, image: str | None = None):
    """Ajoute au faux dépôt le fichier de version (si version), l'entrée d'inventaire (si demandée), le titre de procédure du guide
    et, si image (texte de ci/Dockerfile), la définition de l'image avec les trois entrées de la CI locale."""
    depot.ecrire("docs/updating.md", GUIDE + f"### {PROCEDURE}\n")
    if version is not None:
        depot.ecrire(FICHIER, version)
    entrees = inventaire_complet()
    if image is not None:
        depot.avec_ci = True
        depot.ecrire(IMAGE, image)
        entrees += entrees_ci()
    depot.ecrire_inventaire(entrees + ([shop_entry()] if entree_presente else []))


def publications(*lignes) -> list[dict]:
    """Liste de publications au format de l'index de la distribution : (version, lts) ; lts False ou nom de code."""
    return [{"version": f"v{v}", "lts": lts} for v, lts in lignes]