#!/usr/bin/env python3
"""
Creates several small, purely educational SQLite databases that you can
toggle between in the UI:

- NBA demo          -> data/nba_educational.db
- NASA missions     -> data/nasa_educational.db
- Biology/Chemistry -> data/life_sciences_educational.db

Run:
    python create_public_dbs.py
"""

import os
import sqlite3
from datetime import datetime, timedelta
import random


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")


def _ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def create_nba_db():
    path = os.path.join(DATA_DIR, "nba_educational.db")
    conn = sqlite3.connect(path)
    c = conn.cursor()

    c.executescript(
        """
        DROP TABLE IF EXISTS BoxScore;
        DROP TABLE IF EXISTS Game;
        DROP TABLE IF EXISTS Player;
        DROP TABLE IF EXISTS Team;

        CREATE TABLE Team (
            team_id     INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            city        TEXT NOT NULL,
            conference  TEXT NOT NULL,
            division    TEXT NOT NULL
        );

        CREATE TABLE Player (
            player_id   INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            position    TEXT NOT NULL,
            height_cm   INTEGER,
            weight_kg   INTEGER,
            team_id     INTEGER REFERENCES Team(team_id)
        );

        CREATE TABLE Game (
            game_id     INTEGER PRIMARY KEY,
            season      INTEGER NOT NULL,
            date        TEXT NOT NULL,
            home_team_id INTEGER REFERENCES Team(team_id),
            away_team_id INTEGER REFERENCES Team(team_id),
            home_score  INTEGER,
            away_score  INTEGER,
            arena       TEXT
        );

        CREATE TABLE BoxScore (
            box_id      INTEGER PRIMARY KEY,
            game_id     INTEGER REFERENCES Game(game_id),
            player_id   INTEGER REFERENCES Player(player_id),
            team_id     INTEGER REFERENCES Team(team_id),
            minutes     INTEGER,
            points      INTEGER,
            rebounds    INTEGER,
            assists     INTEGER,
            steals      INTEGER,
            blocks      INTEGER
        );
        """
    )

    teams = [
        (1, "Lakers", "Los Angeles", "West", "Pacific"),
        (2, "Warriors", "San Francisco", "West", "Pacific"),
        (3, "Celtics", "Boston", "East", "Atlantic"),
        (4, "Bulls", "Chicago", "East", "Central"),
    ]
    c.executemany("INSERT INTO Team VALUES (?,?,?,?,?)", teams)

    players = [
        (1, "LeBron James", "SF", 206, 113, 1),
        (2, "Anthony Davis", "PF", 208, 115, 1),
        (3, "Stephen Curry", "PG", 188, 84, 2),
        (4, "Klay Thompson", "SG", 198, 100, 2),
        (5, "Jayson Tatum", "SF", 203, 95, 3),
        (6, "Jaylen Brown", "SG", 198, 101, 3),
        (7, "Zach LaVine", "SG", 196, 91, 4),
        (8, "Nikola Vučević", "C", 211, 118, 4),
    ]
    c.executemany("INSERT INTO Player VALUES (?,?,?,?,?,?)", players)

    # A small synthetic schedule
    start_date = datetime(2024, 10, 1)
    games = []
    game_id = 1
    for offset in range(12):
        d = (start_date + timedelta(days=offset)).strftime("%Y-%m-%d")
        # simple round-robin style
        pairings = [
            (1, 2),
            (3, 4),
        ]
        for home, away in pairings:
            home_score = random.randint(95, 130)
            away_score = random.randint(90, 125)
            games.append(
                (
                    game_id,
                    2025,
                    d,
                    home,
                    away,
                    home_score,
                    away_score,
                    f"{'Home Arena ' + str(home)}",
                )
            )
            game_id += 1

    c.executemany(
        "INSERT INTO Game VALUES (?,?,?,?,?,?,?,?)",
        games,
    )

    # Basic box scores for each game & player
    box_scores = []
    box_id = 1
    for g in games:
        gid = g[0]
        home_team = g[3]
        away_team = g[4]
        for p in players:
            team_id = p[5]
            if team_id not in (home_team, away_team):
                continue
            minutes = random.randint(18, 40)
            points = random.randint(5, 45)
            rebounds = random.randint(0, 15)
            assists = random.randint(0, 12)
            steals = random.randint(0, 4)
            blocks = random.randint(0, 4)
            box_scores.append(
                (
                    box_id,
                    gid,
                    p[0],
                    team_id,
                    minutes,
                    points,
                    rebounds,
                    assists,
                    steals,
                    blocks,
                )
            )
            box_id += 1

    c.executemany(
        "INSERT INTO BoxScore VALUES (?,?,?,?,?,?,?,?,?,?)",
        box_scores,
    )

    conn.commit()
    conn.close()
    print(f"✓ NBA educational DB created at {path}")


