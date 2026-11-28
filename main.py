"""Point d'entrée du programme : interface en ligne de commande (F1).

Partie de Nawel SKENDRAOUI : F1, et l'enchaînement des étapes.
Relie corpus.py (Aya), recherche.py (Samy), stats.py et export.py (Nawel).

Exemples :
    python main.py exemples -r --mot python --regex "\\d{4}" -o resultats.csv
    python main.py --config exemples/recherche.toml --tous --extraits 2
"""

import argparse
import copy
import doctest
import sys
import tomllib
from pathlib import Path

from corpus import DEFAUTS, charger_config, corpus_depuis_liste, corpus_depuis_repertoire, filtrer, lire_fichier
from recherche import appliquer_criteres, chercher_regex
from stats import calculer_stats, classer
from export import exporter_csv, afficher_classement, exporter_html, preparer_extraits


def lire_arguments(arguments=None):
    """Définit les options de la ligne de commande et renvoie les valeurs lues (F1).
    arguments : la liste des arguments ; None = ceux du terminal (sys.argv).
    Les options qui peuvent aussi venir du fichier TOML valent None par défaut :
    None veut dire « pas donnée », et c'est alors le fichier ou DEFAUTS qui décide.
    >>> args = lire_arguments(["exemples", "--mot", "python", "--mot", "java", "-r"])
    >>> args.dossier, args.mot, args.recursif, args.mode
    ('exemples', ['python', 'java'], True, None)
    """
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Recherche des motifs dans un corpus de documents, calcule des "
                    "statistiques et un score, puis exporte le classement en CSV.",
        epilog="Code de retour : 0 si au moins un document est retenu, 1 si aucun, 2 en cas d'erreur.")

    corpus = parser.add_argument_group("corpus (F3, F4, F5)")
    corpus.add_argument("dossier", nargs="?", default=None,
                        help="dossier à analyser")
    corpus.add_argument("-r", "--recursif", action="store_true", default=None,
                        help="parcourir aussi les sous-dossiers")
    corpus.add_argument("--liste", metavar="FICHIER",
                        help="fichier qui liste les documents, un chemin par ligne (à la place du dossier)")
    corpus.add_argument("--ext", nargs="+", metavar="EXT",
                        help="extensions gardées, par exemple --ext .txt .pdf")
    corpus.add_argument("--filtre-nom", metavar="MOTIF",
                        help='motif avec * et ? sur le nom du fichier, par exemple "rapport_*"')
    corpus.add_argument("--filtre-regex", metavar="REGEX",
                        help="expression régulière sur le nom du fichier")
    corpus.add_argument("--exclure-dossier", action="append", metavar="NOM",
                        help="ignore les fichiers rangés sous un dossier de ce nom (répétable)")

    criteres = parser.add_argument_group("critères de recherche (F6 à F9), options répétables")
    criteres.add_argument("--mot", action="append", default=[], metavar="TEXTE",
                          help="chaîne exacte à chercher dans le contenu")
    criteres.add_argument("--regex", action="append", default=[], metavar="MOTIF",
                          help="expression régulière à chercher dans le contenu")
    criteres.add_argument("--nom", action="append", default=[], metavar="TEXTE",
                          help="texte à chercher dans le nom du fichier")
    criteres.add_argument("--nom-regex", action="append", default=[], metavar="MOTIF",
                          help="expression régulière à chercher dans le nom du fichier")
    criteres.add_argument("--sauf", action="append", default=[], metavar="TEXTE",
                          help="le document ne doit pas contenir ce texte")

    options = parser.add_argument_group("options de recherche")
    options.add_argument("--mode", choices=["ET", "OU"],
                         help="ET : tous les critères (défaut), OU : au moins un")
    options.add_argument("--ignorer-casse", action="store_true", default=None,
                         help="« Python » et « python » sont équivalents")
    options.add_argument("--sans-accents", action="store_true", default=None,
                         help="« Évry » et « evry » sont équivalents")
    options.add_argument("--mot-entier", action="store_true", default=None,
                         help="« python » ne correspond pas à « pythonique »")
    options.add_argument("--approx", type=int, metavar="N",
                         help="tolère N fautes de frappe dans les mots (F14)")

    sorties = parser.add_argument_group("résultats (F12, F15, F17)")
    sorties.add_argument("-o", "--sortie", metavar="FICHIER",
                         help="fichier CSV produit (défaut : resultats.csv)")
    sorties.add_argument("--tous", action="store_true",
                         help="exporter aussi les documents non retenus, avec une colonne retenu")
    sorties.add_argument("--top", type=int, default=10, metavar="N",
                         help="nombre de documents affichés dans le terminal (défaut : 10)")
    sorties.add_argument("--extraits", type=int, default=0, metavar="N",
                         help="afficher les N premiers passages de chaque document")
    sorties.add_argument("--silencieux", action="store_true",
                         help="ne rien afficher dans le terminal")
    sorties.add_argument("--html", metavar="FICHIER",
                         help="enregistrer le classement dans une page HTML")

    parser.add_argument("--config", metavar="FICHIER_TOML",
                        help="fichier de configuration TOML qui décrit la recherche (F2)")
    return parser.parse_args(arguments)


