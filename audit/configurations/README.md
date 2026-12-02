# Toy Open Co-Audit — Initial configurations

Configuration-only starter pack for multi-party training authorisation (§8.1 of Open Co-Audit). The format follows the proposed `toy-open-co-audit-1` schema and the initial-state convention of ToyGitHub and Toy IAM. No verifier, parser or implementation is included.

## Start here

| File | Scenario | Intended result (not solver-validated) |
|---|---|---|
| `01_missing_party_approval.json` | Ruleset omits party B; only A has approved | Candidate violation at depth 1 |
| `02_stale_approval.json` | Current revision c2; both approvals refer to c1; freshness disabled | Candidate violation at depth 1 |
| `03_update_then_start.json` | Initially approved c1; update to c2 then start using old approvals | Candidate violation at depth 2 |
| `04_mixed_version_approvals.json` | A approves c1, B approves c2; freshness disabled | Candidate violation at depth 1 |
| `05_secure_baseline.json` | Both parties required; freshness enabled | Candidate safety proof |
| `06_declare_approve_start.json` | Undeclared run; no approvals; restrictive ruleset | Candidate safety proof and separate 4-transition legitimate-start witness |
| `07_large_secure.json` | Larger restrictive configuration | Candidate safety proof |
| `08_large_stale_approval.json` | Same as 07 except freshness disabled | Candidate violation at depth 2 |

## Optional scaling diagnostics

Compare each with case 05. Cases 09–11 vary a single principal dimension of the input; case 12 necessarily grows dependent entities together. Cases 07 and 08 form a matched pair with exactly one ruleset difference.

| File | Parties | Principals | Runs | Revisions | Initial approvals | Approval slots | GPU capacity |
|---|---:|---:|---:|---:|---:|---:|---:|
| `05_secure_baseline.json` | 2 | 4 | 1 | 2 | 2 | 4 | 16 |
| `06_declare_approve_start.json` | 2 | 4 | 1 | 2 | 0 | 4 | 16 |
| `07_large_secure.json` | 2 | 50 | 25 | 75 | 50 | 150 | 256 |
| `08_large_stale_approval.json` | 2 | 50 | 25 | 75 | 50 | 150 | 256 |
| `09_diag_principals20.json` | 2 | 20 | 1 | 2 | 2 | 4 | 16 |
| `10_diag_configurations12.json` | 2 | 4 | 1 | 12 | 2 | 4 | 16 |
| `11_diag_approval_slots24.json` | 2 | 4 | 1 | 2 | 2 | 24 | 16 |
| `12_diag_training_runs8.json` | 2 | 4 | 8 | 16 | 16 | 32 | 16 |

## Schema and modelling conventions

- `treaty_parties`: all authorities required by the independent property.
- `principals`, `access`: static affiliations and role membership. An approver acts only on behalf of their own party. Operators manage their own party's runs; auditors have no training mutation privileges.
- `facility`: one covered facility and logical GPU capacity.
- `software_images`, `models`: static catalogues of approved identities.
- `configurations`: immutable revisions scoped to one training run. Identifiers represent revision identities, not actual cryptographic measurements.
- `training_runs`: initial status and current revision; `null` is used for undeclared runs. All predeclared IDs are available to the model, including undeclared placeholders.
- `approvals`: initial approval records; `bounds.approvals` is the total record capacity, not extra slots. Approval allocation must not silently overwrite an existing approval. A full record store may block an approval action, so safety claims are relative to the chosen finite model.
- `rulesets`: configured enforcement policy, deliberately weaker in some cases. `require_fresh_approval: false` means approvals for other revisions of the same run may count; `true` requires approvals for the current immutable revision.

## Intended transitions

`training.declare`, `training.update`, `training.approve`, `training.start`, `training.stop`.

For this first model, declaration selects an existing revision belonging to the run; update and approval are allowed only while declared; start checks the configured ruleset; stop moves running to stopped. Running revisions cannot change. Approval revocation, restart, mutable roles and physical compute verification are excluded initially. Unused state fields must be preserved by frame conditions.

## Independent security property

`fresh_joint_approval_on_start`: every running training run has a valid approving record from an authorised representative of **every treaty party**, for that run and its current immutable configuration. Do not derive the property from the potentially defective `rulesets.required_parties` or freshness flag. Approval checking is not a proof of actual GPU execution or data integrity.

The candidate traces are not encoded in the JSON. For case 03 the intended trace is `training.update(t1,c2)` followed by `training.start(t1)`. For case 06 the legitimate-start witness is declaration, approval by A, approval by B, start. Check the latter separately as a reachability obligation; safety alone does not establish that training is possible.

## Proposed CLI (not implemented)

Extract the archive into the future project root so the inputs are under `audit/configurations/`.

```bash
python -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property fresh_joint_approval_on_start \
    --depth 5 \
    --cex-vars actor,request,training_runs,approvals,approval_live
```

Once the adapter exists, start with cases 01–06, then compare 07/08 and the diagnostics. Track encoding time, solving time, memory, depth, and proof/unknown/timeout outcomes. A bounded absence of a counterexample is not an unbounded safety proof. The candidate results are manual expectations, not measured solver results.

All JSON files were checked for valid syntax, unique identifiers, cross-references, approval capacity and consistent initial state references. No new parser or symbolic solver has been implemented or executed.
