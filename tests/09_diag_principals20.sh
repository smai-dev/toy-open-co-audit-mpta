#!/usr/bin/env bash
# Run from any directory using the active Python environment.
# Continue after UNSAFE or UNKNOWN to check all five properties.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1

echo "=== 09_diag_principals20 | joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/09_diag_principals20.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 09_diag_principals20 | fresh_joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/09_diag_principals20.json \
    --property fresh_joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 09_diag_principals20 | fresh_joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/09_diag_principals20.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 09_diag_principals20 | approved_configuration_on_start ==="
python -u -m audit.verifier \
    audit/configurations/09_diag_principals20.json \
    --property approved_configuration_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs

echo "=== 09_diag_principals20 | resource_capacity ==="
python -u -m audit.verifier \
    audit/configurations/09_diag_principals20.json \
    --property resource_capacity \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs
