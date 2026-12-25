# Postman test results log (template)

Keep your filled-in copy **private** (outside the public repository). Record outcomes, not data.

## Record only

- the date and time window (UTC), and the environment label (`private-development`);
- the collection, folder and request name;
- assertions passed/failed, and the HTTP status class (2xx, 401, 403, 429, 5xx);
- the result type: data returned, empty result, or error reason code (for example `UNAUTHENTICATED`,
  `MISSING_OAUTH_SCOPE`);
- a short, non-sensitive note.

## Never record

- tokens, keys, secrets or authorization codes;
- account identifiers (`healthUserId`, `legacyUserId`, `userId`), emails, Google project IDs or numbers;
- response bodies, screenshots of responses, or health values (steps, heart rate, sleep and so on);
- GPS routes, device serials or MAC addresses.

## Results

| Date (UTC) | Window | Collection / request | Assertions (pass/fail) | Status class | Result type | Note |
|---|---|---|---|---|---|---|
| YYYY-MM-DD | YYYY-MM-DD..YYYY-MM-DD | Google Health / 09 Steps / Steps | 6/0 | 2xx | data returned | |
| | | | | | | |

A passing result updates only the *Connectivity* column in ONBOARDING-STATUS.md. It never changes an SDK feature
status.
