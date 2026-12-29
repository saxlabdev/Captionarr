"""Numbered changes to the database, each as ``(up, down)``. Never edit one that was released; add the next."""

IDENTITIES = (
    (
        """CREATE TABLE item (
            id INTEGER PRIMARY KEY AUTOINCREMENT, work TEXT, season INTEGER, episode TEXT, created REAL NOT NULL
        ) STRICT""",
        """CREATE TABLE external_id (
            provider TEXT NOT NULL, value TEXT NOT NULL, item INTEGER NOT NULL REFERENCES item (id),
            PRIMARY KEY (provider, value), UNIQUE (item, provider)
        ) STRICT""",
        """CREATE TABLE cut (
            id INTEGER PRIMARY KEY AUTOINCREMENT, item INTEGER NOT NULL REFERENCES item (id),
            fingerprint TEXT NOT NULL, marks TEXT NOT NULL, created REAL NOT NULL
        ) STRICT""",
        "CREATE INDEX cut_fingerprint ON cut (fingerprint)",
        """CREATE TABLE source (
            id INTEGER PRIMARY KEY AUTOINCREMENT, cut INTEGER NOT NULL REFERENCES cut (id), created REAL NOT NULL
        ) STRICT""",
        "CREATE INDEX source_cut ON source (cut)",
        """CREATE TABLE recording (
            id INTEGER PRIMARY KEY AUTOINCREMENT, item INTEGER NOT NULL REFERENCES item (id),
            fingerprint TEXT NOT NULL, channels INTEGER NOT NULL, created REAL NOT NULL, UNIQUE (item, fingerprint)
        ) STRICT""",
        """CREATE TABLE track (
            source INTEGER NOT NULL REFERENCES source (id), position INTEGER NOT NULL,
            recording INTEGER NOT NULL REFERENCES recording (id), language TEXT,
            offset REAL NOT NULL, marks TEXT NOT NULL,
            PRIMARY KEY (source, position)
        ) STRICT""",
        "CREATE INDEX track_recording ON track (recording)",
        """CREATE TABLE sighting (
            id INTEGER PRIMARY KEY AUTOINCREMENT, path BLOB NOT NULL, source INTEGER NOT NULL REFERENCES source (id),
            since REAL NOT NULL, until REAL
        ) STRICT""",
        "CREATE UNIQUE INDEX sighting_now ON sighting (path) WHERE until IS NULL",
        """CREATE TABLE verdict (
            id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER NOT NULL REFERENCES recording (id),
            b INTEGER NOT NULL REFERENCES recording (id),
            answer TEXT NOT NULL CHECK (answer IN ('same', 'other', 'unknown')),
            given_by TEXT NOT NULL, evidence TEXT, created REAL NOT NULL, CHECK (a < b)
        ) STRICT""",
        """CREATE TABLE choice (
            id INTEGER PRIMARY KEY AUTOINCREMENT, item INTEGER NOT NULL REFERENCES item (id),
            recording INTEGER NOT NULL REFERENCES recording (id), given_by TEXT NOT NULL, created REAL NOT NULL
        ) STRICT""",
    ),
    tuple(
        f"DROP TABLE {t}"
        for t in ("choice", "verdict", "sighting", "track", "recording", "source", "cut", "external_id", "item")
    ),
)


def _fixed(table: str, key: str) -> tuple[str, ...]:
    """Triggers that keep every row of a table as it was written. ``INSERT OR REPLACE`` needs one of its own."""
    refuse = f"BEGIN SELECT RAISE(ABORT, '{table} never changes'); END"
    known = f"WHEN EXISTS (SELECT 1 FROM {table} WHERE {key})"
    return (
        f"CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table} {refuse}",
        f"CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table} {refuse}",
        f"CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table} {known} {refuse}",
    )


