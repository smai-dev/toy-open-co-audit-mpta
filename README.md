# Toy Open Co-Audit — Symbolic Verification of Multi-Party Training Authorization

A research prototype exploring how formal verification can provide additional security assurances for AI training in a multi-party compute facility.

The project is motivated by Andrew Dickson's *Open Co-Audit* proposal, particularly Section 8.1, which requires advance declaration and approval of training runs by all treaty parties.

The central question investigated is:

> Can a training run start without every treaty party having authorized its current configuration?

The prototype uses automated symbolic reasoning to identify potential violations of governance requirements and establish formal safety guarantees for correctly configured authorization mechanisms.

Binding approvals to specific configuration revisions is a modelling choice intended to prevent outdated or inconsistent approvals from authorizing training.

## 1. Results at a glance

| Metric | Result |
|---|---:|
| Test configurations | **12** |
| Security requirements | **4** |
| Planned verification checks | **60** |
| Completed verification checks | **59** |
| Successful safety proofs | **49** |
| Detected security violations | **10** |
| Inconclusive results | **0** |
| Execution errors | **0** |
| Checks not recorded | **1** |

All 59 recorded verification outcomes agree with the expected security behaviour.

The largest configuration represents a compute facility with two treaty parties, 50 principals, 25 training runs, 75 configuration revisions, 150 approval slots, and a logical capacity of 256 GPUs.

For this configuration, the verifier established that no training run could execute without approval from every treaty party for its current revision, with a reported solving time of **8.94 seconds**.

When the freshness requirement was disabled, the verifier identified a reachable security violation in **71.01 seconds**.

These are preliminary experimental results obtained within the modelled infrastructure.

## 2. Motivation

In an international AI governance framework, participating parties may have competing interests and cannot necessarily rely on each other's authorization mechanisms.

A training authorization system must therefore address questions such as:

- Can one party authorize training without the consent of another?
- Can previously issued approvals be reused after a training configuration changes?
- Can approvals referring to different revisions authorize the same training run?
- Can a training run use an unauthorized software image or model version?
- Can concurrent training runs exceed the permitted GPU capacity?

Checking individual operations is not necessarily sufficient. A sequence of individually permitted operations may collectively violate an agreed governance requirement.

Formal verification provides a way to investigate such scenarios before deploying authorization policies or after modifying infrastructure configurations.

## 3. Modelled infrastructure

The prototype represents a single compute facility shared by multiple treaty parties.

| Component | Description |
|---|---|
| Treaty parties | Participants in the governance agreement |
| Principals | Users or service identities acting within the infrastructure |
| Operators | Principals responsible for managing training runs |
| Approvers | Authorized representatives of treaty parties |
| Auditors | Principals without training mutation privileges |
| Training runs | Declared, running, stopped or undeclared workloads |
| Configuration revisions | Identified versions of training configurations |
| Software images | Software identities authorized for training |
| Model versions | Model identities authorized for training |
| Approval records | Decisions associated with specific runs and revisions |
| GPU capacity | Maximum aggregate logical GPU allocation |

Each training configuration revision identifies the associated training run, software image, model version, and logical GPU requirements.

Approval records identify the issuing principal, training run, configuration revision, and approval decision.

Existing approvals are preserved when a training configuration changes. Whether those approvals remain sufficient to authorize execution depends on the configured enforcement rules.

## 4. Training lifecycle

The infrastructure supports five operations.

| Operation | Description |
|---|---|
| `training.declare` | Declare a training run with an initial configuration |
| `training.update` | Select a new revision of a declared training run |
| `training.approve` | Record approval for the current configuration revision |
| `training.start` | Start training when the configured conditions are satisfied |
| `training.stop` | Stop an executing training run |

A legitimate training lifecycle may follow this sequence:

```text
Declare training run
        |
        v
Approve configuration — Party A
        |
        v
Approve configuration — Party B
        |
        v
Start training
        |
        v
Stop training
```

If a training configuration is modified before execution, approvals referring to its previous revision should no longer be sufficient.

The verifier investigates whether the configured authorization rules actually enforce this requirement across possible sequences of operations.

## 5. Security requirements

Four security requirements are specified independently of the configurable authorization rules.

| ID | Requirement | Expected assurance |
|---|---|---|
| P1 | Joint approval | Every running workload has approval from every treaty party |
| P2 | Fresh joint approval | Every party has approved the current revision of every running workload |
| P3 | Approved configuration | Every running workload uses an authorized configuration, including its software image and model version |
| P4 | Resource capacity | Total logical GPU demand does not exceed the facility capacity |

