# AI Provider Architecture

## Goals and non-goals

Provide provider-independent contracts for language models, research, image generation, video generation, text-to-speech, music and sound effects. Business workflows talk to capabilities, not vendor SDKs. The registry exposes observed availability, constraints, licensing and cost; the policy layer chooses an eligible provider only after budget authorization.

This design does not claim an API/service is free, name a preferred paid vendor, install SDKs, or use API credits. The current repository has RSS discovery, local Piper model files and a media worker, but no general AI-provider adapter implementation was observed. Local assets do not by themselves prove an operational free TTS integration or suitable license.

## Layering

```mermaid
flowchart TB
  WF[Editorial / production use case] --> POL[Capability + policy router]
  POL --> BUD[Estimate, authorize, reserve budget]
  POL --> IFACE[Provider-neutral modality interface]
  IFACE --> ADAPT[Provider adapter]
  ADAPT --> SDK[Optional vendor SDK / HTTP]
  ADAPT --> RES[Normalized result + terms + usage]
  RES --> LEDGER[Append-only usage ledger]
  RES --> ASSET[AssetVersion / source references]
  REG[Provider registry and capability snapshots] --> POL
  HEALTH[Health probes / config validation] --> REG
```

### Core contracts

All calls carry a correlation/idempotency key, deadline, cancellation token, normalized request, policy snapshot and redaction policy. Adapters return normalized response plus opaque provider metadata; they must not mutate episode state or make editorial decisions.

```text
ProviderAdapter
  provider_id() -> ProviderIdentity
  capabilities(refresh_policy) -> CapabilitySnapshot[]
  healthcheck(deadline) -> Availability(status, checked_at, detail_code)
  estimate(request, capability_snapshot) -> CostEstimate | UnknownCost
  execute(request, deadline, idempotency_key) -> ProviderOperation
  poll(operation_id, deadline) -> OperationStatus       # async providers only
  cancel(operation_id, deadline) -> CancelResult         # best effort, recorded
  regenerate(prior_request, revised_constraints, deadline, new_idempotency_key)
    -> ProviderOperation                                # new billable attempt/request
```

Modality interfaces share an `OperationContext`, `Usage`, `RightsTermsSnapshot`, `ArtifactReference`, and `ProviderError` contract:

- `LanguageModel.generate(typed_prompt, schema, constraints) -> structured/text output + token usage`
- `ResearchProvider.search(query, filters, limit) -> source candidates + retrieval metadata`; extraction is a separate capability where available.
- `ImageGenerator.generate(prompt, references, dimensions, style/negative constraints) -> image artifacts`
- `VideoGenerator.generate(prompt, references, duration, frame/aspect constraints) -> video artifacts or async operation`
- `TextToSpeech.synthesize(text/SSML, voice, language, delivery, timing constraints) -> audio + alignment when available`
- `AudioGenerator.generate_music_or_sfx(description, duration, loop/section constraints) -> audio + rights metadata`

Image and video generation are first-class adapter interfaces with separate request/result schemas and capability constraints. `regenerate` is not an in-place overwrite: it creates a new generation request/result, rechecks capability/terms/estimate/authorization, reserves budget, and produces a new candidate `AssetVersion` while retaining the prior candidate and its decision history. This applies whether regeneration changes prompt, seed, duration, reference or provider.

Avoid a single “AI service” interface with optional fields for every modality. Use small typed interfaces and shared execution primitives so requirements and failures remain explicit.

## Registry and capability detection

`AIProvider` describes configured adapters. `ProviderCapability` is a timestamped snapshot keyed by provider/model/region/modality and should include:

- input/output modalities, accepted formats and payload limits;
- duration, resolution, aspect ratio, frame/sample rate, language, voice/reference and context limits;
- synchronous/asynchronous behavior, rate limits, timeout bounds, cancellation/recovery semantics and idempotency support;
- pricing units and currency, minimum billable units, known fixed charges, quote source/time and quote expiry;
- provider status (configured, enabled, degraded, unavailable, auth error, quota exhausted, terms blocked), last health result and operator reason;
- prompt/output retention and training policy, data residency, commercial-use permission, attribution, prohibited/reference content rules and terms URL/revision.

Capabilities can be incomplete. Unknown pricing is `unknown`, never zero. Health probes are bounded and non-generative where possible so checking availability does not consume credits. Runtime failures update a circuit-breaker/availability view with exponential backoff, but a closed circuit is not proof that quota remains.

## Routing policy

