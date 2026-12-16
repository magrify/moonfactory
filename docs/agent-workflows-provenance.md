# Agent planning workflows: license and provenance

Date: 2026-12-16. The planning tools in `platform/mcp_server.py`
(`plan_scenes`, `breakdown_reference`, `explainer_spec`,
`reverse_prompt`) and their CLI commands are original Moonfactory
code. Nothing from the projects below was copied, vendored,
adapted, or run: no code, prompt, skill text, template, scene,
asset, catalog entry, name, or benchmark metadata. Because nothing
was incorporated, none of them belongs in `THIRD-PARTY-NOTICES.md`.
This note records why, so a later run does not reopen it by
accident.

- OpenMontage, https://github.com/calesthio/OpenMontage, is
  AGPLv3. A hosted service must not embed it. Only the generic
  idea that a production plan has scenes, checkpoints, costs, and
  a decision log was taken, and that shape was written from
  scratch around Moonfactory's own quote tokens. Its pipelines,
  tools, skills, and words were not used.
- Explainer Video, https://github.com/doorlessai/explainer-video,
  is MIT, and the 2026-12-15 code inspection set the terms this
  change follows. Moonfactory keeps fixed, reviewed templates
  with text fields only. It never accepts customer HTML or
  JavaScript, never runs agent written scene code per job, never
  fetches an arbitrary address for a spec, and uses none of that
  project's channel or brand names, benchmark metadata, or looks.
  `explainer_spec` maps to templates Moonfactory already ships
  and cleans fields with their own rules. No runtime file was
  vendored here, so no MIT notice was owed by this change. If a
  runtime file is ever vendored, the inspection's terms apply
  first: keep the copyright and permission notice beside it,
  audit every innerHTML path so customer text only reaches text
  drawing, pin a licensed font, and use our own names and fields.
- GPT Code Video Skills,
  https://github.com/zhenbai123/GPT-Code-Video-Skills, is an MIT
  catalog whose entries point at third party material under its
  own licenses and caveats. The catalog license was not treated as
  covering any catalogued item. No entry, script, prompt format,
  or template was used. The reverse prompt and breakdown shapes
  here are original and work only from words the account supplied.
- The Banana3 link Jack flagged was dead. Nothing was read from
  it and nothing was built from it.

The safety shape that falls out of all four: deterministic
planning over supplied words, no media reading, no address
fetching, no customer code, no stored plan, and money only
through the shared Moonfactory quote cores, one approved job at a
time.
