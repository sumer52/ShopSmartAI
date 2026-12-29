# V4.7 staged Groq validation

A dedicated Groq credential supplied by the project owner was configured on the
isolated Render staging service only. Configuration is in Render's environment
variables; no secret belongs in source, logs, test fixtures or CI artifacts.

The V0.7.3 hosted test verified real Groq-provider answers in English, Hindi and
Telugu; a Hinglish maintenance question incorrectly fell through to the catalog.
The V0.7.4 change recognizes romanized Hindi/Telugu and native-language knowledge
question cues, retains a multilingual transactional/ordinal/deictic guard, and
keeps local greetings/known definitions and deterministic product routing intact.
Unit and HTTP tests simulate the model, and hosted tests determine real provider
usage; the mere presence of a credential is not proof of live reasoning.

Production promotion remains subject to verified live-model, auth and data-source
gates. Historical archive data must not be presented as live authorized retailer
inventory. No live retailer feed or individual product-linked reviews have been
provided.
