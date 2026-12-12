# Roadmap

Each phase has an observable completion gate. Plans below do not imply a working
implementation. The current assignment stops after Phase 1 initialization.

**Phase 1 status: complete (2026-12-11).** The local environment verifier passed
all six checks, and all four automated tests passed using `.venv` and the
documented Node 22 PATH. No later phase has been implemented.

| Phase | Milestone | Completion criteria |
| --- | --- | --- |
| 0 | Business and project foundation | Record audience, niche, budget, format, editorial standards, and pilot question. Treat audience demand and economics as hypotheses until measured. |
| 1 | Development environment and project initialization | Repository structure and shared assistant instructions exist; charter, architecture, roadmap, decisions, and guidelines are documented; Python 3.12 environment exists; ignore rules and config template exist; all six environment checks and automated smoke tests pass. |
| 2 | Research, scriptwriting, and fact checking | Define Pydantic contracts and validated JSON handoffs. Produce a source-backed pilot research brief, script, claim review, and resolved corrections. Record human review of the script. Test invalid inputs and revision paths. |
| 3 | Narration, captions, and visual assets | Select and document suitable local or budgeted tools. Produce reviewed pilot narration, timed captions, storyboard, and licensed/original asset manifest. Check pronunciation, timing, rights, and local resource needs. |
| 4 | Render one complete video | Produce one reviewable 1080 × 1920, 9:16, 30 FPS, approximately 65–90 second pilot using original animation, narration, and animated captions. Validate technical properties with FFprobe and complete human editorial/visual/audio review. Publishing is not required. |
| 5 | Persistent multi-agent orchestration | Add SQLite state, explicit transitions, artifact provenance, bounded retries, resumable execution, and versioned human approval. Demonstrate failure recovery without duplicated paid work. Test cost accounting and spending guards before enabling paid providers. |
| 6 | Management dashboard | Add a local FastAPI/React interface for inspecting projects, evidence, artifacts, costs, failures, and review decisions. Dashboard actions use the same application rules; no approval bypass. |
| 7 | TikTok publishing assistance and analytics | Verify current platform rules and permitted integration options. Require explicit human approval of the final artifact and deliberate publishing action. Record publication metadata and collect authorized analytics with traceable definitions. |
| 8 | Automation, optimization, and scaling | Measure bottlenecks, quality, and unit cost over repeated runs. Improve caching, scheduling, and production efficiency while retaining human approval and staying below the budget. Introduce additional infrastructure only for demonstrated needs. |

## Phase 1 review checklist

- Inspect the empty repository and installed development tools.
- Establish a small directory structure with one Python application package,
  scripts, tests, documentation, and ignored local data.
- Create README.md, AGENTS.md, and CLAUDE.md.
- Document the project charter, architecture, roadmap, decisions, and content rules.
- Add .gitignore, .env.example, .python-version, .nvmrc, and pyproject.toml.
- Create `.venv` using Python 3.12 without third-party runtime dependencies.
- Run `python scripts/verify_environment.py` with the selected toolchain.
- Run `python -m unittest discover -s tests -v` successfully.
- Inspect the final Git changes and confirm the virtualenv and generated state
  are ignored. Do not create a commit as part of initialization.

Completion evidence is recorded in the handoff report after the checks run.
This checklist defines the gate; it does not claim that future phases are done.

## Cross-phase gates

- Keep AI reasoning separate from deterministic workflow operations.
- Require explicit authorization and working cost controls before paid calls.
  If a provider is introduced before Phase 5, implement its budget controls then.
- Keep monthly operating spend strictly below $50 USD; target a $45 planning cap.
- Validate originality, evidence, asset rights, and AI disclosure before release.
- Preserve human review and approval before every publication. Approval applies
  to a particular final artifact and must be renewed after revisions.
- Do not expand to other platforms, unattended publishing, or unnecessary
  infrastructure as part of completing these milestones.

## Immediate next phase after separate authorization

Phase 2 should begin with the smallest useful research brief, claim-evidence
record, script, and fact-check contracts for **“How does a 3D printer know where to
move?”** Start with local fixtures and human review before selecting an AI
provider. Do not start that work during Phase 1 initialization.
