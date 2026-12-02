#!/usr/bin/env bash
# Run from any directory using the active Python environment.
# Continue after UNSAFE or UNKNOWN to check all five properties.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1

echo "=== 03_update_then_start | joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 03_update_then_start | fresh_joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property fresh_joint_approval_on_start \
    --depth 2 --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 03_update_then_start | fresh_joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 2  --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 03_update_then_start | approved_configuration_on_start ==="
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property approved_configuration_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs

echo "=== 03_update_then_start | resource_capacity ==="
python -u -m audit.verifier \
    audit/configurations/03_update_then_start.json \
    --property resource_capacity \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs
