"""
Toy Open Co-Audit Configuration Parser
======================================

This module parses and validates concrete JSON configuration data.
It constructs immutable configuration objects.

No symbolic representation is created in this module:
    - No CVC5 solver terms or SMT expressions.
    - No symbolic states or transition relations.
    - No authorization or security-property evaluation.

The parser checks structural consistency, not treaty compliance.
All rulesets are immutable throughout symbolic verification.
"""
from __future__ import annotations

import json
from pathlib import Path

from .definitions import (
    SCHEMA_VERSION,
    TRAINING_STATUSES,
    Access,
    Approval,
    Configuration,
    Facility,
    Model,
    Principal,
    Ruleset,
    SoftwareImage,
    TrainingConfiguration,
    TrainingRun,
    TreatyParty,
)


def _string(value, where):
    """Validate a nonempty string (the empty string is reserved by the specifier)."""
    if not isinstance(value, str) or not value:
        raise ValueError(f"{where} must be a nonempty string")
    return value


def _boolean(value, where):
    """Validate an exact Boolean; do not coerce integers or strings."""
    if type(value) is not bool:
        raise ValueError(f"{where} must be boolean")
    return value


def _integer(value, where, minimum=0):
    """Validate an integer lower bound; Python bool is explicitly excluded."""
    if type(value) is not int or value < minimum:
        raise ValueError(f"{where} must be an integer >= {minimum}")
    return value


def _string_list(value, where):
    """
    Validate a JSON array of unique, nonempty strings.

    Algorithm:
        1. Check that the input is a list of nonempty strings.
        2. Reject duplicate elements.
        3. Return an immutable frozenset.

    An empty list is valid. Raise ValueError if validation fails.
    """
    # 1. Validate the collection and its elements.
    if not isinstance(value, list) or not all(
        isinstance(x, str) and x for x in value
    ):
        raise ValueError(f"{where} must be an array of nonempty strings")

    # 2. Detect duplicates by comparing list and set sizes.
    if len(value) != len(set(value)):
        raise ValueError(f"{where} contains duplicates")

    # 3. Return the validated collection as an immutable set.
    return frozenset(value)


def _object(value, where):
    """Validate a JSON object before accessing its fields."""
    if not isinstance(value, dict):
        raise ValueError(f"{where} must be an object")
    return value


def _entries(data, key):
    """
    Retrieve a list of entity records, defaulting to an empty list.
    Each record must be a JSON object.
    """
    # 1. Retrieve the entries, defaulting to an empty list.
    value = data.get(key, [])

    # 2. Validate the collection and record types.
    if not isinstance(value, list):
        raise ValueError(f"{key} must be an array")
    for i, row in enumerate(value):
        _object(row, f"{key}[{i}]")

    # 3. Preserve the original order of records.
    return value


def _unique(entries, kind, key):
    """
    Verify that a specified attribute is unique across all entries.
    Empty collections are valid.
    """
    ids = [getattr(x, key) for x in entries]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate {kind} {key}")


