#!/usr/bin/env python3
"""
Creates a sample Chinook-style SQLite database for offline demo use.
Run: python create_sample_db.py
"""

import sqlite3
import os
import random
from datetime import datetime, timedelta

DB_PATH = "data/chinook.db"


def create():
    os.makedirs("data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.executescript("""
    DROP TABLE IF EXISTS InvoiceLine;
    DROP TABLE IF EXISTS Invoice;
    DROP TABLE IF EXISTS Customer;
    DROP TABLE IF EXISTS Employee;
    DROP TABLE IF EXISTS Track;
    DROP TABLE IF EXISTS Album;
    DROP TABLE IF EXISTS Artist;
    DROP TABLE IF EXISTS Genre;
    DROP TABLE IF EXISTS MediaType;

    CREATE TABLE Genre (
        GenreId   INTEGER PRIMARY KEY,
        Name      TEXT NOT NULL
    );

    CREATE TABLE MediaType (
        MediaTypeId INTEGER PRIMARY KEY,
        Name        TEXT NOT NULL
    );

    CREATE TABLE Artist (
        ArtistId INTEGER PRIMARY KEY,
        Name     TEXT NOT NULL
    );

    CREATE TABLE Album (
        AlbumId  INTEGER PRIMARY KEY,
        Title    TEXT NOT NULL,
        ArtistId INTEGER REFERENCES Artist(ArtistId)
    );

    CREATE TABLE Track (
        TrackId     INTEGER PRIMARY KEY,
        Name        TEXT NOT NULL,
        AlbumId     INTEGER REFERENCES Album(AlbumId),
        MediaTypeId INTEGER REFERENCES MediaType(MediaTypeId),
        GenreId     INTEGER REFERENCES Genre(GenreId),
        Composer    TEXT,
        Milliseconds INTEGER,
        Bytes       INTEGER,
        UnitPrice   REAL DEFAULT 0.99
    );

    CREATE TABLE Employee (
        EmployeeId INTEGER PRIMARY KEY,
        LastName   TEXT, FirstName TEXT,
        Title      TEXT, HireDate  TEXT,
        City       TEXT, State     TEXT,
        Country    TEXT, Email     TEXT
    );

    CREATE TABLE Customer (
        CustomerId   INTEGER PRIMARY KEY,
        FirstName    TEXT, LastName TEXT,
        Company      TEXT,
        City         TEXT, State   TEXT,
        Country      TEXT, Email   TEXT,
        SupportRepId INTEGER REFERENCES Employee(EmployeeId)
    );

    CREATE TABLE Invoice (
        InvoiceId      INTEGER PRIMARY KEY,
        CustomerId     INTEGER REFERENCES Customer(CustomerId),
        InvoiceDate    TEXT,
        BillingCity    TEXT,
        BillingState   TEXT,
        BillingCountry TEXT,
        Total          REAL
    );

    CREATE TABLE InvoiceLine (
        InvoiceLineId INTEGER PRIMARY KEY,
        InvoiceId     INTEGER REFERENCES Invoice(InvoiceId),
        TrackId       INTEGER REFERENCES Track(TrackId),
        UnitPrice     REAL,
        Quantity      INTEGER
    );
    """)

    genres = [
        (1, 'Rock'), (2, 'Jazz'), (3, 'Metal'), (4, 'Alternative & Punk'),
        (5, 'Rock And Roll'), (6, 'Blues'), (7, 'Latin'), (8, 'Reggae'),
        (9, 'Pop'), (10, 'Classical'), (11, 'Hip Hop/Rap'), (12, 'Electronica/Dance'),
    ]
    c.executemany("INSERT INTO Genre VALUES (?,?)", genres)

    media = [
        (1, 'MPEG audio file'), (2, 'Protected AAC audio file'),
        (3, 'Protected MPEG-4 video file'), (4, 'Purchased AAC audio file'),
    ]
    c.executemany("INSERT INTO MediaType VALUES (?,?)", media)

    artists = [
        (1, 'AC/DC'), (2, 'Accept'), (3, 'Aerosmith'), (4, 'Alanis Morissette'),
        (5, 'Alice In Chains'), (6, 'Antônio Carlos Jobim'), (7, 'Apocalyptica'),
        (8, 'Audioslave'), (9, 'The Beatles'), (10, 'Billy Cobham'),
        (11, 'Black Sabbath'), (12, 'Body Count'), (13, 'David Bowie'),
        (14, 'Deftones'), (15, 'Deep Purple'), (16, 'Eric Clapton'),
        (17, 'Faith No More'), (18, 'Foo Fighters'), (19, 'Guns N Roses'),
        (20, 'Iron Maiden'), (21, 'Led Zeppelin'), (22, 'Metallica'),
        (23, 'Nirvana'), (24, 'Pearl Jam'), (25, 'Pink Floyd'),
    ]
    c.executemany("INSERT INTO Artist VALUES (?,?)", artists)

    albums = [
        (1,  'For Those About To Rock',       1),
        (2,  'Let There Be Rock',             1),
        (3,  'Balls to the Wall',             2),
        (4,  'Restless and Wild',             2),
        (5,  'Big Ones',                      3),
        (6,  'Jagged Little Pill',            4),
        (7,  'Facelift',                      5),
        (8,  'Audioslave',                    8),
        (9,  'Out Of Exile',                  8),
        (10, 'Please Please Me',              9),
        (11, 'Abbey Road',                    9),
        (12, 'Let It Be',                     9),
        (13, 'Black Sabbath',                11),
        (14, 'Paranoid',                     11),
        (15, 'Space Oddity',                 13),
        (16, 'The Rise and Fall of Ziggy Stardust', 13),
        (17, 'Deep Purple In Rock',          15),
        (18, 'Machine Head',                 15),
        (19, 'The Cream of Clapton',         16),
        (20, 'Angel Dust',                   17),
        (21, 'The Colour and the Shape',     18),
        (22, 'Appetite for Destruction',     19),
        (23, 'The Number of the Beast',      20),
        (24, 'Led Zeppelin IV',              21),
        (25, 'Houses of the Holy',           21),
        (26, 'Metallica (Black Album)',      22),
        (27, 'Master of Puppets',            22),
        (28, 'Nevermind',                    23),
        (29, 'Ten',                          24),
        (30, 'The Dark Side of the Moon',   25),
    ]
    c.executemany("INSERT INTO Album VALUES (?,?,?)", albums)

    tracks = [
        # AC/DC
        (1,  'For Those About To Rock',        1,  1, 1, 'Angus Young',           343719, 11170334, 0.99),
        (2,  'Put The Finger On You',          1,  1, 1, 'Angus Young',           205662,  6713451, 0.99),
        (3,  'Let\'s Get It Up',               1,  1, 1, 'Angus Young',           233926,  7636561, 0.99),
        (4,  'Evil Walks',                     1,  1, 1, 'Angus Young',           263497,  8611245, 0.99),
        (5,  'Whole Lotta Rosie',              2,  1, 1, 'Angus Young',           323327, 10552051, 0.99),
        (6,  'Let There Be Rock',              2,  1, 1, 'Angus Young',           426427, 13953592, 0.99),
        # Accept
        (7,  'Balls to the Wall',              3,  2, 3, 'U. Dirkschneider',      342562,  5510424, 0.99),
        (8,  'Fast As a Shark',                4,  2, 3, 'F. Baltes',             230619,  3990994, 0.99),
        (9,  'Restless and Wild',              4,  2, 3, 'F. Baltes',             252051,  4011370, 0.99),
        # Aerosmith
        (10, 'Walk On Water',                  5,  1, 1, 'Steven Tyler',          295680,  9719579, 0.99),
        (11, 'Love In An Elevator',            5,  1, 1, 'Steven Tyler',          321828, 10552051, 0.99),
        (12, 'Dude (Looks Like A Lady)',        5,  1, 1, 'Steven Tyler',          264855,  8679940, 0.99),
        # Alanis Morissette
        (13, 'All I Really Want',              6,  1, 4, 'Alanis Morissette',     284891,  9375567, 0.99),
        (14, 'You Oughta Know',                6,  1, 4, 'Alanis Morissette',     249234,  8196916, 0.99),
        (15, 'Hand In My Pocket',              6,  1, 4, 'Alanis Morissette',     221570,  7286305, 0.99),
        (16, 'Ironic',                         6,  1, 4, 'Alanis Morissette',     229825,  7542423, 0.99),
        # Alice In Chains
        (17, 'We Die Young',                   7,  1, 3, 'Jerry Cantrell',        152084,  4925362, 0.99),
        (18, 'Man In The Box',                 7,  1, 3, 'Jerry Cantrell',        286641,  9310272, 0.99),
        (19, 'Sea Of Sorrow',                  7,  1, 3, 'Jerry Cantrell',        349831, 11316328, 0.99),
        # Audioslave
        (20, 'Cochise',                        8,  1, 1, 'Audioslave',            222380,  5339931, 0.99),
        (21, 'Show Me How to Live',            8,  1, 1, 'Audioslave',            277890,  6672176, 0.99),
        (22, 'Like a Stone',                   8,  1, 1, 'Audioslave',            294034,  7059624, 0.99),
        (23, 'Be Yourself',                    9,  1, 1, 'Audioslave',            313674,  7508176, 0.99),
        # Beatles
        (24, 'I Saw Her Standing There',      10,  1, 1, 'Lennon & McCartney',    173640,  5596748, 0.99),
        (25, 'Love Me Do',                    10,  1, 1, 'Lennon & McCartney',    143157,  4498519, 0.99),
        (26, 'Come Together',                 11,  1, 1, 'John Lennon',           259947,  8338901, 0.99),
        (27, 'Something',                     11,  1, 1, 'George Harrison',       182929,  5887735, 0.99),
        (28, 'Here Comes the Sun',            11,  1, 1, 'George Harrison',       185734,  5959879, 0.99),
        (29, 'Let It Be',                     12,  1, 1, 'Lennon & McCartney',    243026,  7900451, 0.99),
        # Black Sabbath
        (30, 'Black Sabbath',                 13,  1, 3, 'Tony Iommi',            382066, 12368319, 0.99),
        (31, 'The Wizard',                    13,  1, 3, 'Tony Iommi',            264829,  8646659, 0.99),
        (32, 'Paranoid',                      14,  1, 3, 'Tony Iommi',            172890,  5570378, 0.99),
        (33, 'Iron Man',                      14,  1, 3, 'Tony Iommi',            355639, 11567872, 0.99),
        # David Bowie
        (34, 'Space Oddity',                  15,  1, 1, 'David Bowie',           315347, 10185807, 0.99),
        (35, 'Starman',                       16,  1, 1, 'David Bowie',           254266,  8231120, 0.99),
        (36, 'Ziggy Stardust',                16,  1, 1, 'David Bowie',           195218,  6349555, 0.99),
        # Deep Purple
        (37, 'Speed King',                    17,  1, 3, 'Deep Purple',           265000,  8500000, 0.99),
        (38, 'Child in Time',                 17,  1, 3, 'Deep Purple',           620000, 19800000, 0.99),
        (39, 'Smoke on the Water',            18,  1, 3, 'Deep Purple',           333000, 10600000, 0.99),
        (40, 'Highway Star',                  18,  1, 3, 'Deep Purple',           368000, 11700000, 0.99),
        # Foo Fighters
        (41, 'Everlong',                      21,  1, 1, 'Dave Grohl',            250512,  8039829, 0.99),
        (42, 'Best of You',                   21,  1, 1, 'Dave Grohl',            255900,  8162423, 0.99),
        (43, 'The Pretender',                 21,  1, 1, 'Dave Grohl',            269000,  8654523, 0.99),
        # Guns N Roses
        (44, 'Welcome to the Jungle',         22,  1, 1, 'Axl Rose',             270000,  8620923, 0.99),
        (45, 'Sweet Child O Mine',            22,  1, 1, 'Axl Rose',             356169, 11432828, 0.99),
        (46, 'Paradise City',                 22,  1, 1, 'Axl Rose',             407940, 13074593, 0.99),
        # Iron Maiden
        (47, 'The Number of the Beast',       23,  1, 3, 'Steve Harris',         292855,  9367967, 0.99),
        (48, 'Run to the Hills',              23,  1, 3, 'Steve Harris',         229854,  7484567, 0.99),
        # Led Zeppelin
        (49, 'Black Dog',                     24,  1, 1, 'Jimmy Page',           296300,  9597319, 0.99),
        (50, 'Rock and Roll',                 24,  1, 1, 'Jimmy Page',           220456,  7056432, 0.99),
        (51, 'Stairway to Heaven',            24,  1, 1, 'Jimmy Page',           482800, 15386560, 0.99),
        (52, 'The Song Remains the Same',     25,  1, 1, 'Jimmy Page',           328000, 10486423, 0.99),
        # Metallica
        (53, 'Enter Sandman',                 26,  1, 3, 'Metallica',            332000, 10609398, 0.99),
        (54, 'The Unforgiven',                26,  1, 3, 'Metallica',            386002, 12392818, 0.99),
        (55, 'Nothing Else Matters',          26,  1, 3, 'Metallica',            388306, 12477234, 0.99),
        (56, 'Master of Puppets',             27,  1, 3, 'Metallica',            515239, 16456007, 0.99),
        (57, 'Battery',                       27,  1, 3, 'Metallica',            312691, 10055959, 0.99),
        # Nirvana
        (58, 'Smells Like Teen Spirit',       28,  1, 4, 'Kurt Cobain',          301920,  9705733, 0.99),
        (59, 'Come as You Are',               28,  1, 4, 'Kurt Cobain',          219210,  7119884, 0.99),
        (60, 'Lithium',                       28,  1, 4, 'Kurt Cobain',          256183,  8370547, 0.99),
        # Pearl Jam
        (61, 'Alive',                         29,  1, 1, 'Eddie Vedder',         343000, 11062300, 0.99),
        (62, 'Even Flow',                     29,  1, 1, 'Eddie Vedder',         294200,  9486200, 0.99),
        (63, 'Black',                         29,  1, 1, 'Eddie Vedder',         344800, 11123000, 0.99),
        # Pink Floyd
        (64, 'Money',                         30,  1, 1, 'Roger Waters',         382900, 12286900, 0.99),
        (65, 'Time',                          30,  1, 1, 'Roger Waters',         413000, 13246100, 0.99),
        (66, 'The Great Gig in the Sky',      30,  1, 1, 'Roger Waters',         282000,  9054200, 0.99),
    ]
    c.executemany("INSERT INTO Track VALUES (?,?,?,?,?,?,?,?,?)", tracks)

    employees = [
        (1, 'Adams',   'Andrew',   'General Manager',      '2002-08-14', 'Edmonton', 'AB', 'Canada', 'andrew@chinookcorp.com'),
        (2, 'Edwards', 'Nancy',    'Sales Manager',         '2002-05-01', 'Calgary',  'AB', 'Canada', 'nancy@chinookcorp.com'),
        (3, 'Peacock', 'Jane',     'Sales Support Agent',   '2002-04-01', 'Calgary',  'AB', 'Canada', 'jane@chinookcorp.com'),
        (4, 'Park',    'Margaret', 'Sales Support Agent',   '2003-05-03', 'Calgary',  'AB', 'Canada', 'margaret@chinookcorp.com'),
        (5, 'Johnson', 'Steve',    'Sales Support Agent',   '2003-10-17', 'Calgary',  'AB', 'Canada', 'steve@chinookcorp.com'),
    ]
    c.executemany("INSERT INTO Employee VALUES (?,?,?,?,?,?,?,?,?)", employees)

    customers = [
        (1,  'Luís',       'Gonçalves', 'Embraer S.A.',          'São José dos Campos', 'SP', 'Brazil',         'luisg@embraer.com.br',    3),
        (2,  'Leonie',     'Köhler',    None,                     'Stuttgart',           None, 'Germany',         'leonekohler@surfeu.de',    5),
        (3,  'François',   'Tremblay',  None,                     'Montréal',            'QC', 'Canada',          'ftremblay@gmail.com',      3),
        (4,  'Bjørn',      'Hansen',    None,                     'Oslo',                None, 'Norway',          'bjorn.hansen@yahoo.no',    4),
        (5,  'František',  'Wichterlová','JetBrains s.r.o.',      'Prague',              None, 'Czech Republic',  'frantisekw@jetbrains.com', 4),
        (6,  'Helena',     'Holý',      None,                     'Prague',              None, 'Czech Republic',  'hholy@gmail.com',          5),
        (7,  'Astrid',     'Gruber',    None,                     'Vienna',              None, 'Austria',         'astrid.gruber@apple.at',   5),
        (8,  'Daan',       'Peeters',   None,                     'Brussels',            None, 'Belgium',         'daan_peeters@apple.be',    4),
        (9,  'Kara',       'Nielsen',   None,                     'Copenhagen',          None, 'Denmark',         'kara.nielsen@jubii.dk',    4),
        (10, 'Eduardo',    'Martins',   'Woodstock Discos',       'São Paulo',           'SP', 'Brazil',          'eduardo@woodstock.com.br', 4),
        (11, 'Alexandre',  'Rocha',     'Banco do Brasil S.A.',   'São Paulo',           'SP', 'Brazil',          'alero@uol.com.br',         5),
        (12, 'Roberto',    'Almeida',   'Riotur',                 'Rio de Janeiro',      'RJ', 'Brazil',          'roberto.almeida@riotur.com.br', 3),
        (13, 'Fernanda',   'Ramos',     None,                     'Brasília',            'DF', 'Brazil',          'fernadaramos4@uol.com.br', 4),
        (14, 'Mark',       'Philips',   'Telus',                  'Calgary',             'AB', 'Canada',          'mphilips12@shaw.ca',       5),
        (15, 'Jennifer',   'Peterson',  'Rogers Canada',          'Vancouver',           'BC', 'Canada',          'jenniferp@rogers.ca',      3),
        (16, 'Frank',      'Harris',    'Google Inc.',            'Mountain View',       'CA', 'USA',             'fharris@google.com',       4),
        (17, 'Jack',       'Smith',     'Microsoft Corporation',  'Redmond',             'WA', 'USA',             'jacksmith@microsoft.com',  5),
        (18, 'Michelle',   'Brooks',    None,                     'New York',            'NY', 'USA',             'michelleb@aol.com',        3),
        (19, 'Tim',        'Goyer',     'Apple Inc.',             'Cupertino',           'CA', 'USA',             'tgoyer@apple.com',         3),
        (20, 'Dan',        'Miller',    None,                     'Mountain View',       'CA', 'USA',             'dmiller@comcast.com',      4),
        (21, 'Kathy',      'Chase',     None,                     'Reno',                'NV', 'USA',             'kachase@comcast.com',      5),
        (22, 'Heather',    'Leacock',   None,                     'Winnipeg',            'MB', 'Canada',          'hleacock@gmail.com',       4),
        (23, 'John',       'Gordon',    None,                     'Edinburgh',           None, 'United Kingdom',  'johngordon22@yahoo.co.uk', 3),
        (24, 'Frank',      'Ralston',   None,                     'Chicago',             'IL', 'USA',             'fralston@gmail.com',       3),
        (25, 'Victor',     'Stevens',   None,                     'Madison',             'WI', 'USA',             'vstevens@yahoo.com',       5),
    ]
    c.executemany("INSERT INTO Customer VALUES (?,?,?,?,?,?,?,?,?)", customers)

    # Generate invoices with realistic date spread
    random.seed(42)
    invoice_id = 1
    line_id = 1
    track_ids = [t[0] for t in tracks]
    start_date = datetime(2021, 1, 1)

    for customer_id in range(1, 26):
        num_invoices = random.randint(3, 8)
        for _ in range(num_invoices):
            days_offset = random.randint(0, 1095)
            inv_date = (start_date + timedelta(days=days_offset)).strftime('%Y-%m-%d')
            cust = next(cu for cu in customers if cu[0] == customer_id)
            city = cust[4]; state = cust[5] or ''; country = cust[6]

            num_lines = random.randint(1, 6)
            chosen = random.sample(track_ids, min(num_lines, len(track_ids)))
            total = round(len(chosen) * 0.99, 2)

            c.execute(
                "INSERT INTO Invoice VALUES (?,?,?,?,?,?,?)",
                (invoice_id, customer_id, inv_date, city, state, country, total)
            )
            for tid in chosen:
                c.execute(
                    "INSERT INTO InvoiceLine VALUES (?,?,?,?,?)",
                    (line_id, invoice_id, tid, 0.99, 1)
                )
                line_id += 1
            invoice_id += 1

    conn.commit()
    conn.close()

    print(f"\n✓ Database created at {DB_PATH}")
    print(f"  {len(genres)} genres  |  {len(artists)} artists  |  {len(albums)} albums  |  {len(tracks)} tracks")
    print(f"  {len(customers)} customers  |  {invoice_id - 1} invoices  |  {line_id - 1} invoice lines")
    print("\nTry these queries:")
    print("  - Top 10 artists by number of tracks")
    print("  - Total revenue by country")
    print("  - Best selling genres")
    print("  - Monthly revenue trend")
    print("  - Longest tracks with their albums\n")


if __name__ == '__main__':
    create()
