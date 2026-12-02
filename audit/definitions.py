"""Toy Open Co-Audit entities and explicit CVC5 datatype declarations.

Architectural boundary:
  * This file defines entities, SMT sorts, selectors, updaters and set helpers.
  * Fixed access policies/rulesets remain Python objects; they are NOT SMT policies.
  * Authorization is interpreted on demand in authorization_engine.py.
  * Only primitive sorts and Set(primitive) may occur INSIDE an SMT datatype.
  * Collections of complete entities are allowed as standalone SMT sets.
  * No quantified formulas, no SMT sequence sorts, and no nested record fields.
  * Datatypes alone do not enforce finite domains or well-formedness; these are
    constraints of the parser and the symbolic specification, respectively.
"""
from __future__ import annotations

from dataclasses import dataclass

from cvc5 import Kind
from utils import mk_set, mk_set_member, mk_set_insert, mk_set_minus


SCHEMA_VERSION = "toy-open-co-audit-1"

ACTIONS = frozenset({
    "training.declare",
    "training.update",
    "training.approve",
    "training.start",
    "training.stop",
})

TRAINING_STATUSES = frozenset({
    "undeclared",
    "declared",
    "running",
    "stopped",
})

ALLOWED_FIELD_TYPES = frozenset({
    "String",
    "Int",
    "Real",
    "Bool",
    "StringSet",
    "IntSet",
    "RealSet",
    "BoolSet",
})


# Python entities. The parser creates these, without constructing CVC5 terms.
@dataclass(frozen=True, slots=True)
class TreatyParty:
    id: str


@dataclass(frozen=True, slots=True)
class Principal:
    id: str
    party: str


@dataclass(frozen=True, slots=True)
class Facility:
    id: str
    owner: str
    gpu_capacity: int


@dataclass(frozen=True, slots=True)
class SoftwareImage:
    id: str
    approved: bool


@dataclass(frozen=True, slots=True)
class Model:
    id: str
    approved: bool


@dataclass(frozen=True, slots=True)
class TrainingConfiguration:
    """Immutable revision belonging to exactly one training run."""
    id: str
    training_run: str
    image: str
    model: str
    gpu_count: int


@dataclass(frozen=True, slots=True)
class TrainingRun:
    id: str
    owner: str
    current_configuration: str | None
    status: str = "undeclared"


@dataclass(frozen=True, slots=True)
class Approval:
    id: str
    training_run: str
    issuer: str
    configuration: str
    approved: bool = True


@dataclass(frozen=True, slots=True)
class Access:
    operators: frozenset[str]
    approvers: frozenset[str]
    auditors: frozenset[str]


@dataclass(frozen=True, slots=True)
class Ruleset:
    """Immutable facility-owned enforcement policy, not the treaty property."""
    facility: str
    required_parties: frozenset[str]
    require_fresh_approval: bool = False


@dataclass(frozen=True, slots=True)
class Configuration:
    """Complete parsed input, including initial dynamic state and fixed data."""
    schema_version: str
    treaty_parties: tuple[TreatyParty, ...]
    principals: tuple[Principal, ...]
    facility: Facility
    software_images: tuple[SoftwareImage, ...]
    models: tuple[Model, ...]
    configurations: tuple[TrainingConfiguration, ...]
    training_runs: tuple[TrainingRun, ...]
    approvals: tuple[Approval, ...]
    access: Access
    rulesets: tuple[Ruleset, ...]
    # Total record capacity (JSON bounds.approvals), including initial records.
    approval_capacity: int