# A run is written before the call and a transcript after it, so a run without a transcript never finished.
WORDS = (
    (
        """CREATE TABLE run (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source INTEGER NOT NULL, position INTEGER NOT NULL,
            offset REAL NOT NULL, request TEXT NOT NULL, identity TEXT, created REAL NOT NULL,
            FOREIGN KEY (source, position) REFERENCES track (source, position)
        ) STRICT""",
        "CREATE INDEX run_identity ON run (identity)",
        """CREATE TABLE transcript (
            id INTEGER PRIMARY KEY AUTOINCREMENT, run INTEGER NOT NULL UNIQUE REFERENCES run (id),
            chunks INTEGER, words INTEGER NOT NULL, created REAL NOT NULL
        ) STRICT""",
        """CREATE TABLE chunk (
            transcript INTEGER NOT NULL REFERENCES transcript (id), n INTEGER NOT NULL,
            start REAL NOT NULL, "end" REAL NOT NULL, PRIMARY KEY (transcript, n)
        ) STRICT""",
        """CREATE TABLE word (
            transcript INTEGER NOT NULL REFERENCES transcript (id), n INTEGER NOT NULL, text TEXT NOT NULL,
            start REAL, "end" REAL, confidence REAL, chunk INTEGER, PRIMARY KEY (transcript, n),
            FOREIGN KEY (transcript, chunk) REFERENCES chunk (transcript, n)
        ) STRICT""",
        *_fixed("run", "id = NEW.id"),
        *_fixed("transcript", "id = NEW.id OR run = NEW.run"),
        *_fixed("chunk", "transcript = NEW.transcript AND n = NEW.n"),
        *_fixed("word", "transcript = NEW.transcript AND n = NEW.n"),
        """CREATE TRIGGER chunk_no_more BEFORE INSERT ON chunk
            WHEN NEW.n NOT BETWEEN 0 AND (SELECT coalesce(chunks, 0) FROM transcript WHERE id = NEW.transcript) - 1
            BEGIN SELECT RAISE(ABORT, 'chunk never changes'); END""",
        """CREATE TRIGGER word_no_more BEFORE INSERT ON word
            WHEN NEW.n NOT BETWEEN 0 AND (SELECT words FROM transcript WHERE id = NEW.transcript) - 1
            BEGIN SELECT RAISE(ABORT, 'word never changes'); END""",
    ),
    tuple(f"DROP TABLE {t}" for t in ("word", "chunk", "transcript", "run")),
)

JOBS = (
    (
        """CREATE TABLE job (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_key TEXT NOT NULL,
            item INTEGER NOT NULL REFERENCES item (id),
            recording INTEGER NOT NULL REFERENCES recording (id),
            action TEXT NOT NULL,
            desired_revision TEXT NOT NULL,
            fence INTEGER NOT NULL,
            state TEXT NOT NULL CHECK (state IN
                ('queued', 'claimed', 'paused', 'done', 'cancelled', 'superseded', 'failed')),
            attempt INTEGER NOT NULL DEFAULT 0,
            worker TEXT,
            claimed REAL,
            lease_until REAL,
            created REAL NOT NULL,
            updated REAL NOT NULL,
            evidence TEXT,
            UNIQUE (item, recording, action, fence)
        ) STRICT""",
        "CREATE INDEX job_request_key ON job (request_key, id)",
        "CREATE INDEX job_queue ON job (state, created)",
        """CREATE TABLE job_lane (
            item INTEGER NOT NULL REFERENCES item (id),
            recording INTEGER NOT NULL REFERENCES recording (id),
            action TEXT NOT NULL,
            fence INTEGER NOT NULL,
            active_job INTEGER REFERENCES job (id),
            desired_revision TEXT,
            PRIMARY KEY (item, recording, action)
        ) STRICT""",
        """CREATE TABLE job_event (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job INTEGER NOT NULL REFERENCES job (id),
            at REAL NOT NULL,
            kind TEXT NOT NULL,
            worker TEXT,
            fence INTEGER,
            detail TEXT
        ) STRICT""",
        """CREATE TABLE publication (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job INTEGER NOT NULL REFERENCES job (id),
            item INTEGER NOT NULL REFERENCES item (id),
            recording INTEGER NOT NULL REFERENCES recording (id),
            destination TEXT NOT NULL,
            attempt INTEGER NOT NULL,
            generation INTEGER NOT NULL,
            worker TEXT NOT NULL,
            requested REAL NOT NULL,
            UNIQUE (destination, generation)
        ) STRICT""",
    ),
    tuple(f"DROP TABLE {t}" for t in ("publication", "job_event", "job_lane", "job")),
)

DELIVERY = (
    (
        """CREATE TABLE delivery (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            publication INTEGER NOT NULL UNIQUE REFERENCES publication (id),
            destination TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN
                ('pending', 'staged', 'swapped', 'verified', 'abandoned', 'failed', 'unresolved')),
            prior_digest TEXT,
            intended_digest TEXT NOT NULL,
            installed_digest TEXT,
            marker TEXT,
            created REAL NOT NULL,
            updated REAL NOT NULL
        ) STRICT""",
        "CREATE INDEX delivery_destination ON delivery (destination)",
        "CREATE INDEX delivery_state ON delivery (state)",
    ),
    ("DROP TABLE delivery",),
)

# Only a verified delivery can authorize reuse. A digest can serve multiple generations.
EXPORTS = (
    ("CREATE TABLE export_copy (digest TEXT PRIMARY KEY, data BLOB NOT NULL) STRICT",),
    ("DROP TABLE export_copy",),
)