def create_nasa_db():
    path = os.path.join(DATA_DIR, "nasa_educational.db")
    conn = sqlite3.connect(path)
    c = conn.cursor()

    c.executescript(
        """
        DROP TABLE IF EXISTS Observation;
        DROP TABLE IF EXISTS Instrument;
        DROP TABLE IF EXISTS Mission;

        CREATE TABLE Mission (
            mission_id   INTEGER PRIMARY KEY,
            name         TEXT NOT NULL,
            agency       TEXT NOT NULL,
            launch_date  TEXT,
            mission_type TEXT,
            destination  TEXT
        );

        CREATE TABLE Instrument (
            instrument_id INTEGER PRIMARY KEY,
            name          TEXT NOT NULL,
            mission_id    INTEGER REFERENCES Mission(mission_id),
            wavelength_nm REAL,
            field_of_view_deg REAL
        );

        CREATE TABLE Observation (
            obs_id        INTEGER PRIMARY KEY,
            instrument_id INTEGER REFERENCES Instrument(instrument_id),
            timestamp     TEXT NOT NULL,
            target        TEXT NOT NULL,
            value         REAL,
            unit          TEXT
        );
        """
    )

    missions = [
        (1, "Voyager 1", "NASA", "1977-09-05", "Flyby", "Outer Solar System"),
        (2, "Cassini-Huygens", "NASA/ESA", "1997-10-15", "Orbiter/Lander", "Saturn"),
        (3, "James Webb Space Telescope", "NASA/ESA/CSA", "2021-12-25", "Space Telescope", "Deep Space"),
        (4, "Mars Curiosity Rover", "NASA", "2011-11-26", "Rover", "Mars"),
    ]
    c.executemany("INSERT INTO Mission VALUES (?,?,?,?,?,?)", missions)

    instruments = [
        (1, "Imaging Science Subsystem", 2, 650.0, 0.35),
        (2, "Near-Infrared Camera (NIRCam)", 3, 2000.0, 2.2),
        (3, "ChemCam", 4, 400.0, 0.1),
        (4, "Ultraviolet Spectrometer", 1, 250.0, 1.5),
    ]
    c.executemany("INSERT INTO Instrument VALUES (?,?,?,?,?)", instruments)

    observations = []
    obs_id = 1
    base_time = datetime(2023, 1, 1)
    targets = ["Jupiter", "Saturn", "Mars", "Exoplanet", "Nebula", "Galaxy"]

    for inst in instruments:
        inst_id = inst[0]
        for i in range(50):
            t = (base_time + timedelta(hours=i * 12)).strftime("%Y-%m-%dT%H:%M:%SZ")
            target = random.choice(targets)
            value = round(random.uniform(0.1, 1000.0), 3)
            unit = "flux (arbitrary units)"
            observations.append((obs_id, inst_id, t, target, value, unit))
            obs_id += 1

    c.executemany(
        "INSERT INTO Observation VALUES (?,?,?,?,?,?)",
        observations,
    )

    conn.commit()
    conn.close()
    print(f"✓ NASA educational DB created at {path}")


