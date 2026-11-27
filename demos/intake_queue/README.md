# Local intake queue demonstration

This small, offline demonstration captures a manually supplied inquiry into a
local SQLite queue, shows the next action, rejects conflicting replays, and
records validation failures. It does not connect a form or CRM, send messages,
schedule work, or establish production reliability. Use invented test data
only. A real integration requires client-approved access, privacy, security,
recovery and deployment review.

Python 3 and SQLite (included in Python's standard library) are required.
Create a temporary working directory and a JSON document with four nonempty
strings: `source_id`, `name`, `contact`, and `request`. The caller must reuse
the same stable source ID for the same source request. For example, save this
synthetic input as `/tmp/inquiry.json`:

```json
{"source_id":"example-1","name":"Example customer","contact":"example@example.invalid","request":"Synthetic estimate request"}
```

Give it to `ingest`:

```sh
python3 demos/intake_queue/intake.py --db /tmp/intake-demo.sqlite ingest --file /tmp/inquiry.json
python3 demos/intake_queue/intake.py --db /tmp/intake-demo.sqlite assign --id example-1 --owner 'Demo owner' --next-action 'Review request'
python3 demos/intake_queue/intake.py --db /tmp/intake-demo.sqlite queue
python3 demos/intake_queue/intake.py --db /tmp/intake-demo.sqlite failures
```

An identical replay is reported as `duplicate`; the same ID with changed data
is rejected and logged for staff review. Malformed input is also logged without
storing the raw rejected body. The queue persists until its SQLite file is
removed. Avoid real personal data in this demo; it does not implement encryption,
access controls, retention, concurrency hardening, or automated recovery.

Run the bounded local acceptance check:

```sh
python3 demos/intake_queue/verify.py
```

The verifier uses temporary synthetic inputs and removes its database afterward.
