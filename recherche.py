"""Module recherche : trouver les motifs dans le texte d'un document.

Partie de Samy YOUNSI (fonctionnalités F6, F7, F8, F9 et F14).
"""

import re
import unicodedata
from pathlib import Path

from rapidfuzz.distance import DamerauLevenshtein


def normaliser(texte, ignorer_casse=False, sans_accents=False):
    """Met le texte en minuscules et/ou enlève les accents.
    Le texte garde la même longueur.
    >>> normaliser("Évry Café", ignorer_casse=True, sans_accents=True)
    'evry cafe'
    >>> normaliser("Évry Café")
    'Évry Café'
    """
    lettres = []
    for lettre in texte:
        if sans_accents:
            lettre = unicodedata.normalize("NFD", lettre)[0]
        if ignorer_casse:
            lettre = lettre.lower()[0]
        lettres.append(lettre)
    return "".join(lettres)


def chercher_chaine(texte, mot, ignorer_casse=False, sans_accents=False, mot_entier=False):
    """Renvoie la liste des positions du mot dans le texte (F6).
    >>> chercher_chaine("Le Café du café", "cafe", ignorer_casse=True, sans_accents=True)
    [(3, 7), (11, 15)]
    >>> chercher_chaine("python et pythonique", "python", mot_entier=True)
    [(0, 6)]
    >>> chercher_chaine("python", "Python")
    []
    """
    if mot == "":
        return []

    texte = normaliser(texte, ignorer_casse, sans_accents)
    mot = normaliser(mot, ignorer_casse, sans_accents)
    motif = re.escape(mot)
    if mot_entier:
        motif = r"\b" + motif + r"\b"

    positions = []
    for match in re.compile(motif).finditer(texte):
        positions.append(match.span())
    return positions


def chercher_regex(texte, motif, ignorer_casse=False):
    """Renvoie la liste des positions de l'expression régulière (F7).
    >>> chercher_regex("Né en 1998 et 2004", r"\\d{4}")
    [(6, 10), (14, 18)]
    >>> chercher_regex("Python python", "PYTHON", ignorer_casse=True)
    [(0, 6), (7, 13)]
    >>> chercher_regex("bbb", "a*")
    []
    >>> chercher_regex("abc", "(")
    Traceback (most recent call last):
    ...
    ValueError: expression régulière invalide : (
    """
    try:
        if ignorer_casse:
            regex = re.compile(motif, re.IGNORECASE)
        else:
            regex = re.compile(motif)
    except re.error:
        raise ValueError(f"expression régulière invalide : {motif}")

    positions = []
    for match in regex.finditer(texte):
        # une correspondance vide ne compte pas
        if match.group() != "":
            positions.append(match.span())
    return positions


def chercher_dans_nom(chemin, motif, regex=False, ignorer_casse=False):
    """Dit si le nom du fichier, sans son dossier, contient le motif (F8).
    >>> chercher_dans_nom("exemples/Rapport_2024.txt", "rapport", ignorer_casse=True)
    True
    >>> chercher_dans_nom("exemples/cours.txt", "exemples")
    False
    >>> chercher_dans_nom("exemples/rapport_2024.txt", r"_\\d{4}", regex=True)
    True
    """
    nom = Path(chemin).name
    if regex:
        return chercher_regex(nom, motif, ignorer_casse) != []
    return normaliser(motif, ignorer_casse) in normaliser(nom, ignorer_casse)


def chercher_approx(texte, mot, tolerance=1, ignorer_casse=False, sans_accents=False):
    """Renvoie les positions des mots qui ressemblent au mot à tolerance fautes près (F14).
    Une faute est une lettre en trop, en moins, remplacée ou inversée avec sa voisine.
    >>> chercher_approx("Le pyhton et le pithon", "python", 1)
    [(3, 9), (16, 22)]
    >>> chercher_approx("la le les", "le", 1)
    [(3, 5)]
    >>> chercher_approx("PYTHON", "python", 1, ignorer_casse=True)
    [(0, 6)]
    """
    texte = normaliser(texte, ignorer_casse, sans_accents)
    mot = normaliser(mot, ignorer_casse, sans_accents)

    # mot trop court, on le cherche sans faute
    if len(mot) < 4:
        tolerance = 0

    positions = []
    for match in re.compile(r"\w+").finditer(texte):
        if DamerauLevenshtein.distance(match.group(), mot) <= tolerance:
            positions.append(match.span())
    return positions


def extrait(texte, debut, fin, contexte=30):
    """Renvoie le morceau de texte autour d'un résultat, pour l'affichage (F15).
    >>> extrait("Le cours de python est le meilleur", 12, 18, contexte=6)
    'rs de python est l'
    >>> extrait("python est simple", 0, 6, contexte=4)
    'python est'
    """
    debut = debut - contexte
    if debut < 0:
        debut = 0
    return texte[debut:fin + contexte]


def appliquer_criteres(texte, chemin, criteres, options):
    """Cherche chaque critère et renvoie {motif: positions} (F9).
    Pour un critère de nom : [(0, 0)] si trouvé, [] sinon.
    >>> criteres = [
    ...     {"type": "mot", "motif": "python", "poids": 1, "exclu": False},
    ...     {"type": "regex", "motif": r"\\d{4}", "poids": 1, "exclu": False},
    ...     {"type": "nom", "motif": "cours", "poids": 1, "exclu": False},
    ... ]
    >>> appliquer_criteres("Python en 2026", "exemples/cours.txt", criteres, {"ignorer_casse": True})
    {'python': [(0, 6)], '\\\\d{4}': [(10, 14)], 'cours': [(0, 0)]}
    >>> criteres = [{"type": "mot", "motif": "python", "poids": 1, "exclu": False}]
    >>> appliquer_criteres("pyhton", "cours.txt", criteres, {"approx": 1})
    {'python': [(0, 6)]}
    """
    casse = options.get("ignorer_casse", False)
    accents = options.get("sans_accents", False)
    approx = options.get("approx", 0)

    resultats = {}
    for critere in criteres:
        motif = critere["motif"]
        if critere["type"] == "mot" and approx > 0:
            resultats[motif] = chercher_approx(texte, motif, approx, casse, accents)
        elif critere["type"] == "mot":
            resultats[motif] = chercher_chaine(
                texte,
                motif,
                ignorer_casse=casse,
                sans_accents=accents,
                mot_entier=options.get("mot_entier", False),
            )
        elif critere["type"] == "regex":
            resultats[motif] = chercher_regex(texte, motif, casse)
        elif critere["type"] == "nom":
            if chercher_dans_nom(chemin, motif, critere.get("regex", False), casse):
                resultats[motif] = [(0, 0)]
            else:
                resultats[motif] = []
    return resultats


if __name__ == "__main__":
    texte = "Python est un langage. On apprend le python et le Café à Évry en 2026."
    criteres = [
        {"type": "mot", "motif": "python", "poids": 2, "exclu": False},
        {"type": "mot", "motif": "cafe", "poids": 1, "exclu": False},
        {"type": "regex", "motif": r"\d{4}", "poids": 1, "exclu": False},
        {"type": "nom", "motif": "exemple", "poids": 1, "exclu": False},
    ]
    options = {"ignorer_casse": True, "sans_accents": True, "mot_entier": True}
    print(appliquer_criteres(texte, "exemples/exemple.txt", criteres, options))
    print(chercher_approx("On apprend le pyhton", "python", 1))
    print(extrait(texte, 37, 43, contexte=10))
