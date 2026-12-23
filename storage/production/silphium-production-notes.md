# Silphium — Production Notes

## Current package

- Script: [`silphium-pilot-draft-01.md`](../scripts/silphium-pilot-draft-01.md)
- Full narration: [`silphium-pilot-full-narration.wav`](../audio/silphium-pilot-full-narration.wav)
- Scene audio and timings: [`silphium-scenes/manifest.json`](../audio/silphium-scenes/manifest.json)
- Storyboard: [`silphium-storyboard.md`](./silphium-storyboard.md)
- Shot data: [`silphium-shotlist.json`](./silphium-shotlist.json)
- Asset register: [`silphium-asset-manifest.json`](./silphium-asset-manifest.json)

The corrected narration contains seven scenes, 637 spoken words and approximately 225.75 seconds of audio. It is mono, 22,050 Hz, 16-bit PCM with an integrated loudness of approximately -15.9 LUFS and a peak near -1.2 dBFS. The narration is preserved; this package does not modify it.

## Delivery specification

Target picture master: 1920×1080, 16:9, 30 fps, H.264, high-quality documentary grade. Target final audio: AAC, 48 kHz, stereo delivery mix, while retaining the supplied narration as the source stem. Use a restrained title-safe layout, professional sans-serif typography, short lower-thirds and evidence labels. Avoid fast-cut montage: the narration benefits from deliberate holds and readable citations.

## Visual language

Use Mediterranean blue, weathered stone, paper amber, muted olive and clean laboratory neutrals. Prefer real archaeological records, primary-text facsimiles, museum objects and clearly sourced botanical imagery. Use slow camera moves, 2.5D depth, map routes, evidence boards and scientific diagrams. AI imagery is permitted only for clearly labelled reconstruction shots and must not create a false artefact, manuscript, archaeological site or specimen.

## Accuracy guardrails

1. Silphium’s identity is unresolved. No visual may present a modern plant as the confirmed species.
2. Ferula drudeana is a proposed candidate associated with Mahmut Miski’s 2021 work, not confirmed silphium.
3. Margotia gummifera, if introduced in a later cut, must be labelled as another hypothesis or comparison and never as the answer.
4. Pliny’s account of scarcity, grazing and the alleged last stalk must be attributed to Pliny and qualified as an ancient report.
5. The script does not establish an exact extinction date. Do not add one in graphics.
6. Overharvesting, grazing, climate or environmental change are possible explanations only where the evidence and wording support that qualification. Do not collapse them into a proven cause.
7. “Medicinal,” “contraceptive,” food and resin uses require source-specific captions. Ancient attribution is not modern clinical verification.
8. A reconstruction must carry an on-screen label such as “reconstruction” or “illustrative.” A generic stock landscape is not Cyrenaica unless its location is verified.

## Rights workflow

Before any asset enters the edit, record the exact source URL, creator/institution, object or image identifier, licence, commercial-use permission, attribution text, retrieval date and any crop/derivative restrictions in [`silphium-asset-manifest.json`](./silphium-asset-manifest.json). Research URLs are not automatically image licences. Publisher article figures from Kew, MDPI or ScienceDirect require a separate check of figure terms. Museum images require checking the institution’s reproduction policy for monetized YouTube.

Prioritize in-house maps and diagrams, public-domain texts with a verified edition, and commercial licences that explicitly cover online video and monetization. Do not download or generate footage until the rights register is complete for the selected shot.

## Edit and sound direction

- Keep scene gaps from the supplied audio; do not stretch the documentary to a target runtime.
- Use room-tone or very low-level Mediterranean ambience only after checking that it does not mask consonants.
- No trailer impacts, exaggerated bass, artificial radio processing or persistent music under evidence-heavy passages.
- Keep map and evidence labels on screen long enough to read at 1080p.
- Use match cuts on coin/resin/text textures and longer dissolves for uncertainty transitions.
- Perform a subtitle/transcript comparison against the scene manifest before picture lock.
- Check peak, loudness, phase, text-safe margins and artefacts after the final render.

## Worker and FFmpeg readiness

The existing media worker and FFmpeg/FFprobe integration can process media jobs, extract metadata, publish outputs and persist checksums under the project storage root. The Podman worker configuration uses `/app/storage` and has an FFmpeg/FFprobe health check. No backend or database files were changed for this planning package. The repository did not contain a separate `infrastructure/podman/Containerfile` at the inspected path; confirm the image build source before any production render deployment.

## Missing information / blockers before production

- Four source assets have been acquired for the first seven shots: a silphium coin image, a Cyrene archaeological photograph, a Greek amphora reference and Natural Earth country-boundary data. Seven 1920×1080 shot plates and supporting in-house graphics have been rendered. No footage has been created.
- The 42 planned assets have pending rights or source-selection work; only in-house graphics are provisionally available.
- Exact museum objects, archaeological site records, manuscript editions and botanical image IDs still need selection.
- Final research/editorial approval is required before showing any claim as a lower-third or diagram conclusion.
- No final music, ambience, subtitle treatment, logo package or thumbnail direction is specified.
- The script’s internal production note refers to a longer documentary target, but the supplied narration is 3:45.75. This package follows the actual narration and does not pad runtime.

## Next production gate

Approve the storyboard and accuracy rules, select one rights-cleared source for each required external asset, then populate the asset register with exact licence/attribution evidence. Only after that gate should the team acquire footage and begin an offline assembly against the preserved scene audio.
