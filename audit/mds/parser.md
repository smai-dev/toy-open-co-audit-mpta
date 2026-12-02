# Toy Open Co-Audit Configuration Parser

The parser follows the `parse`, `validate`, `load` structure of ToyGitHub. It reads a concrete JSON configuration, constructs the immutable records defined in `definitions.py`, and checks their structural consistency. It neither creates SMT terms nor verifies security properties.

## 1. Parsing and verification boundary

```text
JSON configuration
        |
        v
    parser.py
        |  parse -> validate
        v
Immutable Configuration
        |
        v
    specifier.py
        |
        v
Symbolic state, Init, Trans, Lemmas, Property
```

A valid input need not be treaty-compliant. Missing approvals, stale approvals, mixed revisions and weak rulesets are legitimate inputs to the verification engine. Requiring joint approval in the parser would hide the very violations that the solver is intended to discover.

## 2. Schema and record construction

The supported schema is `toy-open-co-audit-1`. The following table maps JSON fields to the existing Python dataclasses. Records are stored as tuples, while access grants and required party lists are stored as frozensets. No symbolic datatypes are instantiated here.

| JSON field | Python type | Purpose |
|---|---|---|
| `treaty_parties` | `tuple[TreatyParty, ...]` | Treaty authorities |
| `principals` | `tuple[Principal, ...]` | Identities and fixed affiliations |
| `facility` | `Facility` | Covered facility and aggregate GPU capacity |
| `software_images` | `tuple[SoftwareImage, ...]` | Immutable image catalogue |
| `models` | `tuple[Model, ...]` | Immutable model catalogue |
| `configurations` | `tuple[TrainingConfiguration, ...]` | Immutable training revisions |
| `training_runs` | `tuple[TrainingRun, ...]` | Initial training state |
| `approvals` | `tuple[Approval, ...]` | Initial approval records |
| `access` | `Access` | Operator, approver, auditor grants |
| `rulesets` | `tuple[Ruleset, ...]` | Configured enforcement policy |
| `bounds.approvals` | `int` | Total approval-slot capacity |

## 3. Concrete validation helpers

| Function | Contract |
|---|---|
| `_string` | Nonempty string; empty strings reserved for symbolic sentinels |
| `_boolean` | Exact Python Boolean, without coercion |
| `_integer` | Exact Python integer with a lower bound (not Boolean) |
| `_string_list` | Array of unique nonempty strings, returned as a frozenset |
| `_object` | JSON object |
| `_entries` | Array of JSON objects, preserving input order; absent array defaults to empty |
| `_unique` | Reject duplicate keys within a collection |

`parse()` follows the numbered stages in the source: schema, facility, entities, access, rulesets, bounds, construction, validation, return. Required scalar fields are checked explicitly. Like the ToyGitHub parser, fields outside the supported schema are not interpreted; verification settings must be supplied separately to the verifier, not in the JSON.

## 4. Entity consistency

Write `P`, `U`, `B`, `M`, `T`, `C`, `A` for the finite sets of party, principal, image, model, run, revision and approval identifiers respectively. The mathematical conditions below describe concrete parser checks. They are not emitted as SMT formulas.

### 4.1 Identity and affiliation

- Identifiers must be nonempty and unique within their own entity collection.
- At least one treaty party, principal and training run is required. The supplied benchmarks use two parties; the schema also permits a degenerate one-party instance.
- `Party(u) ∈ P` for each principal `u`.
- `Owner(Facility) ∈ P` and `Owner(t) ∈ P` for every run `t`.
- A run's owner need not be the facility owner: the existing authorization engine checks operator affiliation against run ownership.
- `Capacity(Facility) ≥ 0`.

### 4.2 Immutable catalogues

For each revision `c`:

```text
Run(c) ∈ T
∧ Image(c) ∈ B
∧ Model(c) ∈ M
∧ GPUCount(c) > 0
```