# What was heard in one piece of a run, kept at once, so that a stopped run goes on at the next piece. No words is an
# answer too. Bounds are samples, and ``sound`` is the digest of exactly what the recogniser was given.
PIECES = (
    (
        """CREATE TABLE piece (
            run INTEGER NOT NULL REFERENCES run (id), n INTEGER NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL,
            sound TEXT NOT NULL, words TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY (run, n)
        ) STRICT""",
        *_fixed("piece", "run = NEW.run AND n = NEW.n"),
    ),
    ("DROP TABLE piece",),
)

# How a doubtful place was settled. ``question`` is everything the chooser was shown, with the heard text and all the
# candidates; ``text`` is what these words are to be read as, which is the heard text unless the result is "replaced".
DECISIONS = (
    (
        """CREATE TABLE decision (
            id INTEGER PRIMARY KEY, transcript INTEGER NOT NULL REFERENCES transcript (id),
            first INTEGER NOT NULL, last INTEGER NOT NULL, question TEXT NOT NULL, chooser TEXT,
            result TEXT NOT NULL CHECK (result IN ('replaced', 'kept', 'refused', 'unavailable', 'no_chooser')),
            text TEXT NOT NULL, why TEXT NOT NULL, created REAL NOT NULL
        ) STRICT""",
        "CREATE INDEX decision_transcript ON decision (transcript, first)",
        *_fixed("decision", "id = NEW.id"),
    ),
    ("DROP TABLE decision",),
)

VIDEOS = (
    (
        "ALTER TABLE delivery ADD COLUMN source_ref INTEGER",
        "ALTER TABLE delivery ADD COLUMN source_path BLOB",
        "ALTER TABLE delivery ADD COLUMN source_blocks BLOB",
    ),
    (
        "ALTER TABLE delivery DROP COLUMN source_blocks",
        "ALTER TABLE delivery DROP COLUMN source_path",
        "ALTER TABLE delivery DROP COLUMN source_ref",
    ),
)

# How sure the recogniser was of each passage of a piece. NULL means that it did not say, as in every older row.
SIGNALS = (("ALTER TABLE piece ADD COLUMN signals TEXT",), ("ALTER TABLE piece DROP COLUMN signals",))

# The limits at which the recogniser gave up on an answer for this piece. NULL means that it did not say.
LIMITS = (("ALTER TABLE piece ADD COLUMN limits TEXT",), ("ALTER TABLE piece DROP COLUMN limits",))

# How long each word of the piece is quiet at its beginning, in seconds. NULL means that nobody measured it.
SILENCE = (("ALTER TABLE piece ADD COLUMN silence TEXT",), ("ALTER TABLE piece DROP COLUMN silence",))

# Personal spellings, as a history: the newest row of a name or term in a scope counts, and one without text takes the
# choice back. They are private and never part of a glossary release.
SPELLINGS = (
    (
        """CREATE TABLE spelling_choice (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, term TEXT,
            franchise TEXT, series TEXT, season INTEGER, community_slug TEXT, text TEXT, created REAL NOT NULL,
            CHECK ((name IS NULL) <> (term IS NULL)),
            CHECK (coalesce(franchise, series, community_slug) IS NOT NULL)
        ) STRICT""",
        *_fixed("spelling_choice", "id = NEW.id"),
    ),
    ("DROP TABLE spelling_choice",),
)

# The signs and lyrics that were read from a translated track of a source, as JSON, and how many lines were not taken.
SIGN_SETS = (
    (
        """CREATE TABLE sign_set (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source INTEGER NOT NULL REFERENCES source (id),
            stream INTEGER NOT NULL, lines TEXT NOT NULL, not_taken TEXT NOT NULL, created REAL NOT NULL,
            UNIQUE (source, stream, lines, not_taken)
        ) STRICT""",
        *_fixed("sign_set", "id = NEW.id"),
    ),
    ("DROP TABLE sign_set",),
)

