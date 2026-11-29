# Deprecation plan

How users are told before a tool, or the whole server, is retired.

## Retiring or changing a tool

1. Announce at least 60 days ahead: an entry in `CHANGELOG.md`, a GitHub release, and a pinned issue in this repository.
2. On the same day, the tool's description starts with "Deprecated, use X instead. Removal on DATE." A model reads the description on every call, so this is the notice that reaches every user.
3. The tool keeps working, unchanged, until the removal date.
4. The removal ships in a new major version.

## Retiring the server

1. Announce at least 90 days ahead, in the same three places, and tell the registry and gateway owners.
2. Set `status` to `archived` in the registry entry on the announcement date.
3. In the last 30 days, `/health` stays truthful and the server instructions carry the shutdown date.
4. On the date, remove the gateway route, then stop the app. The repository is archived, not deleted.

## If Data.gov changes its API

This server depends on `https://catalog.data.gov/api/v1/`. If Data.gov announces a change, open an issue here the same week and follow the tool process above for any tool that cannot keep its current result shape.
