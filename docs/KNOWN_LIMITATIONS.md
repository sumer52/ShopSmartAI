# Limitations and release blockers
- 21 genuine photos for 7 historical records; visual descriptors RGB grid/histogram, not semantic or arbitrary photo recognition. Cross-market packaging differences possible. Source coverage across full catalogue missing.
- Genuine review text in restricted local noncommercial dataset only, 311 source-concatenated bundles; no deployable reviewer data or independent review counts. Current Neon review evidence empty. Official adidas generic UK size reference available for 3 records, no model-specific fit guarantee. Broader charts/compatibility evidence missing.
- Voice simulated browser adapter and server opt-in audio path, provider key/microphone not verified. Restricted data rights, actual live purchase links/stock, original files, classification queue unresolved.
- Language aliases/deterministic extraction; unrestricted multi-intent, semantic embeddings/pgvector, long-term model memory, arbitrary reasoning not verified. No manual relevance judgments, Precision@5/Recall@5/NDCG cannot be honestly calculated.
- Stream status/final not real token-stream; client abort doesn't guarantee provider or DB cancellation. Edit/regenerate may fork old server session. Full auth/deletion, accessibility, production SLO and monitoring pending.
- Previous uncommitted workspace changes were lost on restart; only measured current revision and retained staging data count. No production deployment.

## V3.2
- Restricted archive: no public distribution rights established for the 311 actual review bundles and 350 links. Individual review text and image bytes are absent. Earlier separate staging photos and guides were copied from read-only staging to an isolated copy: all 24 API checks passed on V3.2. Broader coverage remains missing.
- Optional catalog-trained TF-IDF/SVD latent vector search is not a neural or multilingual embedding service. No human relevance judgments; no Precision@5, recall or NDCG claim. It currently has a required category, rejects numeric query substrings, and uses the current database plus a locally built index. A refreshed catalog requires an index rebuild; stale documents are excluded. Index files have not been deployed or committed.
- Account erasure is application shopping-content deletion, not identity deletion, backup purge or cross-device revocation. Live auth and PostgreSQL role grants need testing.
- New namespace for quota counters requires a planned daily-boundary transition or migration before deployment.
- Prior hosted browser/PostgreSQL CI passed on ac879256fa7ab7b302762b1dd1e1c8f954482d43; new candidate CI must pass independently.

- Voice fallback recording requires HTTPS/localhost microphone support and an explicitly enabled, configured server transcription provider. The browser adapter and disabled-provider path are testable without external service; actual physical microphone/provider recognition and compressed-media duration/content validation remain unverified.
