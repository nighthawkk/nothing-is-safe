# Track 03 · AI & Data "Anonymization"

Modern data pipelines often assume that transforming text into float vectors or dropping direct identifier columns (`name`, `user_id`, `email`) renders records anonymous. Both assumptions collapse under geometry and linkage analysis.

---

## Labs in This Track

### `01-embedding-inversion/` — Text Embedding Inversion (`Planned`)
- **The Myth:** Storing vector embeddings instead of raw text protects user privacy because floats can't be turned back into words.
- **Technical Attack Mechanics:** Dense sentence embeddings preserve rich syntactic and lexical geometry to support semantic search. Iterative inversion and beam/gradient decoding (Vec2Text-style) reconstruct readable sentences — including names, numbers, and sensitive context — straight from embedding vectors.
- **Planned Synthetic Demo:** Generate synthetic private notes, encode them into dense vectors with a local open embedding model, and invert the vectors back toward readable source text without access to the original strings.
- **How We Evolve:** Protect vector databases with the exact same encryption, tenancy isolation, and ACLs as raw text; apply differential privacy or irreversible task-specific compression if embeddings must be shared.

---

### `02-dataset-deanonymization/` — Spatiotemporal & Quasi-Identifier Linkage (`Planned`)
- **The Myth:** Stripping names, user IDs, and account numbers from mobility logs or tabular records makes users anonymous.
- **Technical Attack Mechanics:** High-dimensional human traces act as unique fingerprints: just 4 coarse spatiotemporal points uniquely identify the overwhelming majority of individuals, and combinations of quasi-identifiers (ZIP + DOB + sex/role) rapidly collapse k-anonymity when joined against auxiliary public tables.
- **Planned Synthetic Demo:** Synthetic mobility and tabular records generator demonstrating uniqueness collapse across 1, 2, 3, and 4 auxiliary data points and automated cross-table linkage.
- **How We Evolve:** Apply formal differential privacy, enforce strict aggregation thresholds (`k`-anonymity / `l`-diversity minimums), coarsen precision, and minimize retention.
