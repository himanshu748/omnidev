# OmniDev Roadmap

OmniDev is the offline-first AI dev cockpit you open instead of a cloud IDE tab:
describe what you want in plain language, watch it happen against a local model,
and keep every byte on your machine.

**Guiding principle: deepen, don't broaden.** The roadmap tracks what has shipped,
the one remaining item in the current workflow, and the open work that follows.

## Shipped

- [x] Provider-agnostic AI layer with local Ollama and optional Gemini; the default local model is `gemma4:12b`.
- [x] Local model manager for status, recommendations, streaming pulls, and model deletion.
- [x] DevOps safety: boto3 plan preview, explicit approval for destructive actions, read-only mode, and audit log.
- [x] SSRF guard on the scraper and Code Gen preview.
- [x] NDJSON streaming for chat and the agent.
- [x] Conversation memory and sessions, with replayed history bounded by the character budget ([#22](https://github.com/himanshu748/omnidev/issues/22)).
- [x] Git integration to land generated projects and inspect repository status.
- [x] MCP server and curated server marketplace.
- [x] 10 MB vision upload limit.
- [x] Native macOS first-run onboarding.
- [x] Release automation for `v*` tags.
- [x] OS-level sandbox for agent commands (macOS Seatbelt, Linux bubblewrap), with network off by default.
- [x] Loopback API `Host` header validation against DNS rebinding ([#24](https://github.com/himanshu748/omnidev/issues/24)).
- [x] One version across the backend, app, changelog, and security policy ([#4](https://github.com/himanshu748/omnidev/issues/4)).
- [x] Ruff linting in CI, enforced endpoint test coverage, and backend line coverage ([#13](https://github.com/himanshu748/omnidev/issues/13)).
- [x] Dependabot updates for GitHub Actions ([#10](https://github.com/himanshu748/omnidev/issues/10)), a backend devcontainer ([#17](https://github.com/himanshu748/omnidev/issues/17)), consolidated script directories ([#18](https://github.com/himanshu748/omnidev/issues/18)), and EditorConfig with optional pre-commit checks ([#19](https://github.com/himanshu748/omnidev/issues/19)).
- [x] Native macOS Vision OCR indexing exercised in CI ([#12](https://github.com/himanshu748/omnidev/issues/12)).
- [x] Incremental Pyright checks, strict for the safety-critical services ([#7](https://github.com/himanshu748/omnidev/issues/7)).
- [x] XCTest target for the macOS app, run in CI ([#8](https://github.com/himanshu748/omnidev/issues/8)).
- [x] MCP server and marketplace on Python SDK v2 ([#14](https://github.com/himanshu748/omnidev/issues/14)).

## Now

- [ ] Stream Code Gen output, keeping final-file validation and the existing non-streaming endpoints intact ([#15](https://github.com/himanshu748/omnidev/issues/15)).

## Next

- [ ] Run third-party MCP stdio servers inside the agent sandbox ([#25](https://github.com/himanshu748/omnidev/issues/25)).
- [ ] Add model details and import for local GGUF files ([#20](https://github.com/himanshu748/omnidev/issues/20)).
- [ ] Add VoiceOver labels to icon-only macOS controls ([#9](https://github.com/himanshu748/omnidev/issues/9)).
- [ ] Apply Ruff formatting across the backend; linting is already enforced ([#6](https://github.com/himanshu748/omnidev/issues/6)).

## Later

- [ ] Sign and notarize release builds, and publish a Homebrew cask ([#16](https://github.com/himanshu748/omnidev/issues/16)).

Have an idea? Open a [feature request](https://github.com/himanshu748/omnidev/issues/new?template=feature_request.yml), or see [CONTRIBUTING.md](CONTRIBUTING.md) to pick up an open issue.