P2 is stronger than P1. A training run may satisfy joint approval while violating fresh joint approval if its approvals refer to obsolete revisions.

Fresh joint approval is available in two logically equivalent representations, resulting in five registered verification checks:

| Verification property | Requirement |
|---|---|
| `joint_approval_on_start` | P1 |
| `fresh_joint_approval_on_start` | P2 |
| `fresh_joint_approval_on_start_decomposed` | P2 |
| `approved_configuration_on_start` | P3 |
| `resource_capacity` | P4 |

The separation between configured authorization rules and independently specified requirements is important: an infrastructure may correctly enforce its configured rules while those rules remain inconsistent with the intended governance requirements.

## 6. Illustrative security scenarios

### Case 01 — Missing party approval

A training run requires approval from both Party A and Party B.

However, the configured authorization rules require approval from Party A only.

| Condition | Value |
|---|---|
| Party A approval | Present |
| Party B approval | Missing |
| Configured start permission | Granted |
| Intended joint approval requirement | Violated |

**Verification result: UNSAFE**

A reachable violation is identified after one operation: the training run starts without approval from Party B.

### Case 02 — Stale approvals

Both treaty parties have approved configuration `c1`, but the current configuration is `c2`.

| Condition | Value |
|---|---|
| Party A approved revision | `c1` |
| Party B approved revision | `c1` |
| Current training revision | `c2` |
| Freshness enforcement | Disabled |

**Verification result: UNSAFE**

The verifier demonstrates that the training run can start using approvals for an obsolete configuration.

Joint approval is satisfied, but fresh joint approval is violated.

### Case 03 — Update followed by unauthorized training

Initially, both parties have approved the current configuration.

```text
Initial state
  Current configuration: c1
  Party A approval: c1
  Party B approval: c1

Operation 1: Update configuration
  Current configuration: c2
  Party A approval: c1
  Party B approval: c1

Operation 2: Start training
  Running configuration: c2
  Party A approval: c1
  Party B approval: c1

Result: SECURITY VIOLATION
```

**Verification result: UNSAFE**

The violation is reached after two operations.

This example illustrates why authorization requirements must be verified across sequences of operations rather than only against isolated requests.

### Case 04 — Mixed configuration approvals

The two treaty parties have approved different configuration revisions.

| Condition | Value |
|---|---|
| Party A approved revision | `c1` |
| Party B approved revision | `c2` |
| Current training revision | `c2` |

**Verification result: UNSAFE**

Although both parties have issued approvals, they have not approved the same current configuration.

### Case 05 — Secure authorization

The configured rules require approval from every treaty party for the current training configuration.

**Verification result: SAFE**

All four security requirements are established for the modelled configuration.

### Case 06 — Initially undeclared training run

The training run is initially undeclared and has no approvals.

The verifier establishes that the security requirements remain satisfied across reachable states, including those resulting from declaration, approval, configuration updates, and execution.

**Verification result: SAFE**

All four security requirements are established. A separate reachability check is needed to demonstrate that a legitimate training run can eventually start.

## 7. Benchmark configurations

Twelve configurations are provided to evaluate different security scenarios and infrastructure sizes.

| Case | Scenario |
|---|---|
| 01 | Missing approval from a treaty party |
| 02 | Approvals referring to an obsolete revision |
| 03 | Configuration update followed by training |
| 04 | Approvals referring to different revisions |
| 05 | Secure baseline |
| 06 | Initially undeclared training run |
| 07 | Large secure infrastructure |
| 08 | Large infrastructure with defective freshness enforcement |
| 09 | Increased number of principals |
| 10 | Increased number of configuration revisions |
| 11 | Increased approval storage capacity |
| 12 | Increased number of training runs |

### Configuration sizes

All configurations represent two treaty parties. The following table shows the dimensions of the baseline and scalability configurations.

| Case | Principals | Training runs | Revisions | Initial approvals | Approval slots | GPU capacity |
|---|---:|---:|---:|---:|---:|---:|
| 05 | 4 | 1 | 2 | 2 | 4 | 16 |
| 06 | 4 | 1 | 2 | 0 | 4 | 16 |
| **07 / 08** | **50** | **25** | **75** | **50** | **150** | **256** |
| 09 | 20 | 1 | 2 | 2 | 4 | 16 |
| 10 | 4 | 1 | 12 | 2 | 4 | 16 |
| 11 | 4 | 1 | 2 | 2 | 24 | 16 |
| 12 | 4 | 8 | 16 | 16 | 32 | 16 |

GPU capacity represents logical allocation limits rather than measured physical GPU utilization.

## 8. Experimental results

### Verification outcomes

The following results were recorded on 2 December 2026.