def create_life_sciences_db():
    path = os.path.join(DATA_DIR, "life_sciences_educational.db")
    conn = sqlite3.connect(path)
    c = conn.cursor()

    c.executescript(
        """
        DROP TABLE IF EXISTS ExpressionSample;
        DROP TABLE IF EXISTS Experiment;
        DROP TABLE IF EXISTS Compound;
        DROP TABLE IF EXISTS Protein;
        DROP TABLE IF EXISTS Gene;

        CREATE TABLE Gene (
            gene_id    INTEGER PRIMARY KEY,
            symbol     TEXT NOT NULL,
            name       TEXT NOT NULL,
            organism   TEXT NOT NULL,
            chromosome TEXT
        );

        CREATE TABLE Protein (
            protein_id INTEGER PRIMARY KEY,
            gene_id    INTEGER REFERENCES Gene(gene_id),
            uniprot_id TEXT,
            length_aa  INTEGER,
            molecular_weight_kda REAL
        );

        CREATE TABLE Compound (
            compound_id INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            chembl_id   TEXT,
            target_gene_id INTEGER REFERENCES Gene(gene_id),
            ic50_nM     REAL
        );

        CREATE TABLE Experiment (
            experiment_id INTEGER PRIMARY KEY,
            title         TEXT NOT NULL,
            assay_type    TEXT NOT NULL,
            cell_line     TEXT,
            condition     TEXT
        );

        CREATE TABLE ExpressionSample (
            sample_id     INTEGER PRIMARY KEY,
            experiment_id INTEGER REFERENCES Experiment(experiment_id),
            gene_id       INTEGER REFERENCES Gene(gene_id),
            expression_log2 REAL
        );
        """
    )

    genes = [
        (1, "TP53", "Tumor protein p53", "Homo sapiens", "17p13.1"),
        (2, "EGFR", "Epidermal growth factor receptor", "Homo sapiens", "7p11.2"),
        (3, "BRCA1", "Breast cancer type 1 susceptibility protein", "Homo sapiens", "17q21.31"),
        (4, "CFTR", "Cystic fibrosis transmembrane conductance regulator", "Homo sapiens", "7q31.2"),
        (5, "HBB", "Hemoglobin subunit beta", "Homo sapiens", "11p15.4"),
    ]
    c.executemany("INSERT INTO Gene VALUES (?,?,?,?,?)", genes)

    proteins = [
        (1, 1, "P04637", 393, 43.7),
        (2, 2, "P00533", 1210, 134.6),
        (3, 3, "P38398", 1863, 207.0),
        (4, 4, "P13569", 1480, 168.1),
        (5, 5, "P68871", 147, 15.9),
    ]
    c.executemany("INSERT INTO Protein VALUES (?,?,?,?,?)", proteins)

    compounds = [
        (1, "Gefitinib", "CHEMBL939", 2, 10.5),
        (2, "Erlotinib", "CHEMBL426", 2, 8.2),
        (3, "Nutlin-3", "CHEMBL301221", 1, 120.0),
        (4, "VX-770", "CHEMBL1647913", 4, 35.0),
        (5, "Imatinib", "CHEMBL941", 1, 45.0),
    ]
    c.executemany("INSERT INTO Compound VALUES (?,?,?,?,?)", compounds)

    experiments = [
        (1, "EGFR inhibitor dose response", "viability", "A549", "gefitinib dose series"),
        (2, "p53 activation by Nutlin-3", "qPCR", "HCT116", "nutlin-3 time course"),
        (3, "CFTR corrector treatment", "RNA-seq", "CFBE41o-", "VX-770 treatment"),
    ]
    c.executemany("INSERT INTO Experiment VALUES (?,?,?,?,?)", experiments)

    samples = []
    sample_id = 1
    random.seed(123)
    for exp in experiments:
        exp_id = exp[0]
        for g in genes:
            expr = round(random.uniform(-2.0, 5.0), 3)
            samples.append((sample_id, exp_id, g[0], expr))
            sample_id += 1

    c.executemany(
        "INSERT INTO ExpressionSample VALUES (?,?,?,?)",
        samples,
    )

    conn.commit()
    conn.close()
    print(f"✓ Life sciences educational DB created at {path}")


def main():
    _ensure_dir()
    create_nba_db()
    create_nasa_db()
    create_life_sciences_db()
    print("\nAll educational databases created.")
    print("You can now select them in the UI dataset dropdown.")


if __name__ == "__main__":
    main()


