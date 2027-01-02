# The 1.0 launch switch

Until it is set, nothing on the site changes. Two Railway variables on the service that serves the website:

| Variable | Example | Meaning |
|---|---|---|
| `THELIVU_LAUNCH_AT` | `2027-02-01 04:30:00` | Launch time in UTC (10:00 IST here). Empty or still ahead: off |
| `THELIVU_LAUNCH_STORIES` | `601,612` | Older stories that are part of 1.0 and stay on the front page |

Once the time has passed:

- `/` shows stories published from then on, plus the named ones, and links to `/beta`.
- `/beta` shows the rest in the design from before 2 January 2027, under a bar that says it is the beta.
- Every story keeps its one address. An old story opens in the old design, with today's text and corrections.
- Stories that were taken down appear in neither.

Use exactly the format `YYYY-MM-DD HH:MM:SS`. Anything else leaves the launch off and logs an error, so open `/beta` once the
time has passed. Publishing an old story again after the launch moves it to the 1.0 side, because its latest publication
date decides.

To undo the launch, empty `THELIVU_LAUNCH_AT`.

The old design is in `publishing/beta/` and is frozen. Its old claims ("Every claim verified before it reaches you") were
replaced with the current line on purpose. Tests: `python -m publishing.tests.run_launch_cases`.
