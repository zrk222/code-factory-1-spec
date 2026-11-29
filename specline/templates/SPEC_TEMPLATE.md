# Spec: {name}
Status: draft | approved
SpecFactor-target: 0.75–2.5

## MUST — Functional core
### Description
<what this feature does, for whom>

### User roles
- <role>

### Requirements (EARS)
<!-- Every requirement uses an EARS keyword: shall / When / While / If / Where.
     Name each fact and outcome in backticks, and reuse the same names in the scenarios below. -->
- When `<fact>` is true, the system shall return `<Outcome>`.
- If no rule matches, the system shall return `<Fallback outcome>`.

### Acceptance criteria (Gherkin)
```gherkin
Scenario: <outcome scenario>
  Given a request where `<fact>` is true
  When the request is processed
  Then the system returns `<Outcome>`

Scenario: fallback
  Given a request matching no rule
  When the request is processed
  Then the system returns `<Fallback outcome>`
```

## SHOULD — Technical/structural
<!-- ADR references and the API contract (OpenAPI path or interface). Keep requirement
     literals out of this section: repeating them here hides whether the requirements are tested. -->

## SHOULD NOT — Implementation details
<!-- Leave the "how" to the plan/tasks unless it is a systemic invariant -->

## Non-goals
<!-- What this feature will not do, so agents know what not to build -->
- <what this feature will not do>

## Risks and rollback
<!-- What could go wrong, and how to undo it. Keep requirement literals out of this section. -->
- Risk: <what could go wrong>
- Rollback: <how to undo it>

## Decision logic (factory candidates)
<!-- Ordered business rules over extracted facts. specline handoff compiles
     these via HSF instead of letting agents improvise them. -->
| # | if | then |
|---|----|------|
