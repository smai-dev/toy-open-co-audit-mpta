#!/usr/bin/env bash
# Run from any directory using the active Python environment.
# Continue after UNSAFE or UNKNOWN to check all five properties.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1

echo "=== 05_secure_baseline | joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/05_secure_baseline.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 05_secure_baseline | fresh_joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/05_secure_baseline.json \
    --property fresh_joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 05_secure_baseline | fresh_joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/05_secure_baseline.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 05_secure_baseline | approved_configuration_on_start ==="
python -u -m audit.verifier \
    audit/configurations/05_secure_baseline.json \
    --property approved_configuration_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs

echo "=== 05_secure_baseline | resource_capacity ==="
python -u -m audit.verifier \
    audit/configurations/05_secure_baseline.json \
    --property resource_capacity \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs
