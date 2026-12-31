"""Aide des tests des paquets npm de la boutique : faux package.json des trois paquets, faux verrou npm,
entrées d'inventaire et titres de procédure. Les noms et numéros de version sont fictifs.
"""
import json

from component_case import GUIDE, entree
from node_case import with_shop_node, shop_entry

PAQUET_JSON = "shop/package.json"
VERROU = "shop/package-lock.json"
PROC_PAQUET = "Update a shop npm package"
PROC_NPM = "Update the npm of the shop"
NODE = "90.1.0"      # version fictive de shop/.node-version
NPM = "91.2.3"       # version fictive de npm


def entree_npm() -> dict:
    return entree("npm", "npm-runtime", PAQUET_JSON, "npm registry", PROC_NPM)


def entree_paquet(nom: str) -> dict:
    return entree(nom, "npm-package", VERROU, "npm registry", PROC_PAQUET)


def package_json(nom: str, dependances: dict | None = None, dev: dict | None = None) -> str:
    donnees = {"name": nom, "version": "0.0.0", "private": True}
    if dependances is not None:
        donnees["dependencies"] = dependances
    if dev is not None:
        donnees["devDependencies"] = dev
    return json.dumps(donnees, indent=2)


def racine_json(node: str | None = NODE, npm: str | None = NPM, engines: bool = True) -> str:
    donnees = {"name": "shop", "private": True, "workspaces": ["contract", "server", "front"]}
    if engines:
        donnees["engines"] = {k: v for k, v in (("node", node), ("npm", npm)) if v is not None}
    return json.dumps(donnees, indent=2)


def verrou_npm(versions: dict[str, str]) -> str:
    paquets = {"": {"name": "shop"}}
    for nom, version in versions.items():
        paquets[f"node_modules/{nom}"] = {"version": version, "resolved": "https://registry.npmjs.org/x.tgz", "integrity": "sha512-x"}
    paquets["node_modules/@shop/contract"] = {"resolved": "contract", "link": True}
    return json.dumps({"name": "shop", "lockfileVersion": 3, "packages": paquets}, indent=2)


def avec_npm(depot, dependances: dict | None = None, dev: dict | None = None, lock: dict | None = "auto", racine: str | None = None,
             entrees: list | None = None, guide: bool = True):
    """Ajoute au faux dépôt le Node of the shop, les package.json (contrat : dependances ; serveur : dev ; front : aucune), le verrou
    (« auto » : celui des versions exactes déclarées ; None : absent) et les entrées d'inventaire (« auto » : npm et un paquet par
    dépendance directe)."""
    dependances = {"alpha": "1.0.0"} if dependances is None else dependances
    dev = {"beta": "2.0.0"} if dev is None else dev
    with_shop_node(depot, NODE)
    if guide:
        depot.ecrire("docs/updating.md", GUIDE + f"### {PROC_PAQUET}\n### {PROC_NPM}\n### Update the Node of the shop\n")
    depot.ecrire(PAQUET_JSON, racine if racine is not None else racine_json())
    depot.ecrire("shop/contract/package.json", package_json("@shop/contract", dependances))
    depot.ecrire("shop/server/package.json", package_json("@shop/server", {"@shop/contract": "*"}, dev))
    depot.ecrire("shop/front/package.json", package_json("@shop/front"))
    if lock == "auto":
        lock = {**dependances, **dev}
    if lock is not None:
        depot.ecrire(VERROU, verrou_npm(lock))
    if entrees is None:
        entrees = [entree_npm()] + [entree_paquet(n) for n in sorted({**dependances, **dev})]
    depot.modifier_inventaire(lambda tout: tout.extend([shop_entry()] + entrees))
    return entrees