def nouveau_critere(type_critere, motif, exclu=False, regex=False):
    """Renvoie un critère au même format que ceux de charger_config (Aya).
    >>> nouveau_critere("mot", "python")
    {'type': 'mot', 'motif': 'python', 'poids': 1, 'exclu': False}
    >>> nouveau_critere("nom", "rapport_\\\\d+", regex=True)["regex"]
    True
    """
    critere = {"type": type_critere, "motif": motif, "poids": 1, "exclu": exclu}
    if regex:
        critere["regex"] = True       # lu par appliquer_criteres (Samy) pour un critère de nom
    return critere


def construire_config(args):
    """Fusionne la ligne de commande, le fichier TOML et les valeurs par défaut (F1, F2).
    Priorité : ligne de commande, puis fichier, puis DEFAUTS de corpus.py.
    Les critères de la ligne de commande s'ajoutent à ceux du fichier.
    >>> config = construire_config(lire_arguments(["--config", "exemples/recherche.toml",
    ...                                            "--mot", "java", "--mode", "OU", "-o", "autre.csv"]))
    >>> [c["motif"] for c in config["criteres"]]
    ['python', '\\\\d{4}', 'java']
    >>> config["options"]["mode"], config["options"]["sortie"], config["corpus"]["recursif"]
    ('OU', 'autre.csv', True)
    >>> construire_config(lire_arguments(["exemples", "--sauf", "java"]))["criteres"]
    [{'type': 'mot', 'motif': 'java', 'poids': 1, 'exclu': True}]
    """
    if args.config:
        config = charger_config(args.config)
    else:
        # deepcopy : on copie aussi les listes et les dicts à l'intérieur, pour ne pas modifier DEFAUTS
        config = copy.deepcopy(DEFAUTS)
        config["criteres"] = []

    # corpus : une option donnée en ligne de commande remplace celle du fichier
    corpus = config["corpus"]
    for cle, valeur in [("dossier", args.dossier), ("liste", args.liste),
                        ("recursif", args.recursif), ("extensions", args.ext),
                        ("motif_nom", args.filtre_nom), ("regex_nom", args.filtre_regex)]:
        if valeur is not None:
            corpus[cle] = valeur
    if args.exclure_dossier:
        corpus["exclure_dossiers"] = corpus["exclure_dossiers"] + args.exclure_dossier

    # options
    options = config["options"]
    for cle, valeur in [("mode", args.mode), ("ignorer_casse", args.ignorer_casse),
                        ("sans_accents", args.sans_accents), ("mot_entier", args.mot_entier),
                        ("approx", args.approx), ("sortie", args.sortie)]:
        if valeur is not None:
            options[cle] = valeur

    # critères : ceux de la ligne de commande s'ajoutent à ceux du fichier
    config["criteres"] += [nouveau_critere("mot", motif) for motif in args.mot]
    config["criteres"] += [nouveau_critere("regex", motif) for motif in args.regex]
    config["criteres"] += [nouveau_critere("nom", motif) for motif in args.nom]
    config["criteres"] += [nouveau_critere("nom", motif, regex=True) for motif in args.nom_regex]
    config["criteres"] += [nouveau_critere("mot", motif, exclu=True) for motif in args.sauf]
    return config


