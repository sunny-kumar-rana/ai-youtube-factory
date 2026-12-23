# Domain model

```mermaid
erDiagram
  TOPIC ||--o{ EDITORIAL_PLAN : receives
  CONTENT_PROFILE ||--o{ EDITORIAL_PLAN : guides
  EDITORIAL_FORMAT ||--o{ EDITORIAL_PLAN : structures
  EDITORIAL_PLAN ||--o{ EPISODE : produces
  TOPIC ||--o{ RESEARCH_DOSSIER : researched
  RESEARCH_DOSSIER ||--o{ EVIDENCE_ITEM : contains
  EPISODE ||--o{ SCRIPT : versions
  SCRIPT ||--o{ SCRIPT_SECTION : structures
  SCRIPT ||--o{ SCENE_PLAN : visualizes
  EPISODE ||--o{ TIMELINE_COMPOSITION : edits
  TIMELINE_COMPOSITION ||--o{ QUALITY_EVALUATION : evaluated
  EPISODE ||--o| PRODUCTION_BUDGET : constrained
  EPISODE ||--o{ GENERATION_REQUEST : requests
  EPISODE ||--o{ PUBLISHING_PACKAGE : prepares
```

Existing `Script`, `Asset`, `Approval`, `Episode` and `MediaJob` remain authoritative. New rows include `Topic` (manual/RSS/Atom and dedupe), `ContentProfile` (audience, voice, policies), configurable `EditorialFormat` (slug + JSON config, including optional recommendation tags), `EditorialPlan` (version snapshots), versioned `ResearchDossier`, provenance-bearing and classifiable `EvidenceItem` (optional reviewer-linked claim text for explicit support/refutation comparison), `ScriptSection` (evidence IDs), `ScenePlan` (timing, intent, motion, continuity and selected asset), `TimelineComposition` (revision + manifest), `QualityEvaluation` (workflow/technical/editorial/visual), `ProviderConfiguration`, `ProductionBudget`, `GenerationRequest` (estimates, actual usage, licensing and regeneration lineage), and `PublishingPackage`.

`GET /api/v1/topics/{topic_id}/editorial-recommendations` ranks active formats from their configured tags and the topic/profile metadata. The response identifies the tag-overlap heuristic and explicitly says it is not an AI judgement or audience-performance prediction. New formats can define their own tags without adding subject branches to application code.

Example multitrack manifest:

```json
{"width":1920,"height":1080,"frame_rate":30,"tracks":[
 {"type":"video","clips":[{"path":"assets/shot.mp4","start":0,"duration":12,"media_in":0}]},
 {"type":"overlay","clips":[{"path":"assets/map.png","start":3,"duration":5,"x":0,"y":0}]},
 {"type":"narration","clips":[{"path":"audio/voice.wav","start":0,"duration":12,"gain":1}]},
 {"type":"music","clips":[{"path":"audio/music.wav","start":0,"duration":12,"gain":0.15}]},
 {"type":"subtitle","clips":[{"text":"Caption","start":0,"duration":2}]}
]}
```

Existing assets already store license type, URL, attribution, notes and license state. Source leads are marked unassessed. Migration adds tables and nullable episode-plan linkage, and extends a media-job check; it preserves existing rows and routes.