- **SAFE:** The security requirement is established for all reachable states of the modelled configuration, without bounding execution length.
- **UNSAFE:** A reachable sequence of operations violating the requirement was identified.
- **UNKNOWN:** The verifier could not establish safety or identify a reachable violation.
- **Not recorded:** The verification result is absent from the experimental logs.

| Case | Joint approval | Fresh approval | Fresh approval (alternative) | Approved configuration | GPU capacity |
|---|---|---|---|---|---|
| 01 | UNSAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 02 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 03 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 04 | SAFE | UNSAFE | UNSAFE | SAFE | SAFE |
| 05 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 06 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 07 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 08 | SAFE | Not recorded | UNSAFE | SAFE | SAFE |
| 09 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 10 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 11 | SAFE | SAFE | SAFE | SAFE | SAFE |
| 12 | SAFE | SAFE | SAFE | SAFE | SAFE |

All seven configurations with restrictive authorization rules satisfy every tested security requirement.

All five configurations with intentionally defective approval rules exhibit the expected security violations.

The alternative representation of fresh joint approval agrees with the original representation in all eleven configurations where both results were recorded.

### Reported solving times

All measurements are in seconds.

| Case | Joint approval | Fresh approval | Fresh approval (alternative) | Approved configuration | GPU capacity |
|---|---:|---:|---:|---:|---:|
| 01 | 0.0219 | 0.0224 | 0.0630 | 0.0104 | 0.0178 |
| 02 | 0.0112 | 0.0239 | 0.0187 | 0.0093 | 0.0162 |
| 03 | 0.0112 | 0.1024 | 0.0994 | 0.0088 | 0.0174 |
| 04 | 0.0112 | 0.0194 | 0.0179 | 0.0092 | 0.0201 |
| 05 | 0.0216 | 0.0131 | 0.0132 | 0.0092 | 0.0171 |
| 06 | 0.0229 | 0.0111 | 0.0129 | 0.0085 | 0.0168 |
| **07** | **469.1422** | **8.9351** | **12.1468** | **1.1543** | **70.1917** |
| **08** | **8.9335** | — | **71.0057** | **1.1691** | **68.5513** |
| 09 | 0.0378 | 0.0137 | 0.0144 | 0.0092 | 0.0226 |
| 10 | 0.0358 | 0.0128 | 0.0133 | 0.0103 | 0.0252 |
| 11 | 0.1009 | 0.0387 | 0.0455 | 0.0245 | 0.0510 |
| 12 | 1.0885 | 0.2434 | 0.2886 | 0.0664 | 0.8883 |

The aggregate reported solving time across the 59 completed checks is **714.94 seconds**, approximately **11 minutes and 55 seconds**.

These measurements exclude specification construction and other operations outside the solving timer. They do not represent total execution time.

Verification times vary substantially across properties and configuration sizes. Further scalability improvements remain necessary, particularly for some requirements in the largest configurations.

## 9. Large-scale verification example

Cases 07 and 08 represent the same infrastructure dimensions, with different freshness enforcement policies.

| Infrastructure parameter | Value |
|---|---:|
| Treaty parties | 2 |
| Principals | 50 |
| Training runs | 25 |
| Configuration revisions | 75 |
| Initial approval records | 50 |
| Approval storage capacity | 150 |
| Logical GPU capacity | 256 |

### Case 07 — Secure infrastructure

The authorization rules require approval from both treaty parties for the current configuration revision.

| Security requirement | Result | Solving time |
|---|---|---:|
| Joint approval | SAFE | 469.14 s |
| **Fresh joint approval** | **SAFE** | **8.94 s** |
| Fresh joint approval (alternative) | SAFE | 12.15 s |
| Approved configuration | SAFE | 1.15 s |
| GPU capacity | SAFE | 70.19 s |

**Conclusion:** Within the modelled configuration, no reachable sequence of operations can produce a running workload that violates the four security requirements.

### Case 08 — Defective freshness enforcement

The infrastructure requires approval from both parties but does not require approvals to refer to the current revision.

| Security requirement | Result | Solving time |
|---|---|---:|
| Joint approval | SAFE | 8.93 s |
| **Fresh joint approval (alternative)** | **UNSAFE** | **71.01 s** |
| Approved configuration | SAFE | 1.17 s |
| GPU capacity | SAFE | 68.55 s |

The verifier automatically identifies the following reachable counterexample:

| Step | Operation | Current revision | Approval revisions | Status |
|---|---|---|---|---|
| 0 | Initial state | `t1-c1` | `t1-c1` | Declared |
| 1 | Update configuration | `t1-c2` | `t1-c1` | Declared |
| 2 | Start training | `t1-c2` | `t1-c1` | Running |