Image/model approval flags must be Boolean. Unapproved images/models are not rejected. A revision can request more GPUs than the facility provides; such a revision is structurally representable but cannot be started under the current start guard. Initial running demand is not checked by the parser, because `resource_capacity` must remain a genuine verification obligation.

### 4.3 Initial training lifecycle

The status belongs to `{undeclared, declared, running, stopped}`.

```text
Status(t) = undeclared  => Current(t) = None
Status(t) != undeclared => Current(t) ∈ C ∧ Run(Current(t)) = ID(t)
```

`None` becomes the empty SMT string only when the specifier constructs the initial-state term. The parser does not perform that conversion. An undeclared run may have no available revision, which may prevent any subsequent declaration. This is a feasibility question, not a malformed reference.

## 5. Initial approvals and capacity

For each imported approval `a`:

```text
Issuer(a) ∈ U
∧ Run(a) ∈ T
∧ Configuration(a) ∈ C
∧ Run(Configuration(a)) = Run(a)
∧ Approved(a) ∈ {true, false}
```

An imported approval is not presumed to be eligible. Its issuer can be a known principal without approval permission. Its revision may be stale, its flag false, and its referenced run undeclared. The authorization predicate determines which records count. Duplicate approval content with distinct IDs is permitted, consistently with the current `training.approve` transition; unlike ToyGitHub's initial review deduplication, this model checks distinct treaty parties rather than counts of distinct reviewers.

Let `m = len(approvals)` and `N = bounds.approvals`. Require `0 ≤ m ≤ N`. The bound is the total capacity including existing records. Preserve initial record order so that the specifier places them into slots `0` through `m-1`. The remaining slots have generated IDs `_approval_slot_0__` through `_approval_slot_{N-m-1}__`; the parser rejects actual collisions with these IDs, matching `_slot_ids()`.

Zero capacity is supported when no initial records exist. A full record store may block approval creation; proofs remain relative to this finite capacity.

## 6. Access permissions and configured policy

```text
Operators ⊆ U
Approvers ⊆ U
Auditors ⊆ U
RequiredParties(rule) ⊆ P
Fresh(rule) ∈ {true, false}
```

Exactly one ruleset must target the single covered facility. The required party set may be empty or a proper subset of the treaty parties. Freshness may be false. Roles may overlap: the parser does not impose an additional separation-of-duty property. Auditor-only identities have no mutating permissions under the current action catalogue.

The freshness flag stays a Python Boolean, matching the latest generated authorization engine and property module. A future SMT Boolean representation would be constructed in the specifier, not in this parser.

## 7. Fields and defaults

| Field | Default |
|---|---|
| Entity arrays | Empty tuple if absent, subject to mandatory-entity checks |
| Access role arrays | Empty frozenset |
| `training_run.status` | `undeclared` |
| `training_run.current_configuration` | `None` |
| `approval.approved` | `true` |
| `ruleset.required_parties` | Empty frozenset |
| `ruleset.require_fresh_approval` | `false` |
| `bounds.approvals` | Required explicitly |
| `software_image.approved`, `model.approved` | Required explicitly |

Boolean values are rejected where integers are expected. Missing required scalar fields and malformed records raise `ValueError`. JSON syntax and file-system errors propagate from `load()`.

## 8. Usage

From the project root (with the existing `audit/definitions.py`, `utils.py` and CVC5 dependency available):

```python
from audit.parser import load

cfg = load("audit/configurations/03_update_then_start.json")
print(cfg.training_runs[0])
print(cfg.rulesets[0].require_fresh_approval)  # False
print(cfg.approval_capacity)                 # 4
```

The existing `build_spec()` calls `parse(json_data)` when given a decoded JSON dictionary. It can also receive a `Configuration` object; callers constructing such objects manually should use `validate(cfg)` before passing them to the specifier.

## 9. Verification boundaries

The parser accepts all twelve existing configuration scenarios, including intentionally weak enforcement policies. It does not evaluate action guards, predict a counterexample, prove a property, infer lemmas or validate physical evidence. Those are separate responsibilities. No regular expression matching or symbolic terms are used in `parser.py`.