# The folders of the operator, their videos as they were last seen, and which show an item belongs to. ``file`` holds
# what can be found out again; what a person answered is in ``wanted``, as a history: the newest row counts.
LIBRARY = (
    (
        """CREATE TABLE root (
            id INTEGER PRIMARY KEY AUTOINCREMENT, path BLOB NOT NULL UNIQUE,
            kind TEXT NOT NULL CHECK (kind IN ('anime', 'mixed')), created REAL NOT NULL
        ) STRICT""",
        """CREATE TABLE show (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, year INTEGER, created REAL NOT NULL
        ) STRICT""",
        """CREATE TABLE show_id (
            provider TEXT NOT NULL, value TEXT NOT NULL, show INTEGER NOT NULL REFERENCES show (id),
            PRIMARY KEY (provider, value), UNIQUE (show, provider)
        ) STRICT""",
        "ALTER TABLE item ADD COLUMN show INTEGER REFERENCES show (id)",
        "CREATE UNIQUE INDEX item_show ON item (show, coalesce(season, -1), episode) WHERE show IS NOT NULL",
        """CREATE TABLE wanted (
            id INTEGER PRIMARY KEY AUTOINCREMENT, show INTEGER REFERENCES show (id), item INTEGER REFERENCES item (id),
            answer TEXT NOT NULL CHECK (answer IN ('belongs', 'on', 'off', 'open')), given_by TEXT NOT NULL,
            created REAL NOT NULL, CHECK ((show IS NULL) <> (item IS NULL))
        ) STRICT""",
        *_fixed("wanted", "id = NEW.id"),
        """CREATE TABLE file (
            path BLOB PRIMARY KEY, root INTEGER NOT NULL REFERENCES root (id), size INTEGER NOT NULL,
            changed INTEGER NOT NULL, beside TEXT NOT NULL, since REAL NOT NULL, unclear TEXT,
            show INTEGER REFERENCES show (id), season INTEGER, episode TEXT, kind TEXT,
            item INTEGER REFERENCES item (id), state TEXT, reason TEXT
        ) STRICT""",
    ),
    (
        "DROP TABLE file", "DROP TABLE wanted", "DROP INDEX item_show", "ALTER TABLE item DROP COLUMN show",
        "DROP TABLE show_id", "DROP TABLE show", "DROP TABLE root",
    ),
)  # fmt: skip

# What the services of decision 0015 said about a show. ``asked`` is the last answer: with which numbers, for which
# episodes, and to which entries of the other service it leads. ``service_rest`` is until when a service is left alone.
SHOW_NAMES = (
    (
        """CREATE TABLE asked (
            show INTEGER NOT NULL REFERENCES show (id), service TEXT NOT NULL, by TEXT NOT NULL,
            episodes TEXT NOT NULL, answer TEXT NOT NULL CHECK (answer IN ('found', 'none', 'unknown', 'two_answers')),
            leads TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY (show, service)
        ) STRICT""",
        """CREATE TABLE show_name (
            id INTEGER PRIMARY KEY, show INTEGER NOT NULL REFERENCES show (id), service TEXT NOT NULL,
            entry TEXT NOT NULL, text TEXT NOT NULL, created REAL NOT NULL, UNIQUE (show, service, entry, text)
        ) STRICT""",
        "CREATE TABLE service_rest (service TEXT PRIMARY KEY, until REAL NOT NULL) STRICT",
    ),
    ("DROP TABLE service_rest", "DROP TABLE show_name", "DROP TABLE asked"),
)

# What a person said about videos whose names are unclear. ``unnamed`` gives each a number, and another file at the same
# path a new one. ``named`` is a history like ``wanted``: the newest row counts.
NAMES = (
    (
        """CREATE TABLE unnamed (
            id INTEGER PRIMARY KEY AUTOINCREMENT, path BLOB NOT NULL, size INTEGER NOT NULL, changed INTEGER NOT NULL,
            unclear TEXT NOT NULL, UNIQUE (path, size, changed)
        ) STRICT""",
        """INSERT INTO unnamed (path, size, changed, unclear) SELECT path, size, changed, unclear FROM file
            WHERE unclear IN ('which_episode', 'which_show') ORDER BY path""",
        """CREATE TABLE named (
            id INTEGER PRIMARY KEY AUTOINCREMENT, unnamed INTEGER NOT NULL REFERENCES unnamed (id),
            answer TEXT NOT NULL CHECK (answer IN ('is', 'off', 'open')), show INTEGER REFERENCES show (id),
            season INTEGER, episode TEXT, given_by TEXT NOT NULL, created REAL NOT NULL,
            CHECK ((answer = 'is') = (show IS NOT NULL) AND (show IS NULL) = (episode IS NULL))
        ) STRICT""",
        "CREATE INDEX named_unnamed ON named (unnamed)",
        *_fixed("named", "id = NEW.id"),
    ),
    (  # an older version knows nothing of the answers, so these videos ask again
        """UPDATE file SET show = NULL, season = NULL, episode = NULL, item = NULL, state = NULL, reason = NULL,
            unclear = (SELECT unclear FROM unnamed u
                WHERE (u.path, u.size, u.changed) = (file.path, file.size, file.changed))
            WHERE EXISTS (SELECT 1 FROM unnamed u JOIN named n
                ON n.id = (SELECT max(id) FROM named WHERE unnamed = u.id) AND n.answer <> 'open'
                WHERE (u.path, u.size, u.changed) = (file.path, file.size, file.changed))""",
        "UPDATE file SET item = NULL, state = NULL, reason = NULL WHERE reason = 'two_videos'",
        "DROP TABLE named", "DROP TABLE unnamed",
    ),
)  # fmt: skip