Both parties approved `t1-c1`, but the training run starts with `t1-c2`.

**Conclusion:** Requiring approval from every treaty party is insufficient unless those approvals are also associated with the current configuration.

The original representation of fresh joint approval was not recorded for this case. Its logically equivalent alternative was tested successfully and exposed the violation.

## 10. Verification architecture

The prototype separates four components:

| Component | Responsibility |
|---|---|
| Authorization rules | Define what each party and principal is permitted to do |
| Operational semantics | Define how operations affect the infrastructure state |
| Security requirements | Specify the intended governance guarantees independently of configured policies |
| Generic verification engine | Establish safety or generate reachable counterexamples |

The verification engine uses CVC5 and supports bounded model checking and inductive verification.

The problem-specific encoding is decoupled from the verification engine, allowing infrastructure models, governance requirements, and reasoning techniques to evolve independently.

## 11. Repository structure

```text
.
├── abstraction.py
├── utils.py
├── kind_bmc_solver.py
├── proof_optimizer.py
│
├── audit/
│   ├── definitions.py
│   ├── parser.py
│   ├── authorization_engine.py
│   ├── semantics.py
│   ├── specifier.py
│   ├── properties.py
│   ├── lemmas.py
│   ├── learner.py
│   ├── verifier.py
│   ├── configurations/
│   └── mds/
│
├── tests/
│   ├── 01_missing_party_approval.sh
│   ├── ...
│   ├── 07_large_secure.sh
│   ├── 08_large_stale_approval.sh
│   ├── ...
│   ├── run_all.sh
│   ├── results.txt
│   └── summary.txt
│
└── README.md
```

| Location | Content |
|---|---|
| Root Python modules | Generic symbolic verification engine |
| `audit/` | Domain-specific infrastructure and security model |
| `audit/configurations/` | Twelve benchmark configurations |
| `audit/mds/` | Mathematical specifications |
| `tests/` | Verification experiments and recorded results |

## 12. Running the experiments

Install CVC5 in the active Python environment:

```bash
python -m pip install cvc5
```

### Verify the large secure configuration

```bash
bash tests/07_large_secure.sh
```

### Investigate stale approvals in the large configuration

```bash
bash tests/08_large_stale_approval.sh
```

### Run all benchmark configurations

```bash
bash tests/run_all.sh
```

The regression suite generates two files:

| File | Content |
|---|---|
| `tests/results.txt` | Detailed verification results, counterexamples and solving times |
| `tests/summary.txt` | Summary of verification outcomes |

The command-line interface also supports individual property verification and additional verification options:

```bash
python -m audit.verifier --help
```

## 13. Potential contribution to Open Co-Audit

An FV-based component of this kind could support:

- Independent verification of authorization policies before deployment.
- Reassessment of security guarantees following policy or configuration changes.
- Detection of sequences of permitted operations that could violate governance requirements.
- Reproduction of verification results by different treaty parties against an agreed formal specification.
- Generation of concrete counterexamples to support policy review and independent auditing.

The same verification architecture could potentially be applied to other parts of Open Co-Audit, including auditor permissions, access to sensitive information, infrastructure configuration management, and workload scheduling.

These extensions remain outside the scope of the current prototype.

## 14. Scope and limitations

The prototype establishes logical authorization guarantees within a specified infrastructure model.

It does not currently verify:

- Actual physical GPU utilization or workload classification.
- Hardware integrity and authenticity of deployed software.
- Authenticity of model weights or software images.
- Covert execution outside the modelled enforcement mechanisms.
- Approval revocation, mutable role assignments, or training restarts.
- Inter-facility scheduling, network attacks, or auditor interference.

The model assumes a single facility, fixed entity catalogues, and bounded approval storage. Safety for arbitrary execution length does not imply safety for arbitrary infrastructure sizes.

The security requirements are independent of configurable enforcement rules, although they share some underlying model predicates.

The implementation remains an experimental research prototype requiring further soundness review, validation, and controlled performance evaluation.

## 15. Next steps

Further work could investigate:

- Verification of larger and more representative infrastructure configurations.
- Extension to additional governance requirements.
- Sound reduction of input configurations.
- Verification following infrastructure and policy changes.
- Correspondence between symbolic models and deployed enforcement mechanisms.
- Integration with cryptographic attestation and independent audit evidence.
- Reproducible performance measurements and broader validation of the verification engine.

The longer-term objective is to investigate how independently verifiable formal guarantees can complement the other assurance mechanisms proposed in Open Co-Audit.