def parse(data: dict) -> Configuration:
    """
    Parse a Toy Open Co-Audit JSON configuration.

    Algorithm:
        1. Validate the schema version.
        2. Parse the covered facility.
        3. Parse immutable catalogues and initial dynamic entities.
        4. Parse access grants.
        5. Parse immutable facility rulesets.
        6. Parse the bounded approval capacity.
        7. Construct the Configuration object.
        8. Validate consistency between configuration entities.
        9. Return the validated configuration.

    All data is parsed into concrete Python objects. No SMT terms are
    constructed. Raise ValueError for invalid configuration data.
    """

    # --------------------------------------------------------
    # 1. Validate the configuration schema
    # --------------------------------------------------------

    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"expected schema_version={SCHEMA_VERSION!r}")

    # --------------------------------------------------------
    # 2. Parse facility information
    # --------------------------------------------------------

    facility_data = _object(data.get("facility"), "facility")
    facility = Facility(
        id=_string(facility_data.get("id"), "facility.id"),
        owner=_string(facility_data.get("owner"), "facility.owner"),
        gpu_capacity=_integer(facility_data.get("gpu_capacity"), "facility.gpu_capacity"),
    )

    # --------------------------------------------------------
    # 3. Parse infrastructure entities
    #
    # Each JSON array becomes a tuple of immutable records.
    # Initial approval order is preserved for bounded slots.
    # --------------------------------------------------------

    # 3.1. Treaty authorities and principal affiliations.
    treaty_parties = tuple(
        TreatyParty(id=_string(x.get("id"), "treaty_party.id"))
        for x in _entries(data, "treaty_parties")
    )

    principals = tuple(
        Principal(
            id=_string(x.get("id"), "principal.id"),
            party=_string(x.get("party"), "principal.party"),
        )
        for x in _entries(data, "principals")
    )

    # 3.2. Immutable software and model catalogues.
    software_images = tuple(
        SoftwareImage(
            id=_string(x.get("id"), "software_image.id"),
            approved=_boolean(x.get("approved"), "software_image.approved"),
        )
        for x in _entries(data, "software_images")
    )

    models = tuple(
        Model(
            id=_string(x.get("id"), "model.id"),
            approved=_boolean(x.get("approved"), "model.approved"),
        )
        for x in _entries(data, "models")
    )

    # 3.3. Immutable training revisions and requested GPU demand.
    configurations = tuple(
        TrainingConfiguration(
            id=_string(x.get("id"), "configuration.id"),
            training_run=_string(x.get("training_run"), "configuration.training_run"),
            image=_string(x.get("image"), "configuration.image"),
            model=_string(x.get("model"), "configuration.model"),
            gpu_count=_integer(x.get("gpu_count"), "configuration.gpu_count", minimum=1),
        )
        for x in _entries(data, "configurations")
    )

    # 3.4. Training runs and their initial lifecycle state.
    training_runs = tuple(
        TrainingRun(
            id=_string(x.get("id"), "training_run.id"),
            owner=_string(x.get("owner"), "training_run.owner"),
            current_configuration=(
                None if x.get("current_configuration") is None
                else _string(x["current_configuration"], "training_run.current_configuration")
            ),
            status=_string(x.get("status", "undeclared"), "training_run.status"),
        )
        for x in _entries(data, "training_runs")
    )

    # 3.5. Initial approval records (not assumed to be eligible).
    approvals = tuple(
        Approval(
            id=_string(x.get("id"), "approval.id"),
            training_run=_string(x.get("training_run"), "approval.training_run"),
            issuer=_string(x.get("issuer"), "approval.issuer"),
            configuration=_string(x.get("configuration"), "approval.configuration"),
            approved=_boolean(x.get("approved", True), "approval.approved"),
        )
        for x in _entries(data, "approvals")
    )

    # --------------------------------------------------------
    # 4. Parse access permissions
    # --------------------------------------------------------

    access_data = _object(data.get("access", {}), "access")
    access = Access(
        operators=_string_list(access_data.get("operators", []), "access.operators"),
        approvers=_string_list(access_data.get("approvers", []), "access.approvers"),
        auditors=_string_list(access_data.get("auditors", []), "access.auditors"),
    )

    # --------------------------------------------------------
    # 5. Parse immutable facility rulesets
    #
    # Required parties may be a proper subset of the treaty
    # parties (including the empty set). Freshness may be false.
    # These are configured policies, not independent properties.
    # --------------------------------------------------------

    rulesets = tuple(
        Ruleset(
            facility=_string(row.get("facility"), "ruleset.facility"),
            required_parties=_string_list(
                row.get("required_parties", []), "ruleset.required_parties",
            ),
            require_fresh_approval=_boolean(
                row.get("require_fresh_approval", False), "ruleset.require_fresh_approval",
            ),
        )
        for row in _entries(data, "rulesets")
    )

    # --------------------------------------------------------
    # 6. Parse the bounded approval capacity
    # --------------------------------------------------------

    bounds = _object(data.get("bounds", {}), "bounds")
    approval_capacity = _integer(bounds.get("approvals"), "bounds.approvals")

    # --------------------------------------------------------
    # 7. Construct the complete configuration
    # --------------------------------------------------------

    cfg = Configuration(
        schema_version=SCHEMA_VERSION,
        treaty_parties=treaty_parties,
        principals=principals,
        facility=facility,
        software_images=software_images,
        models=models,
        configurations=configurations,
        training_runs=training_runs,
        approvals=approvals,
        access=access,
        rulesets=rulesets,
        approval_capacity=approval_capacity,
    )

    # --------------------------------------------------------
    # 8. Validate configuration consistency
    # --------------------------------------------------------

    validate(cfg)

    # --------------------------------------------------------
    # 9. Return the validated configuration
    # --------------------------------------------------------

    return cfg


