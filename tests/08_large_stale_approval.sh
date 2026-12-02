#!/usr/bin/env bash
# Run from any directory using the active Python environment.
# Continue after UNSAFE or UNKNOWN to check all five properties.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1

echo "=== 08_large_stale_approval | joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/08_large_stale_approval.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs,approvals,approval_live

# echo "=== 08_large_stale_approval | fresh_joint_approval_on_start ==="
# python -u -m audit.verifier \
#     audit/configurations/08_large_stale_approval.json \
#     --property fresh_joint_approval_on_start \
#     --depth 2 --base-k-step 2 --no-lemmas \
#     --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 08_large_stale_approval | fresh_joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/08_large_stale_approval.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 2 --base-k-step 2 --no-lemmas \
    --cex-vars actor,request,training_runs,approvals,approval_live

echo "=== 08_large_stale_approval | approved_configuration_on_start ==="
python -u -m audit.verifier \
    audit/configurations/08_large_stale_approval.json \
    --property approved_configuration_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs

echo "=== 08_large_stale_approval | resource_capacity ==="
python -u -m audit.verifier \
    audit/configurations/08_large_stale_approval.json \
    --property resource_capacity \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --cex-vars actor,request,training_runs
