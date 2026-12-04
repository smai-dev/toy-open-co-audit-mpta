#!/usr/bin/env bash

# Run from any directory using the active Python environment.
# Continue after UNSAFE or UNKNOWN to check all five properties.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1

STRUCTURAL_TIMEOUT_MS=60000

# -----------------------------------------------------------------------------
# 0. JOINT APPROVAL — DECOMPOSED
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs,approvals,approval_live

# -----------------------------------------------------------------------------
# 1. FRESH JOINT APPROVAL — DECOMPOSED
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | fresh_joint_approval_on_start_decomposed ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property fresh_joint_approval_on_start_decomposed \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs,approvals,approval_live

# -----------------------------------------------------------------------------
# 2. APPROVED CONFIGURATION
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | approved_configuration_on_start ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property approved_configuration_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs

# -----------------------------------------------------------------------------
# 3. RESOURCE CAPACITY
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | resource_capacity ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property resource_capacity \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs

# -----------------------------------------------------------------------------
# 4. FRESH JOINT APPROVAL — ORIGINAL
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | fresh_joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property fresh_joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs,approvals,approval_live

# -----------------------------------------------------------------------------
# 5. JOINT APPROVAL — ORIGINAL
# -----------------------------------------------------------------------------

echo "=== 07_large_secure | joint_approval_on_start ==="
python -u -m audit.verifier \
    audit/configurations/07_large_secure.json \
    --property joint_approval_on_start \
    --depth 1 --no-lemmas \
    --structural-induction --split-induction \
    --structural-timeout-ms "$STRUCTURAL_TIMEOUT_MS" \
    --cex-vars actor,request,training_runs,approvals,approval_live