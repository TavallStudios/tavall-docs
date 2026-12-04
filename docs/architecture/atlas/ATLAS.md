# Tavall Architecture Atlas

- **Status:** Current, 2026-12-04
- **Authority:** derived view; the cited documents govern.
- **Applies to:** all Tavall systems.
- **Style:** [DIAGRAM_STANDARDS.md](../../quality/DIAGRAM_STANDARDS.md).

Charts only. Built from documentation, not code. Sources sit under each chart.

## Rebuild
- Edit `charts.json`, then run `python3 render_atlas.py charts.json svg`.
- `coverage.json` lists every document read, conflicts and skips.

## Groups
- [Workflows](#workflows) (7)
- [AI & Agents](#ai--agents) (6)
- [Code architecture](#code-architecture) (11)
- [Cloud & NLEW](#cloud--nlew) (10)
- [Delivery (Git/CI/CD)](#delivery-gitcicd) (6)
- [Web & Account](#web--account) (10)
- [Docs & Work tracking](#docs--work-tracking) (7)
- [Data](#data) (4)
- [Platform](#platform) (2)
- [Product](#product) (14)

## Workflows

### Workflow, Skill, Tool

![Workflow, Skill, Tool](svg/workflow-composition.svg)

Sources: `notion:42638458ddfd818c9a71e185ba0edcde#November 30 — dynamic hooks replace static routing coverage`, `notion:40438458ddfd816baf92d750a265fc99#November 29, 2026 — founder-approved operational and commercial direction`

### Dynamic Hook Resolution

![Dynamic Hook Resolution](svg/dynamic-hook-resolution.svg)

Sources: `notion:42638458ddfd818c9a71e185ba0edcde#November 30 — dynamic hooks replace static routing coverage`

### Dynamic Hook Dispatch

![Dynamic Hook Dispatch](svg/dynamic-hook-dispatch.svg)

Sources: `notion:42638458ddfd818c9a71e185ba0edcde#November 30 — dynamic hooks replace static routing coverage`, `notion:40438458ddfd816baf92d750a265fc99#November 29, 2026 — founder-approved operational and commercial direction`

### Workflow Publication Index

![Workflow Publication Index](svg/workflow-publication-index.svg)

Sources: `tavall-docs/docs/quality/WORKFLOW_REPOSITORY_AND_REGISTRY_OWNERSHIP.md#Canonical rule`, `tavall-docs/docs/quality/WORKFLOW_REPOSITORY_AND_REGISTRY_OWNERSHIP.md#Registry rule`, `tavall-docs/docs/quality/WORKFLOW_REPOSITORY_AND_REGISTRY_OWNERSHIP.md#Web listing rule`

### Workflow Runner Selection

![Workflow Runner Selection](svg/workflow-runner-selection.svg)

Sources: `notion:40438458ddfd816baf92d750a265fc99#November 29, 2026 — founder-approved operational and commercial direction`, `notion:40438458ddfd816baf92d750a265fc99#Runtime and portability`, `notion:40438458ddfd816baf92d750a265fc99#Ownership and source routing`

### Workflow Release and Installation

![Workflow Release and Installation](svg/workflow-release-installation.svg)

Sources: `notion:40438458ddfd816baf92d750a265fc99#Accepted product/marketplace behavior`, `notion:40438458ddfd816baf92d750a265fc99#Technical/operational contract`

### Workflow Connector Projections

![Workflow Connector Projections](svg/mcp-connector-projections.svg)

Sources: `notion:40438458ddfd816baf92d750a265fc99#MCP connector projections`, `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Tavall connector product tools and per-account federation (`/mcp/tavall`) — 2026-11-25`

## AI & Agents

### Agent Work Entry

![Agent Work Entry](svg/agent-work-entry.svg)

Sources: `tavall-docs/docs/quality/AGENT_ARCHITECTURE.md#2. Mandatory Work Entry Sequence`

### Agent Execution Evidence

![Agent Execution Evidence](svg/agent-work-evidence.svg)

Sources: `tavall-docs/docs/quality/AGENT_ARCHITECTURE.md#2. Mandatory Work Entry Sequence`, `tavall-docs/docs/quality/AGENT_ARCHITECTURE.md#9. Orchestration Model, Concurrency, Escalation, and Review Authority`

### Memory Plane Retrieval

![Memory Plane Retrieval](svg/memory-plane-providers.svg)

Sources: `tavall-docs/docs/architecture/TAVALL_AI_MEMORY_PLANE.md#Provider responsibilities`, `tavall-docs/docs/architecture/TAVALL_AI_MEMORY_PLANE.md#Authority and temporal precedence`, `tavall-docs/docs/architecture/TAVALL_AI_MEMORY_PLANE.md#Retrieval contract`

### Portable Tavall Skills

![Portable Tavall Skills](svg/portable-agent-skills.svg)

Sources: `tavall-docs/docs/quality/AGENT_ARCHITECTURE.md#1. Core Architectural Principle`, `tavall-ai/docs/technical/TAVALL_AI_PORTABLE_SKILLS_MIGRATION.md#Discovery, consumers and migration map`

### Agent Provider Continuity

![Agent Provider Continuity](svg/provider-continuity.svg)

Sources: `tavall-ai/docs/design/TAVALL_AGENT_PROVIDER_CONTINUITY_FINAL_DRAFT.md#Provider-agnostic continuity contract and remaining acceptance`, `tavall-ai/docs/design/TAVALL_AGENT_PROVIDER_CONTINUITY_FINAL_DRAFT.md#Lifecycle and failure handling`

### Java Coding Verification

![Java Coding Verification](svg/java-coding-proof.svg)

Sources: `tavall-ai/docs/design/TAVALL_JAVA_CODING_AGENT_FINAL_DRAFT.md#Java coding workflow`

## Code architecture

### Primary Module Types

![Primary Module Types](svg/module-primary-taxonomy.svg)

Sources: `tavall-docs/docs/quality/MODULE_TYPES.md#Canonical Module Types`, `tavall-docs/docs/quality/MODULE_TYPES.md#Classification Rules`

### Secondary Module Roles

![Secondary Module Roles](svg/module-secondary-roles.svg)

Sources: `tavall-docs/docs/quality/MODULE_TYPES.md#Secondary responsibility roles`, `tavall-docs/docs/quality/MODULE_TYPES.md#Classification Rules`

### Filesystem Module Composition

![Filesystem Module Composition](svg/filesystem-module-composition.svg)

Sources: `tavall-docs/docs/quality/MODULE_TYPES.md#Concrete fan-in example: verified Filesystem modules`

### Typed Dependency Injection

![Typed Dependency Injection](svg/typed-dependency-injection.svg)

Sources: `tavall-docs/docs/quality/CODE_ARCHITECTURE.md#Interfaces and Abstractions`, `tavall-docs/docs/quality/CODE_ARCHITECTURE.md#DependencyAccess Rule`

### Direct Java Capability

![Direct Java Capability](svg/java-capability-adapters.svg)

Sources: `tavall-docs/docs/quality/CODE_ARCHITECTURE.md#Direct Java Capability and Adapter Default`

### Class Role Ownership

![Class Role Ownership](svg/class-role-ownership.svg)

Sources: `tavall-docs/docs/quality/code-architecture/CLASSES.md#Class Role Ownership Graph (Conceptual)`

### Typed Adapter Delegation

![Typed Adapter Delegation](svg/typed-input-adapter.svg)

Sources: `tavall-docs/docs/quality/code-architecture/HANDLERS.md#Input Adapter Pattern`, `tavall-docs/docs/quality/code-architecture/BUILDERS.md#Request Builder Pattern`, `tavall-docs/docs/quality/code-architecture/BUILDERS.md#Result Builder Pattern`, `tavall-docs/docs/quality/code-architecture/REQUESTS_RESULTS_RESOLVERS_AND_FORMATTERS.md#Request Pattern`, `tavall-docs/docs/quality/code-architecture/REQUESTS_RESULTS_RESOLVERS_AND_FORMATTERS.md#Result Pattern`

### Validation Before Mutation

![Validation Before Mutation](svg/typed-validation.svg)

Sources: `tavall-docs/docs/quality/code-architecture/VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md#Validation Pattern`

### Managed Generation Cleanup

![Managed Generation Cleanup](svg/runtime-generation-cleanup.svg)

Sources: `tavall-docs/docs/quality/code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md#Lifecycle and Cleanup`, `tavall-docs/docs/quality/code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md#Module and Generation Lookup`

### Orchestration Responsibility

![Orchestration Responsibility](svg/orchestration-responsibility.svg)

Sources: `tavall-docs/docs/quality/code-architecture/DEPENDENCY_INJECTION_AND_ORCHESTRATION.md#Orchestration Pattern`

### Method State Ownership

![Method State Ownership](svg/tavall-method-state.svg)

Sources: `tavall-docs/docs/quality/code-architecture/METHODS.md#Data State and Method Name Contracts`

## Cloud & NLEW

### NLEW Ownership Boundaries

![NLEW Ownership Boundaries](svg/nlew-ownership.svg)

Sources: `tavall-docs/docs/quality/NLEW_AND_SERVICE_OWNERSHIP.md#Canonical rule`, `tavall-docs/docs/quality/NLEW_AND_SERVICE_OWNERSHIP.md#NLEW responsibilities`

### Registered Service Placement

![Registered Service Placement](svg/nlew-service-placement.svg)

Sources: `tavall-docs/docs/quality/NLEW_AND_SERVICE_OWNERSHIP.md#Service default`

### Cloud CONTROL Dispatch

![Cloud CONTROL Dispatch](svg/cloud-control-dispatch.svg)

Sources: `tavall-cloud/docs/architecture/TAVALL_CLOUD_SYSTEM_FINAL_DRAFT.md#Boundaries`

### Cloud Executor Acquisition

![Cloud Executor Acquisition](svg/cloud-executor-acquisition.svg)

Sources: `tavall-cloud/docs/architecture/TAVALL_CLOUD_SYSTEM_FINAL_DRAFT.md#Shared Executor and Compute Pools (2026-10-30)`, `tavall-docs/docs/quality/NLEW_AND_SERVICE_OWNERSHIP.md#Executor lifecycle: durable shared by default`

### Blue Green Traffic Promotion

![Blue Green Traffic Promotion](svg/production-traffic-promotion.svg)

Sources: `tavall-docs/docs/quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md#Step 2: Dry-Run Plan for Target Environment`, `tavall-docs/docs/quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md#Step 3: Apply Deployment to Target Environment`, `tavall-docs/docs/quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md#Step 4: Verify Runtime Health`, `tavall-docs/docs/quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md#Step 5: Production Traffic Promotion (A/B)`, `tavall-docs/docs/quality/TAVALL_SERVICE_RELEASE_ON_A_DIME_RUNBOOK.md#Step 6: Rollback Procedure (Emergency or Failed Health)`, `tavall-cloud/docs/deployment/SERVICE_DEPLOYMENT_FINAL_DRAFT.md#Shared environment placement — issue #570`

### Cloud Inference Replica Lease

![Cloud Inference Replica Lease](svg/cloud-inference-lease.svg)

Sources: `tavall-cloud/docs/architecture/CLOUD_INFERENCE_CONTROL.md#Typed API`, `tavall-cloud/docs/architecture/CLOUD_INFERENCE_CONTROL.md#Durable state and provider setup`

### Typed File Distribution

![Typed File Distribution](svg/cloud-file-distribution.svg)

Sources: `tavall-cloud/docs/design/TYPED_FILE_DISTRIBUTION_FINAL_DRAFT.md#Distribution and activation boundary`

### Managed Service Inventory

![Managed Service Inventory](svg/cloud-managed-service-view.svg)

Sources: `tavall-cloud/docs/design/UNIFIED_MANAGED_SERVICE_INVENTORY_FINAL_DRAFT.md#Managed-service classification`, `tavall-cloud/docs/design/UNIFIED_MANAGED_SERVICE_INVENTORY_FINAL_DRAFT.md#Unified read model`

### Cloud Live State Boundary

![Cloud Live State Boundary](svg/cloud-live-state.svg)

Sources: `tavall-cloud/docs/architecture/CLOUD_RUNTIME_ORCHESTRATION.md#Cloud Job and environment live-state boundary`, `tavall-docs/notion/TAVALL_CLOUD_STORAGE_TOPOLOGY_AND_ENVIRONMENT_MATERIALIZATION.md#Authority correction 2026-09-20 — Storage is the durable Cloud materialization boundary`

### Cloud Deployment Provider Boundary

![Cloud Deployment Provider Boundary](svg/cloud-deployment-provider.svg)

Sources: `tavall-docs/notion/TAVALL_CLOUD_DEPLOYMENT_AND_SCALING_INTEGRATION.md#Decisions Introduced or Corrected`

## Delivery (Git/CI/CD)

### Git Branch Integration

![Git Branch Integration](svg/git-integration-branches.svg)

Sources: `tavall-docs/docs/quality/GIT_WORKFLOW.md#3. Branch and integration model`, `tavall-docs/docs/quality/GIT_WORKFLOW.md#3.2 Staging state, staging files, and staging branches`

### Stacked Pull Requests

![Stacked Pull Requests](svg/stacked-git-branches.svg)

Sources: `tavall-docs/docs/quality/GIT_WORKFLOW.md#Operational flows`, `tavall-docs/docs/quality/GIT_WORKFLOW.md#4.5 Stacked pull requests`

### CI Verification Ladder

![CI Verification Ladder](svg/ci-verification-ladder.svg)

Sources: `tavall-docs/docs/quality/CI_CD.md#Verification ladder: traditional CI is the last resort`, `tavall-docs/docs/quality/GIT_WORKFLOW.md#4.12 Staging fast path`

### Exact Source CI Composition

![Exact Source CI Composition](svg/exact-source-ci.svg)

Sources: `tavall-docs/docs/quality/CI_CD.md#Canonical model`, `tavall-docs/docs/quality/CI_CD.md#One Gradle system`, `tavall-docs/docs/quality/CI_CD.md#GitHub boundary`

### Build and Artifact Identity

![Build and Artifact Identity](svg/build-artifact-identity.svg)

Sources: `tavall-docs/docs/quality/VERSIONING.md#Identity Layers`

### Typed CI Submission

![Typed CI Submission](svg/ci-typed-submission.svg)

Sources: `tavall-ci/docs/design/modules/TAVALL_CI_CLI_DESIGN.md#Design Contract`

## Web & Account

### Account MCP Access Tiers

![Account MCP Access Tiers](svg/account-mcp-access.svg)

Sources: `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Access tiers and routes`, `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Account caller and permission contract`, `notion:40438458ddfd816baf92d750a265fc99#MCP connector projections`

### Tavall MCP Call Gates

![Tavall MCP Call Gates](svg/tavall-mcp-call-gates.svg)

Sources: `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Tavall connector product tools and per-account federation (`/mcp/tavall`) — 2026-11-25`

### Web and MCP Ingress

![Web and MCP Ingress](svg/web-mcp-ingress.svg)

Sources: `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Canonical topology`, `tavall-web/docs/architecture/TAVALL_WEB_HOST_AND_MCP_ROUTING.md#Apache direct-route / continuity rule`

### Creator Domain Activation

![Creator Domain Activation](svg/creator-custom-domain.svg)

Sources: `tavall-web/docs/design/CREATOR_DOMAINS_DESIGN.md#Domain lifecycle`

### Passwordless Account Activation

![Passwordless Account Activation](svg/account-factor-enrollment.svg)

Sources: `tavall-web/docs/design/TAVALL_ACCOUNT_MFA_DESIGN.md#Passwordless email signup and sign-in`, `tavall-web/docs/design/TAVALL_ACCOUNT_MFA_DESIGN.md#SSO sign-in`

### Organization Dashboard Authority

![Organization Dashboard Authority](svg/organization-dashboard.svg)

Sources: `tavall-web/docs/design/ORGANIZATION_UNIFIED_DASHBOARD.md#Resolution flow`

### Web Frontend Rendering

![Web Frontend Rendering](svg/web-frontend-rendering.svg)

Sources: `tavall-web/docs/design/TAVALL_WEB_FRONTEND_FRAMEWORK_DESIGN.md#Composition`, `tavall-web/docs/design/modules/TAVALL_WEB_FRONTEND_SPRING_DESIGN.md#Runtime / Interaction Flows`

### Account Social Connection

![Account Social Connection](svg/account-social-connection.svg)

Sources: `tavall-web/docs/technical/ACCOUNT_SOCIAL_CONNECTIONS.md#Current source boundary`, `tavall-content/docs/technical/CONTENT_ACCOUNT_CONNECTIONS_V0.md#4. End-to-end link contract`

### Organization Content Studio Enrollment

![Organization Content Studio Enrollment](svg/organization-enrollment.svg)

Sources: `tavall-web/docs/technical/ACCOUNT_ORGANIZATION_CREATION.md#Explicit Content enrollment contract`

### Frontend Build and Bindings

![Frontend Build and Bindings](svg/frontend-symbol-build.svg)

Sources: `tavall-web/docs/design/modules/TAVALL_WEB_FRONTEND_GRADLE_DESIGN.md#Design Contract`, `tavall-web/docs/design/modules/TAVALL_WEB_FRONTEND_CODEGEN_DESIGN.md#Design Contract`

## Docs & Work tracking

### Documentation Surface Placement

![Documentation Surface Placement](svg/documentation-placement.svg)

Sources: `tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md#Default placement rules`, `tavall-docs/docs/quality/DOCUMENT_TYPES.md#Type Map`

### Documentation Types

![Documentation Types](svg/document-type-map.svg)

Sources: `tavall-docs/docs/quality/DOCUMENT_TYPES.md#Type Map`

### Work Graph Intake

![Work Graph Intake](svg/work-graph-intake.svg)

Sources: `tavall-docs/docs/quality/WORK_TRACKING.md#2. Ownership graph`, `tavall-docs/docs/quality/WORK_TRACKING.md#6. Completion and evidence`

### Work Graph Authority

![Work Graph Authority](svg/work-graph-owners.svg)

Sources: `tavall-docs/docs/technical/TAVALL_WORK_GRAPH_CROSS_SYSTEM_SYNC_TECHNICAL_DESIGN.md#Authority by field and object (not four task databases)`, `tavall-qa/docs/technical/TAVALL_QA_TASK_BOARD_TECHNICAL_DESIGN.md#Ownership map`

### System Document Lifecycle

![System Document Lifecycle](svg/documentation-lifecycle.svg)

Sources: `tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md#3. System Document Lifecycle and Naming`, `tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md#Promotion Rules`

### QA Worker Continuation

![QA Worker Continuation](svg/qa-worker-continuation.svg)

Sources: `tavall-qa/docs/technical/TAVALL_QA_TASK_BOARD_TECHNICAL_DESIGN.md#Durable execution leases and provider-neutral checkpoints`

### Optional Documentation Placement

![Optional Documentation Placement](svg/optional-document-placement.svg)

Sources: `tavall-docs/docs/quality/DOCUMENTATION_STANDARDS.md#Default placement rules`, `tavall-docs/docs/quality/DOCUMENT_TYPES.md#Type Map`

## Data

### Typed State Ownership

![Typed State Ownership](svg/typed-state-owners.svg)

Sources: `tavall-docs/docs/quality/code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md#Classify State Before Naming It`, `tavall-docs/docs/quality/code-architecture/APPLICATION_OWNED_MUTABLE_MAPS.md#Classification Rule`

### PostgreSQL Authoritative Mutation

![PostgreSQL Authoritative Mutation](svg/postgres-authoritative-mutation.svg)

Sources: `tavall-docs/docs/quality/code-architecture/REGISTRIES_CACHES_AND_REPOSITORIES.md#Cross-Storage Mutation`, `tavall-docs/docs/quality/code-architecture/ENTITY_PERSISTENCE.md#Transaction Rules`

### Database Schema Rollout

![Database Schema Rollout](svg/database-rollout-schema.svg)

Sources: `tavall-docs/docs/quality/DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md#6.2 Backward Compatibility Window (Expand / Contract)`

### Staging Database Isolation

![Staging Database Isolation](svg/staging-database-isolation.svg)

Sources: `tavall-docs/docs/quality/DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md#3.3 Staging database replicas`

## Platform

### Tavall CLI Composition

![Tavall CLI Composition](svg/tavall-cli-composition.svg)

Sources: `tavall-docs/docs/architecture/CLI_ARCHITECTURE.md#2. Canonical Ownership and Dependency Model`

### Third Party Tool Boundary

![Third Party Tool Boundary](svg/typed-third-party-boundary.svg)

Sources: `tavall-docs/docs/quality/code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md#Canonical Wrapper Rule`, `tavall-docs/docs/quality/code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md#Consumer Rule`, `tavall-docs/docs/quality/code-architecture/THIRD_PARTY_TOOL_BOUNDARIES.md#API And Provider Shape`

## Product

### Commerce Purchase and Fulfillment

![Commerce Purchase and Fulfillment](svg/commerce-fulfillment.svg)

Sources: `tavall-commerce/docs/design/TAVALL_COMMERCE_DESIGN.md#Purchase and fulfillment`

### Editorial Publication Handoff

![Editorial Publication Handoff](svg/content-editorial-publishing.svg)

Sources: `tavall-content/docs/design/EDITORIAL_CHANNEL_REGISTRY_FINAL_DRAFT_NHV.md#Flow 2: Content -> Account -> Auto Post -> Analytics Handoff`

### Structured Clip Edit Proof

![Structured Clip Edit Proof](svg/content-structured-edit.svg)

Sources: `tavall-content/docs/design/STRUCTURED_CLIP_EDITS_FINAL_DRAFT_NHV.md#Flow 1: Deterministic Edit Plan -> Compliance -> Render Preview -> Approval`

### Content Render Runtime

![Content Render Runtime](svg/content-render-runtime.svg)

Sources: `tavall-content/docs/technical/CONTENT_RENDER_WORKER_RUNTIME_TECHNICAL_DESIGN.md#24. Render-only execution and shared media configuration`

### Public Content Editorial Save

![Public Content Editorial Save](svg/content-editorial-save.svg)

Sources: `tavall-content/docs/design/PUBLIC_SITE_CONTENT_DESIGN.md#Editorial save`

### Public Content Read

![Public Content Read](svg/content-public-read.svg)

Sources: `tavall-content/docs/design/PUBLIC_SITE_CONTENT_DESIGN.md#Public request`

### Auto Post Feature Composition

![Auto Post Feature Composition](svg/content-auto-post-composition.svg)

Sources: `tavall-content/docs/technical/AUTO_POST_SYSTEM.md#Tested feature flow (deterministic E2E)`

### YouTube Read Authorization

![YouTube Read Authorization](svg/youtube-read-authorization.svg)

Sources: `tavall-content/docs/technical/YOUTUBE_ACCOUNT_AUTHORIZATION.md#Implemented boundary`, `tavall-content/docs/technical/CONTENT_AUTO_ACCOUNT_SYSTEM.md#Provider boundary reconciliation (October 13, 2026)`

### Campaign Publication and Submission

![Campaign Publication and Submission](svg/content-campaign-publication.svg)

Sources: `tavall-content/docs/design/CONTENT_STUDIO_DESIGN.md#Planned campaign-to-publication workflow`

### Content Render Job

![Content Render Job](svg/content-render-job.svg)

Sources: `tavall-content/docs/technical/CLIP_EDITOR.md#Rendering a timeline`, `tavall-content/docs/technical/CLIP_EDITOR.md#Quality gate`

### Source Clip Generation

![Source Clip Generation](svg/source-clip-generation.svg)

Sources: `tavall-content/docs/technical/CLIP_LIBRARY.md#Generating from a source`, `tavall-content/docs/technical/CLIP_LIBRARY.md#Projection`

### Generation Guidance Precedence

![Generation Guidance Precedence](svg/generation-guidance-precedence.svg)

Sources: `tavall-content/docs/technical/GENERATION_GUIDANCE.md#Precedence`, `tavall-content/docs/technical/GENERATION_GUIDANCE.md#Deterministic enforcement`, `tavall-content/docs/technical/CLIP_SEGMENT_ANNOTATIONS.md#Provenance`

### TikTok Native Audio

![TikTok Native Audio](svg/tiktok-native-audio.svg)

Sources: `tavall-content/docs/technical/TIKTOK_AUDIO_LOCK.md#Canonical flow`

### TikTok Publishing Boundary

![TikTok Publishing Boundary](svg/tiktok-publishing-boundary.svg)

Sources: `tavall-content/docs/technical/TIKTOK_PUBLISHING_INTEGRATION.md#Boundary`
