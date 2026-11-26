---
name: academic-paper-search
description: >-
  Search worldwide academic papers across Crossref, arXiv, and Europe PMC (with optional
  Semantic Scholar support) using only the Python standard library and no API keys.
  Automatically deduplicates results, expands common Japanese scientific/materials terms
  to English, and reports conservative author-match and open-access evidence. Use this skill
  when the user asks to search scholarly literature, find papers by topic/author/year,
  or build a bibliography with verified DOIs and open-access links.
---

# Academic Paper Search

Search scholarly metadata across multiple open academic APIs without API keys or external Python packages.

## Features & Evidence Policy

- **Zero dependencies & no API key required**: Pure Python 3.10+ standard library.
- **Multi-source parallel search**: Queries `crossref`, `arxiv`, and `europepmc` in parallel with per-host rate limiting, then merges and deduplicates by DOI / normalized title.
- **Japanese-to-English scientific term expansion**: Translates common Japanese STEM/materials terms automatically; accepts `--english-query` for explicit overrides.
- **Conservative evidence**:
  - Never assumes a DOI or URL means free full text (`oa_status` stays explicit).
  - Distinguishes confirmed author matches from initial-only (`uncertain`) matches.
  - Clearly distinguishes arXiv preprint submission years from peer-reviewed publication years.
  - For API details and limitations, see [API_SOURCES.txt](./references/API_SOURCES.txt).

## Usage

Execute [paper_search.py](./scripts/paper_search.py):

```bash
python <SKILL_DIR>/scripts/paper_search.py "lath martensite variant selection"
```

### Common Options

- **Select providers** (default: `crossref,arxiv,europepmc`; also supports `semanticscholar`):
  ```bash
  python <SKILL_DIR>/scripts/paper_search.py "solid state battery" --providers crossref,arxiv --limit 15
  ```
- **Filter by publication year, author, or open-access only**:
  ```bash
  python <SKILL_DIR>/scripts/paper_search.py "high entropy alloy" --year-from 2022 --year-to 2026 --oa-only --sort cited
  ```
- **Japanese query with optional explicit English helper**:
  ```bash
  python <SKILL_DIR>/scripts/paper_search.py "ラスマルテンサイト 粒界" --limit 10
  ```
- **JSON output** (for downstream scripts or citation formatting):
  ```bash
  python <SKILL_DIR>/scripts/paper_search.py "transformer attention" --providers arxiv --format json
  ```

### CLI Arguments Reference

| Argument | Description | Default |
| :--- | :--- | :--- |
| `query` | Search keywords (English or Japanese) | Required |
| `--providers` | Comma-separated list: `crossref`, `arxiv`, `europepmc`, `semanticscholar` | `crossref,arxiv,europepmc` |
| `--limit` | Candidates fetched per provider (`1`–`100`) | `10` |
| `--top` | Maximum merged results to display (`0` = all) | `15` |
| `--year-from` / `--year-to` | Publication year range filter | None |
| `--author` | Author name filter (conservative match) | `""` |
| `--oa-only` | Return only papers with explicit open-access evidence | `false` |
| `--sort` | `relevance`, `newest`, `oldest`, `cited` | `relevance` |
| `--english-query` | Explicit English query override when input contains Japanese | `""` |
| `--format` | `markdown` or `json` | `markdown` |

## Validation

- Check `status` (`ok`, `partial`, or `error`) and per-provider counts in the output.
- If a provider returns a transient timeout or rate limit, retry with fewer providers (e.g., `--providers crossref,europepmc`) or note the partial status to the user.
- Note: Requires outbound HTTPS access to `api.crossref.org`, `export.arxiv.org`, and `www.ebi.ac.uk`.