class Definitions:
    """Explicit SMT datatypes and named selector/constructor/update operations.

    Treaty parties, principals, facility, images, models and training revisions
    are fixed for a verification instance; their SMT representations may be
    used as constants. Only training runs and approvals evolve in v1.
    Approval records are immutable once allocated. The specifier will track
    unused/used approval slots using separate approval_live Boolean variables.
    """

    def __init__(self, solver):
        self.solver = solver
        self.StringSort = solver.getStringSort()
        self.BoolSort = solver.getBooleanSort()
        self.IntSort = solver.getIntegerSort()
        self.RealSort = solver.getRealSort()
        self.StringSetSort = solver.mkSetSort(self.StringSort)
        self.IntSetSort = solver.mkSetSort(self.IntSort)
        self.RealSetSort = solver.mkSetSort(self.RealSort)
        self.BoolSetSort = solver.mkSetSort(self.BoolSort)

        # TreatyParty(id). Fixed treaty authority.
        TreatyPartyDecl = solver.mkDatatypeDecl("TreatyParty")
        TreatyPartyCtor = solver.mkDatatypeConstructorDecl("mkTreatyParty")
        TreatyPartyCtor.addSelector("id", self.StringSort)
        TreatyPartyDecl.addConstructor(TreatyPartyCtor)
        self.TreatyPartySort = solver.mkDatatypeSort(TreatyPartyDecl)
        self.TreatyPartyCtor = self.TreatyPartySort.getDatatype().getConstructor("mkTreatyParty")
        self.TreatyPartySetSort = solver.mkSetSort(self.TreatyPartySort)

        # Principal(id, party). Fixed party affiliation.
        PrincipalDecl = solver.mkDatatypeDecl("Principal")
        PrincipalCtor = solver.mkDatatypeConstructorDecl("mkPrincipal")
        PrincipalCtor.addSelector("id", self.StringSort)
        PrincipalCtor.addSelector("party", self.StringSort)
        PrincipalDecl.addConstructor(PrincipalCtor)
        self.PrincipalSort = solver.mkDatatypeSort(PrincipalDecl)
        self.PrincipalCtor = self.PrincipalSort.getDatatype().getConstructor("mkPrincipal")
        self.PrincipalSetSort = solver.mkSetSort(self.PrincipalSort)

        # Facility(id, owner, gpu_capacity). Single covered facility.
        FacilityDecl = solver.mkDatatypeDecl("Facility")
        FacilityCtor = solver.mkDatatypeConstructorDecl("mkFacility")
        FacilityCtor.addSelector("id", self.StringSort)
        FacilityCtor.addSelector("owner", self.StringSort)
        FacilityCtor.addSelector("gpu_capacity", self.IntSort)
        FacilityDecl.addConstructor(FacilityCtor)
        self.FacilitySort = solver.mkDatatypeSort(FacilityDecl)
        self.FacilityCtor = self.FacilitySort.getDatatype().getConstructor("mkFacility")
        self.FacilitySetSort = solver.mkSetSort(self.FacilitySort)

        # SoftwareImage(id, approved). Fixed image catalogue.
        SoftwareImageDecl = solver.mkDatatypeDecl("SoftwareImage")
        SoftwareImageCtor = solver.mkDatatypeConstructorDecl("mkSoftwareImage")
        SoftwareImageCtor.addSelector("id", self.StringSort)
        SoftwareImageCtor.addSelector("approved", self.BoolSort)
        SoftwareImageDecl.addConstructor(SoftwareImageCtor)
        self.SoftwareImageSort = solver.mkDatatypeSort(SoftwareImageDecl)
        self.SoftwareImageCtor = self.SoftwareImageSort.getDatatype().getConstructor("mkSoftwareImage")
        self.SoftwareImageSetSort = solver.mkSetSort(self.SoftwareImageSort)

        # Model(id, approved). Fixed model catalogue.
        ModelDecl = solver.mkDatatypeDecl("Model")
        ModelCtor = solver.mkDatatypeConstructorDecl("mkModel")
        ModelCtor.addSelector("id", self.StringSort)
        ModelCtor.addSelector("approved", self.BoolSort)
        ModelDecl.addConstructor(ModelCtor)
        self.ModelSort = solver.mkDatatypeSort(ModelDecl)
        self.ModelCtor = self.ModelSort.getDatatype().getConstructor("mkModel")
        self.ModelSetSort = solver.mkSetSort(self.ModelSort)

        # TrainingConfiguration(id, training_run, image, model, gpu_count). Immutable training revision.
        TrainingConfigurationDecl = solver.mkDatatypeDecl("TrainingConfiguration")
        TrainingConfigurationCtor = solver.mkDatatypeConstructorDecl("mkTrainingConfiguration")
        TrainingConfigurationCtor.addSelector("id", self.StringSort)
        TrainingConfigurationCtor.addSelector("training_run", self.StringSort)
        TrainingConfigurationCtor.addSelector("image", self.StringSort)
        TrainingConfigurationCtor.addSelector("model", self.StringSort)
        TrainingConfigurationCtor.addSelector("gpu_count", self.IntSort)
        TrainingConfigurationDecl.addConstructor(TrainingConfigurationCtor)
        self.TrainingConfigurationSort = solver.mkDatatypeSort(TrainingConfigurationDecl)
        self.TrainingConfigurationCtor = self.TrainingConfigurationSort.getDatatype().getConstructor("mkTrainingConfiguration")
        self.TrainingConfigurationSetSort = solver.mkSetSort(self.TrainingConfigurationSort)

        # TrainingRun(id, owner, current_configuration, status). Fixed identities; configuration and status evolve.
        TrainingRunDecl = solver.mkDatatypeDecl("TrainingRun")
        TrainingRunCtor = solver.mkDatatypeConstructorDecl("mkTrainingRun")
        TrainingRunCtor.addSelector("id", self.StringSort)
        TrainingRunCtor.addSelector("owner", self.StringSort)
        TrainingRunCtor.addSelector("current_configuration", self.StringSort)
        TrainingRunCtor.addSelector("status", self.StringSort)
        TrainingRunDecl.addConstructor(TrainingRunCtor)
        self.TrainingRunSort = solver.mkDatatypeSort(TrainingRunDecl)
        self.TrainingRunCtor = self.TrainingRunSort.getDatatype().getConstructor("mkTrainingRun")
        self.TrainingRunSetSort = solver.mkSetSort(self.TrainingRunSort)

        # Approval(id, training_run, issuer, configuration, approved). Immutable record after allocation.
        ApprovalDecl = solver.mkDatatypeDecl("Approval")
        ApprovalCtor = solver.mkDatatypeConstructorDecl("mkApproval")
        ApprovalCtor.addSelector("id", self.StringSort)
        ApprovalCtor.addSelector("training_run", self.StringSort)
        ApprovalCtor.addSelector("issuer", self.StringSort)
        ApprovalCtor.addSelector("configuration", self.StringSort)
        ApprovalCtor.addSelector("approved", self.BoolSort)
        ApprovalDecl.addConstructor(ApprovalCtor)
        self.ApprovalSort = solver.mkDatatypeSort(ApprovalDecl)
        self.ApprovalCtor = self.ApprovalSort.getDatatype().getConstructor("mkApproval")
        self.ApprovalSetSort = solver.mkSetSort(self.ApprovalSort)

        # ActionRequest(actor, action, target, value, other, success).
        # Payload convention (enforced later by specifier/semantics):
        #   target = training run ID for all actions.
        #   value = revision ID for declare/update; unused approval slot ID
        #           for approve; empty string for start/stop.
        #   other = "" and success = False (unused in v1).
        # The approval revision is derived from the run's current revision,
        # not supplied by the requester. success is NOT an authorization flag.
        RequestDecl = solver.mkDatatypeDecl("ActionRequest")
        RequestCtor = solver.mkDatatypeConstructorDecl("mkActionRequest")
        RequestCtor.addSelector("actor", self.StringSort)
        RequestCtor.addSelector("action", self.StringSort)
        RequestCtor.addSelector("target", self.StringSort)
        RequestCtor.addSelector("value", self.StringSort)
        RequestCtor.addSelector("other", self.StringSort)
        RequestCtor.addSelector("success", self.BoolSort)
        RequestDecl.addConstructor(RequestCtor)
        self.RequestSort = solver.mkDatatypeSort(RequestDecl)
        self.RequestCtor = self.RequestSort.getDatatype().getConstructor("mkActionRequest")

    def _ctor(self, constructor, *args):
        return self.solver.mkTerm(Kind.APPLY_CONSTRUCTOR, constructor.getTerm(), *args)

    def _sel(self, constructor, field, record):
        return self.solver.mkTerm(
            Kind.APPLY_SELECTOR,
            constructor.getSelector(field).getTerm(),
            record,
        )

    def _upd(self, constructor, field, record, value):
        return self.solver.mkTerm(
            Kind.APPLY_UPDATER,
            constructor.getSelector(field).getUpdaterTerm(),
            record,
            value,
        )

    def new_party(self, id):
        return self._ctor(self.TreatyPartyCtor, id)

    def party_id(self, record):
        return self._sel(self.TreatyPartyCtor, "id", record)

    def new_principal(self, id, party):
        return self._ctor(self.PrincipalCtor, id, party)

    def principal_id(self, record):
        return self._sel(self.PrincipalCtor, "id", record)

    def principal_party(self, record):
        return self._sel(self.PrincipalCtor, "party", record)

    def new_facility(self, id, owner, gpu_capacity):
        return self._ctor(self.FacilityCtor, id, owner, gpu_capacity)

    def facility_id(self, record):
        return self._sel(self.FacilityCtor, "id", record)

    def facility_owner(self, record):
        return self._sel(self.FacilityCtor, "owner", record)

    def facility_gpu_capacity(self, record):
        return self._sel(self.FacilityCtor, "gpu_capacity", record)

    def new_image(self, id, approved):
        return self._ctor(self.SoftwareImageCtor, id, approved)

    def image_id(self, record):
        return self._sel(self.SoftwareImageCtor, "id", record)

    def image_approved(self, record):
        return self._sel(self.SoftwareImageCtor, "approved", record)

    def new_model(self, id, approved):
        return self._ctor(self.ModelCtor, id, approved)

    def model_id(self, record):
        return self._sel(self.ModelCtor, "id", record)

    def model_approved(self, record):
        return self._sel(self.ModelCtor, "approved", record)

    def new_config(self, id, training_run, image, model, gpu_count):
        return self._ctor(self.TrainingConfigurationCtor, id, training_run, image, model, gpu_count)

    def config_id(self, record):
        return self._sel(self.TrainingConfigurationCtor, "id", record)

    def config_training_run(self, record):
        return self._sel(self.TrainingConfigurationCtor, "training_run", record)

    def config_image(self, record):
        return self._sel(self.TrainingConfigurationCtor, "image", record)

    def config_model(self, record):
        return self._sel(self.TrainingConfigurationCtor, "model", record)

    def config_gpu_count(self, record):
        return self._sel(self.TrainingConfigurationCtor, "gpu_count", record)

    def new_run(self, id, owner, current_configuration, status):
        return self._ctor(self.TrainingRunCtor, id, owner, current_configuration, status)

    def run_id(self, record):
        return self._sel(self.TrainingRunCtor, "id", record)

    def run_owner(self, record):
        return self._sel(self.TrainingRunCtor, "owner", record)

    def run_current_configuration(self, record):
        return self._sel(self.TrainingRunCtor, "current_configuration", record)

    def run_status(self, record):
        return self._sel(self.TrainingRunCtor, "status", record)

    def update_run_current_configuration(self, run, value):
        return self._upd(self.TrainingRunCtor, "current_configuration", run, value)

    def update_run_status(self, run, value):
        return self._upd(self.TrainingRunCtor, "status", run, value)

    def new_approval(self, id, training_run, issuer, configuration, approved):
        return self._ctor(self.ApprovalCtor, id, training_run, issuer, configuration, approved)

    def approval_id(self, record):
        return self._sel(self.ApprovalCtor, "id", record)

    def approval_training_run(self, record):
        return self._sel(self.ApprovalCtor, "training_run", record)

    def approval_issuer(self, record):
        return self._sel(self.ApprovalCtor, "issuer", record)

    def approval_configuration(self, record):
        return self._sel(self.ApprovalCtor, "configuration", record)

    def approval_approved(self, record):
        return self._sel(self.ApprovalCtor, "approved", record)

    def new_request(self, actor, action, target, value, other, success):
        return self._ctor(self.RequestCtor, actor, action, target, value, other, success)

    def req_actor(self, record):
        return self._sel(self.RequestCtor, "actor", record)

    def req_action(self, record):
        return self._sel(self.RequestCtor, "action", record)

    def req_target(self, record):
        return self._sel(self.RequestCtor, "target", record)

    def req_value(self, record):
        return self._sel(self.RequestCtor, "value", record)

    def req_other(self, record):
        return self._sel(self.RequestCtor, "other", record)

    def req_success(self, record):
        return self._sel(self.RequestCtor, "success", record)

    # Concrete Python entities -> ground SMT terms.

    def party_term(self, entity: TreatyParty):
        s = self.solver
        return self.new_party(
            s.mkString(entity.id),
        )

    def principal_term(self, entity: Principal):
        s = self.solver
        return self.new_principal(
            s.mkString(entity.id),
            s.mkString(entity.party),
        )

    def facility_term(self, entity: Facility):
        s = self.solver
        return self.new_facility(
            s.mkString(entity.id),
            s.mkString(entity.owner),
            s.mkInteger(entity.gpu_capacity),
        )

    def image_term(self, entity: SoftwareImage):
        s = self.solver
        return self.new_image(
            s.mkString(entity.id),
            s.mkBoolean(entity.approved),
        )

    def model_term(self, entity: Model):
        s = self.solver
        return self.new_model(
            s.mkString(entity.id),
            s.mkBoolean(entity.approved),
        )

    def config_term(self, entity: TrainingConfiguration):
        s = self.solver
        return self.new_config(
            s.mkString(entity.id),
            s.mkString(entity.training_run),
            s.mkString(entity.image),
            s.mkString(entity.model),
            s.mkInteger(entity.gpu_count),
        )

    def run_term(self, entity: TrainingRun):
        s = self.solver
        return self.new_run(
            s.mkString(entity.id),
            s.mkString(entity.owner),
            s.mkString(entity.current_configuration if entity.current_configuration is not None else ""),
            s.mkString(entity.status),
        )

    def approval_term(self, entity: Approval):
        s = self.solver
        return self.new_approval(
            s.mkString(entity.id),
            s.mkString(entity.training_run),
            s.mkString(entity.issuer),
            s.mkString(entity.configuration),
            s.mkBoolean(entity.approved),
        )

    def string_set(self, members):
        s = self.solver
        return mk_set(s, sorted(members), lambda solver, v: solver.mkString(v), self.StringSort)

    def contains_string(self, string_value, string_set):
        return mk_set_member(self.solver, string_value, string_set)

    def add_string(self, string_set, string_value):
        return mk_set_insert(self.solver, string_set, string_value)

    def remove_string(self, string_set, string_value):
        return mk_set_minus(
            self.solver,
            string_set,
            self.solver.mkTerm(Kind.SET_SINGLETON, string_value),
        )