1. Filter by enabled configuration, modality/constraints, licensing policy, data handling, geography, budget mode and required quality.
2. Exclude providers with stale/unknown price for a paid action unless a user explicitly authorizes a fixed maximum and the adapter can enforce it.
3. Rank eligible candidates according to policy (quality, latency, cost, locality, user preference), explain the choice and show alternatives. Do not silently switch to a paid provider on local-provider failure.
4. Capture estimate and reserve worst-case capped spend before dispatch. Provider-specific max output/duration must be sent where enforceable. Apply the same gate to first generation and regeneration.
5. Execute with deadline and idempotency key. On timeout, query/poll the same operation before considering retry; timeout may mean provider completed and billed.
6. Normalize output, capture usage/terms, persist generation result and ledger entry, validate artifact, then create an asset version. Failed/partial outputs may still be billable and must be recorded.
7. Retry only classified transient/idempotent failures; bounded attempts, bounded backoff, single total request budget. No automatic retries for policy, auth, insufficient funds, invalid input or uncertain billing outcomes.

## Estimate and explicit permission gate

Paid action state machine:

```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Estimated: resolve capability + rate card
  Estimated --> AwaitingPermission: paid and not covered by authorization
  Estimated --> Reserved: zero-cost mode or scoped authorization
  AwaitingPermission --> Reserved: user approves provider/modality/max amount
  AwaitingPermission --> Cancelled: user declines / expires
  Reserved --> Dispatching: provider enabled + budget still available
  Dispatching --> Completed: capture actual usage
  Dispatching --> Failed: capture any known billable usage
  Dispatching --> UnknownOutcome: timeout / provider status uncertain
  UnknownOutcome --> Reconciled: poll/provider receipt/invoice
  Reserved --> Cancelled: release reservation before dispatch
```

An authorization is an auditable capability, not a generic “allow AI” toggle. It records actor, amount/currency ceiling, allowed provider/model and modality, request/asset scope, expiry, retry/regeneration ceiling and policy version. A new prompt or regenerated scene is a new operation. User approval is required for paid operations as specified, even when a general episode budget exists; budgets cap spend but do not grant permission.

### Zero-cost and hybrid modes

- **Zero-cost:** block any metered provider call unless current estimate is exactly confirmed zero and terms permit the requested use. Manual uploads, existing cleared assets, local execution explicitly configured as zero external spend, and deterministic FFmpeg work can proceed subject to compute/resource policy. Track local resource use separately if desired.
- **Hybrid:** use cleared existing/licensed/manual resources first; allow eligible paid modalities only after exact scoped user permission and budget reservation. Show cost estimate, uncertainty and fallback effects before approval.
- **Budget exhausted or unknown:** block generation, retain request as awaiting authorization/configuration, and allow manual asset replacement. Never auto-upgrade budget or change mode.

## Pricing, retries and actual consumption

Store estimate and actual separately. Price dimensions may include input/output tokens, image count/resolution, video seconds/resolution, audio seconds/characters, search calls, storage/egress, and fixed charges. Capture provider invoice/receipt ids when available. Estimate with conservative upper bounds, include retry ceiling, and reserve against the maximum allowed output. If provider cannot enforce a bound, flag the risk and require a user-confirmed cap appropriate to the contract.

Retry policy includes maximum attempts, max wall time, retryable error classes, jitter/backoff, idempotency capability, output duplication handling and billing uncertainty. A regeneration due to quality/editorial rejection is not a free retry: it requires a new estimate/authorization unless the prior authorization explicitly covers it.

## Licensing and source integrity

Each capability and result snapshots relevant terms: provider/model/version, commercial-use setting, retention/training policy, attribution requirements, reference-input restrictions, output ownership/license statement, territory/term and retrieval timestamp. Store the provider's terms URL and normalized policy version. Do not infer that an output is cleared merely because the model returned it. Human rights review remains required when terms are ambiguous or references include third-party assets/people/characters.

For research, preserve source URL, publisher, author/date, retrieval timestamp, excerpt locator/hash, access status and source type. Provider summaries are leads; generated text is not a source. Claims need source-level links and independent corroboration rules.

## Security and reliability

- Secrets live in environment/secret manager; database stores a secret reference only. Never log API keys, authorization headers, full sensitive prompts, or provider payloads by default.
- Validate HTTPS/host allowlists where applicable, response size/type, MIME, media duration and file paths; scan/parse provider output as untrusted.
- Apply timeouts at connection, read, total operation and worker-lease levels. Persist long-running operation ids before polling.
- Use queue outbox/transactional enqueue for request state plus dispatch event; idempotency key prevents duplicate charge on worker redelivery where provider supports it.
- On unavailable provider, mark capability state and offer explicit alternate/manual choices. Never silently cross providers where data or price policy changes.
- Expose per-provider error rate, cost variance, quota state, queue age, retry count and unresolved outcomes.

## First implementation boundary

Implement the contracts, fake deterministic adapters for tests, RSS research adapter wrapped in the research interface, capability catalog/config validation, estimate/authorization/ledger domain service and a disabled-by-default provider registry. Do not add a commercial SDK until product policy, data/terms review, budget controls, and user authorization UI/API exist. A later first modality should be selected based on pilot bottleneck and clear rights terms, not assumed convenience.
