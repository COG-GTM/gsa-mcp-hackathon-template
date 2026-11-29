# Changelog

Versions follow [Semantic Versioning](https://semver.org/). A tool name, a tool argument and a field in a tool result are all part of the public interface: removing or renaming one is a breaking change and needs a new major version.

## 0.1.0 (2026-11-28)

First version.

- Tools: `datagov_search_datasets`, `datagov_get_dataset`, `datagov_list_organizations`.
- Prompt `find_data` and resource `datagov://about`.
- Streamable HTTP on `/mcp`, stateless, with `/health`, `/live` and `/version`.