# What a person said about the library as a whole, a history like ``wanted``, and how each sample ended.
ORDERS = (
    (
        """CREATE TABLE library_order (
            id INTEGER PRIMARY KEY AUTOINCREMENT, answer TEXT NOT NULL CHECK (answer IN ('sample', 'all', 'stop')),
            show INTEGER REFERENCES show (id), given_by TEXT NOT NULL, created REAL NOT NULL,
            CHECK (show IS NULL OR answer = 'sample')
        ) STRICT""",
        """CREATE TABLE library_order_end (
            library_order INTEGER PRIMARY KEY REFERENCES library_order (id),
            result TEXT NOT NULL CHECK (result IN ('done', 'nothing_ready', 'failed')),
            item INTEGER REFERENCES item (id), created REAL NOT NULL, CHECK ((item IS NOT NULL) = (result = 'done'))
        ) STRICT""",
        *_fixed("library_order", "id = NEW.id"),
        *_fixed("library_order_end", "library_order = NEW.library_order"),
    ),
    ("DROP TABLE library_order_end", "DROP TABLE library_order"),
)

# What a file says about its sounds, as JSON, where a person has to choose one or did. Nobody else reads the video for it.
# So those that were read before are read again.
SOUNDS = (
    (
        "ALTER TABLE file ADD COLUMN sounds TEXT",
        """UPDATE file SET state = NULL, reason = NULL
            WHERE reason IN ('performance_unknown', 'audio_unclear', 'chosen_dub_missing')
            OR item IN (SELECT item FROM choice)""",
    ),
    ("ALTER TABLE file DROP COLUMN sounds",),
)

# A choice of sound that was taken back. An older version knows only choices, so there the item keeps none.
UNDONE = (
    (
        """CREATE TABLE choice_undone (
            choice INTEGER PRIMARY KEY REFERENCES choice (id), given_by TEXT NOT NULL, created REAL NOT NULL
        ) STRICT""",
    ),
    (
        """CREATE TEMP TABLE without AS SELECT item FROM choice
            GROUP BY item HAVING max(id) IN (SELECT choice FROM choice_undone)""",
        "DROP TABLE choice_undone",
        "DELETE FROM choice WHERE item IN (SELECT item FROM without)",
        "DROP TABLE without",
    ),
)

# The folders that a page may add to the library. The worker notes them, because the web interface sees no videos.
OFFERED = (("CREATE TABLE offered (id INTEGER PRIMARY KEY AUTOINCREMENT, path BLOB NOT NULL UNIQUE) STRICT",),
           ("DROP TABLE offered",))  # fmt: skip

# A personal choice that a name is not used for its show. An older version knows only spellings, so there it is one: the
# name as it was found.
LEFT_OUT = (("CREATE TABLE left_out (choice INTEGER PRIMARY KEY REFERENCES spelling_choice (id)) STRICT",),
            ("DROP TABLE left_out",))  # fmt: skip

# What was asked of a service that costs money, before it is sent. ``held`` is the most that it can cost and counts until
# there is a ``cost``. Without an ``answer`` it is not known whether it was billed, unless the cost is 0.
PAID = (
    (
        """CREATE TABLE paid_request (
            id INTEGER PRIMARY KEY AUTOINCREMENT, transcript INTEGER NOT NULL REFERENCES transcript (id),
            model TEXT NOT NULL, question TEXT NOT NULL, held REAL NOT NULL CHECK (held > 0),
            cost REAL CHECK (cost >= 0), answer TEXT, created REAL NOT NULL
        ) STRICT""",
        "CREATE INDEX paid_request_transcript ON paid_request (transcript)",
        "CREATE INDEX paid_request_created ON paid_request (created)",
    ),
    ("DROP TABLE paid_request",),
)

MIGRATIONS = (
    IDENTITIES, WORDS, JOBS, DELIVERY, EXPORTS, PIECES, DECISIONS, VIDEOS, SIGNALS, LIMITS, SPELLINGS, SILENCE,
    SIGN_SETS, LIBRARY, SHOW_NAMES, NAMES, ORDERS, SOUNDS, UNDONE, OFFERED, PAID, LEFT_OUT,
)  # fmt: skip
