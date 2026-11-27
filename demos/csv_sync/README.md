# Local CSV to system integration demonstration

This demonstration transfers a CSV export into a real local HTTP destination
backed by SQLite. It validates fields, preserves records by stable source ID,
detects unchanged replay and conflicting changes, and writes a per-row report.
It uses only synthetic data and binds the destination to `127.0.0.1`. It is not
a production connector: no authentication, encryption, real provider, customer
data, automatic retry, or deployment is included.

Run the complete demonstration and acceptance check with Python 3:

```sh
python3 demos/csv_sync/verify.py
```

The check creates five test records in a temporary CSV, starts the real local
destination, transfers and replays them, tests a conflicting ID and invalid
row, stops the service, and restarts it to demonstrate controlled recovery.
The temporary data is removed after the process exits.

To operate manually, start the destination with `python3 demos/csv_sync/sync.py
serve --db /tmp/sync-target.sqlite --port 0`. It prints its chosen port. Prepare
a CSV with headers `source_id,name,contact,request` and caller-supplied
synthetic rows, then run:

```sh
python3 demos/csv_sync/sync.py sync --file /tmp/source.csv --destination http://127.0.0.1:PORT/records --report /tmp/sync-report.json
```

Replace `PORT` with the printed value. Inspect the JSON report. A 409 conflict
requires review; it is never silently overwritten. Network errors and
unexpected responses are `outcome_unknown`, since they cannot prove whether a
write occurred. Reconcile the destination first. For this specific local
destination, exact replay against the same database is safe; a production
connector needs independently verified idempotency before retry. Stop the local
server with Ctrl-C and remove the temporary data and report when finished.
