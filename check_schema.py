import duckdb

con = duckdb.connect('fo_database.duckdb')

# list all tables
print("--- tables ---")
print(con.execute("SHOW TABLES").df().to_string(index=False))

# schema of each table
for table in ['exchanges', 'instruments', 'expiries', 'trades']:
    print(f"\n--- {table} schema ---")
    print(con.execute(f"PRAGMA table_info({table})").df().to_string(index=False))

# table row counts
print("\n--- row counts ---")
for table in ['exchanges', 'instruments', 'expiries', 'trades']:
    n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"  {table:15s}: {n:>10,}")

# show sample data (first 5 rows)
for table in ['exchanges', 'instruments', 'expiries', 'trades']:
    print(f"\n--- {table} sample ---")
    print(con.execute(f"SELECT * FROM {table} LIMIT 5").df().to_string(index=False))

con.close()