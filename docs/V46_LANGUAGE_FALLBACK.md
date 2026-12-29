# V4.6 staging language fallback

This upgrade does not substitute a different model or invent catalog records.
All 27 existing technical definitions now have Hindi, Hinglish and Telugu
translations (previously eight per language). Romanized Telugu definition
questions, common aliases and cautiously corrected single-word technical
terms are supported. Definition recognition is full-question scoped: model
names, budget requests and compound shopping questions are not treated as
definitions. User-stated rejected use cases are removed from conversation
memory while existing budget and brand limits remain in effect.

When the optional model actually supplies a validated general-answer result,
the response provider now reports groq rather than null. Local knowledge
responses remain provider-null. This supplies an observability check for
future hosted live model tests; mocked provider tests are not live model proof.

Regression includes 108 additional multilingual endpoint phrasings, all 81
translated definitions, multilingual use-case negations, strict filters,
source attribution and adversarial product-specific questions.
The optional staging model credential and provider-authorized live feed and
product-linked review data are still necessary before promotion.