def verifier_config(config):
    """Lève ValueError si la recherche ne peut pas être faite (F1).
    Tout est vérifié avant de lire le moindre document.
    >>> verifier_config({"corpus": {"dossier": None, "liste": None}, "criteres": [], "options": {}})
    Traceback (most recent call last):
    ...
    ValueError: aucun corpus : donnez un dossier, --liste ou --config
    >>> verifier_config({"corpus": {"dossier": "existe_pas", "liste": None}, "criteres": [], "options": {}})
    Traceback (most recent call last):
    ...
    ValueError: le dossier existe_pas n'existe pas
    >>> verifier_config({"corpus": {"dossier": "exemples", "liste": None},
    ...                  "criteres": [nouveau_critere("mot", "java", exclu=True)], "options": {}})
    Traceback (most recent call last):
    ...
    ValueError: aucun critère : donnez au moins --mot, --regex ou --nom
    >>> verifier_config({"corpus": {"dossier": "exemples", "liste": None},
    ...                  "criteres": [nouveau_critere("regex", "(")], "options": {}})
    Traceback (most recent call last):
    ...
    ValueError: expression régulière invalide : (
    """
    corpus = config["corpus"]
    if corpus["dossier"] is None and corpus["liste"] is None:
        raise ValueError("aucun corpus : donnez un dossier, --liste ou --config")
    if corpus["liste"] is not None and not Path(corpus["liste"]).is_file():
        raise ValueError(f"le fichier de liste {corpus['liste']} n'existe pas")
    if corpus["liste"] is None and not Path(corpus["dossier"]).is_dir():
        raise ValueError(f"le dossier {corpus['dossier']} n'existe pas")

    criteres = config["criteres"]
    if not any(not critere["exclu"] for critere in criteres):
        raise ValueError("aucun critère : donnez au moins --mot, --regex ou --nom")
    for critere in criteres:
        if critere["type"] not in ("mot", "regex", "nom"):
            raise ValueError(f"type de critère inconnu : {critere['type']}")
        # chercher_regex (Samy) lève ValueError si l'expression est invalide
        if critere["type"] == "regex" or critere.get("regex"):
            chercher_regex("", critere["motif"])

    if config["options"].get("mode", "ET") not in ("ET", "OU"):
        raise ValueError(f"mode inconnu : {config['options']['mode']} (ET ou OU attendu)")


def constituer_corpus(corpus):
    """Renvoie la liste des documents à analyser, filtrée (F3, F4, F5 d'Aya).
    >>> [p.name for p in constituer_corpus({"dossier": "exemples", "liste": None, "recursif": False,
    ...      "extensions": None, "motif_nom": "rapport_*", "regex_nom": None, "exclure_dossiers": []})]
    ['rapport_2025.txt']
    """
    if corpus["liste"] is not None:
        fichiers = corpus_depuis_liste(corpus["liste"])
    else:
        fichiers = corpus_depuis_repertoire(corpus["dossier"], corpus["recursif"])
    return filtrer(fichiers, extensions=corpus["extensions"], motif_nom=corpus["motif_nom"],
                   regex_nom=corpus["regex_nom"], exclure_dossiers=corpus["exclure_dossiers"])


def analyser(config, nombre_extraits=0):
    """Lit chaque document, cherche les critères et calcule ses statistiques.
    Renvoie la liste des statistiques, dans l'ordre du corpus.
    Si nombre_extraits > 0, garde aussi les extraits sous la clé "_extraits" (non exportée).
    """
    criteres = config["criteres"]
    options = config["options"]
    exclus = {critere["motif"] for critere in criteres if critere["exclu"]}

    liste_stats = []
    for chemin in constituer_corpus(config["corpus"]):                      # Aya
        texte = lire_fichier(chemin)                                         # Aya
        resultats = appliquer_criteres(texte, chemin, criteres, options)    # Samy
        stats = calculer_stats(chemin, texte, resultats, criteres, options)  # Nawel
        if nombre_extraits > 0:
            positions = [position for motif, liste in resultats.items()
                         if motif not in exclus for position in liste]
            stats["_extraits"] = preparer_extraits(texte, positions, nombre_extraits)
        liste_stats.append(stats)
    return liste_stats


def main(arguments=None):
    """Enchaîne toutes les étapes et renvoie le code de retour (F1) :
    0 si au moins un document est retenu, 1 si aucun, 2 en cas d'erreur.
    """
    args = lire_arguments(arguments)
    try:
        config = construire_config(args)
        verifier_config(config)
    except (ValueError, OSError, tomllib.TOMLDecodeError) as err:
        print(f"Erreur : {err}", file=sys.stderr)
        return 2

    liste_stats = analyser(config, args.extraits)
    classement = classer(liste_stats, args.tous)                     # F11
    sortie = config["options"]["sortie"]
    try:
        exporter_csv(classement, sortie, args.tous)                  # F12
        if args.html:
            exporter_html(classement, args.html, args.top)          # F17
    except OSError as err:
        print(f"Erreur : impossible d'écrire le fichier : {err}", file=sys.stderr)
        return 2

    retenus = sum(1 for stats in liste_stats if stats["retenu"])
    if not args.silencieux:
        afficher_classement(classement, args.top)                    # F15
        print(f"{retenus} document(s) retenu(s) sur {len(liste_stats)} analysé(s), résultats dans {sortie}")
        if args.html:
            print(f"Rapport HTML : {args.html}")
    return 0 if retenus > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