def validate(c: Configuration) -> None:
    """
    Validate structural consistency of a parsed configuration.

    Algorithm:
        1. Verify unique nonempty identifiers within entity collections.
        2. Build identifier sets and revision lookup tables.
        3. Validate mandatory entities, capacity and reserved slot IDs.
        4. Validate affiliations, facility and catalogues.
        5. Validate training revision references and lifecycle states.
        6. Validate initial approval references.
        7. Validate access grants and the single facility ruleset.

    All checks operate on concrete Python objects. In particular,
    imported approvals are not required to be fresh, positive, jointly
    authorized, or issued by a principal with approval permission.
    """

    # --------------------------------------------------------
    # 1. Enforce unique entity identifiers
    # --------------------------------------------------------

    if c.schema_version != SCHEMA_VERSION:
        raise ValueError(f"expected schema_version={SCHEMA_VERSION!r}")

    for name, entries, field in (
        ("treaty party", c.treaty_parties, "id"),
        ("principal", c.principals, "id"),
        ("software image", c.software_images, "id"),
        ("model", c.models, "id"),
        ("configuration", c.configurations, "id"),
        ("training run", c.training_runs, "id"),
        ("approval", c.approvals, "id"),
        ("ruleset", c.rulesets, "facility"),
    ):
        for entry in entries:
            _string(getattr(entry, field), f"{name}.{field}")
        _unique(entries, name, field)

    # --------------------------------------------------------
    # 2. Build identifier sets for reference checks
    # --------------------------------------------------------

    party_ids = {x.id for x in c.treaty_parties}
    principal_ids = {x.id for x in c.principals}
    image_ids = {x.id for x in c.software_images}
    model_ids = {x.id for x in c.models}
    run_ids = {x.id for x in c.training_runs}
    revision_by_id = {x.id: x for x in c.configurations}
    approval_ids = {x.id for x in c.approvals}

    # --------------------------------------------------------
    # 3. Validate mandatory entities and capacity bounds
    # --------------------------------------------------------

    if not party_ids or not principal_ids or not run_ids:
        raise ValueError("at least one treaty party, principal and training run is required")

    _integer(c.approval_capacity, "bounds.approvals")
    if len(c.approvals) > c.approval_capacity:
        raise ValueError("approvals exceeds bound")

    # Match the generated IDs used by ToyOpenCoAuditSpec._slot_ids().
    # Only IDs that would actually collide with a generated slot are rejected.
    for i in range(c.approval_capacity - len(c.approvals)):
        if f"_approval_slot_{i}__" in approval_ids:
            raise ValueError("reserved generated slot ID collides with JSON ID")

    # --------------------------------------------------------
    # 4. Validate affiliations, facility and catalogues
    # --------------------------------------------------------

    for principal in c.principals:
        _string(principal.party, "principal.party")
        if principal.party not in party_ids:
            raise ValueError(f"unknown party for principal {principal.id}")

    _string(c.facility.id, "facility.id")
    _string(c.facility.owner, "facility.owner")
    _integer(c.facility.gpu_capacity, "facility.gpu_capacity")
    if c.facility.owner not in party_ids:
        raise ValueError("facility.owner must identify a treaty party")

    for image in c.software_images:
        _boolean(image.approved, "software_image.approved")
    for model in c.models:
        _boolean(model.approved, "model.approved")

    # --------------------------------------------------------
    # 5. Validate training revisions and run lifecycle state
    # --------------------------------------------------------

    # 5.1. Every revision references a known run, image and model.
    # Requested demand must be positive, but need not fit the facility.
    for revision in c.configurations:
        _string(revision.training_run, "configuration.training_run")
        _string(revision.image, "configuration.image")
        _string(revision.model, "configuration.model")
        _integer(revision.gpu_count, "configuration.gpu_count", minimum=1)
        if (
            revision.training_run not in run_ids
            or revision.image not in image_ids
            or revision.model not in model_ids
        ):
            raise ValueError(f"invalid configuration {revision.id} reference")

    # 5.2. The current revision, when present, must belong to its run.
    # Undeclared runs use None; all other statuses require a revision.
    for run in c.training_runs:
        _string(run.owner, "training_run.owner")
        _string(run.status, "training_run.status")
        if run.owner not in party_ids:
            raise ValueError(f"unknown owner for training run {run.id}")
        if run.status not in TRAINING_STATUSES:
            raise ValueError(f"invalid training run status for {run.id}")

        if run.status == "undeclared":
            if run.current_configuration is not None:
                raise ValueError(f"undeclared training run {run.id} cannot have current_configuration")
        else:
            current = _string(run.current_configuration, "training_run.current_configuration")
            revision = revision_by_id.get(current)
            if revision is None or revision.training_run != run.id:
                raise ValueError(f"current configuration must belong to training run {run.id}")

    # --------------------------------------------------------
    # 6. Validate approval references
    # --------------------------------------------------------

    # The issuer must exist but need not have approval permission.
    # The revision must belong to the referenced run, but need not
    # be current. Distinct slot IDs may contain duplicate approvals.
    for approval in c.approvals:
        _string(approval.training_run, "approval.training_run")
        _string(approval.issuer, "approval.issuer")
        _string(approval.configuration, "approval.configuration")
        _boolean(approval.approved, "approval.approved")
        revision = revision_by_id.get(approval.configuration)
        if (
            approval.issuer not in principal_ids
            or approval.training_run not in run_ids
            or revision is None
            or revision.training_run != approval.training_run
        ):
            raise ValueError(f"invalid approval {approval.id} reference")

    # --------------------------------------------------------
    # 7. Validate access grants and immutable rulesets
    # --------------------------------------------------------

    # 7.1. Access grants reference known principals.
    if (
        not c.access.operators <= principal_ids
        or not c.access.approvers <= principal_ids
        or not c.access.auditors <= principal_ids
    ):
        raise ValueError("access refers to unknown principal")

    # 7.2. V1 models a single facility and one applicable ruleset.
    if len(c.rulesets) != 1:
        raise ValueError("exactly one facility ruleset is required")

    for rule in c.rulesets:
        if rule.facility != c.facility.id:
            raise ValueError(f"ruleset targets unknown facility {rule.facility}")
        if not rule.required_parties <= party_ids:
            raise ValueError("ruleset requires unknown treaty party")
        _boolean(rule.require_fresh_approval, "ruleset.require_fresh_approval")


def load(path: str | Path) -> Configuration:
    """
    Load and validate a configuration from a UTF-8 JSON file.

    Algorithm:
        1. Open the specified file.
        2. Decode JSON into Python objects.
        3. Pass the decoded data to parse().
        4. Return the validated configuration.

    File, JSON decoding and validation errors propagate to the caller.
    """
    with open(path, encoding="utf-8") as stream:
        return parse(json.load(stream))
