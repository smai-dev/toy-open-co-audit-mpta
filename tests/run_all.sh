#!/usr/bin/env bash

# Run all numbered configuration scripts from the tests directory.
# Preserve complete solver output, including counterexample traces.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")" || exit 1

OUTPUT=results.txt
SUMMARY=summary.txt

# Start a new report on each execution.
: > "$OUTPUT" || exit 1

shopt -s nullglob
scripts=([0-9][0-9]_*.sh)
if (( ${#scripts[@]} == 0 )); then
    echo "No numbered configuration scripts found." >&2
    exit 1
fi

for script in "${scripts[@]}"; do
    {
        echo
        echo "============================================================"
        echo "RUNNING: $script"
        echo "============================================================"
        bash "$script"
        # A nonzero exit status may represent an ordinary UNSAFE result.
        echo "SCRIPT_EXIT_CODE=$?"
    } 2>&1 | tee >(sed -u -E 's/\x1B\[[0-9;]*m//g' >> "$OUTPUT")
done

# Associate each SOLVER_RESULT with its configuration/property header.
# Do not classify missing results as SAFE or UNSAFE.
awk '
function emit(    status) {
    if (header == "") return
    status = (result == "" ? "NO_RESULT" : result)
    printf "%-10s %s\n", status, header
    count[status]++
    total++
    header = ""
    result = ""
}
/^=== .* \| .* ===$/ {
    emit()
    header = $0
    sub(/^=== /, "", header)
    sub(/ ===$/, "", header)
    next
}
/^SOLVER_RESULT=(SAFE|UNSAFE|UNKNOWN|ERROR)$/ && header != "" {
    result = $0
    sub(/^SOLVER_RESULT=/, "", result)
    emit()
    next
}
/^RUNNING: / { emit() }
END {
    emit()
    print "\nSUMMARY"
    printf "SAFE:      %d\n", count["SAFE"]
    printf "UNSAFE:    %d\n", count["UNSAFE"]
    printf "UNKNOWN:   %d\n", count["UNKNOWN"]
    printf "ERROR:     %d\n", count["ERROR"]
    printf "NO_RESULT: %d\n", count["NO_RESULT"]
    printf "TOTAL:     %d\n", total
}
' "$OUTPUT" > "$SUMMARY" || exit 1

cat "$SUMMARY"
echo
echo "Full output: $PWD/$OUTPUT"
echo "Summary:     $PWD/$SUMMARY"
