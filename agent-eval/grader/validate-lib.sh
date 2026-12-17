# Sourced by the validate.sh of a task: common steps of the validation of a grader.
#
# Expects: task (name), here (directory of the task's grader), root, out; engine.sh sourced.

# Grades the reference solution (the workspace of the task with the files of agent-eval/reference/TASK
# copied over it) and writes the reference set of the task.
validate_reference() {
    echo "== $task: grading the reference solution"
    rm -rf "$out/refsrc"
    cp -r "$root/agent-eval/tasks/$task/workspace" "$out/refsrc"
    cp -r "$root/agent-eval/reference/$task/." "$out/refsrc/"
    "$root/agent-eval/grader/grade.sh" "$task" "$out/refsrc" "$out/reference"
    "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -v "$root:/study:ro" -v "$out:/out" -v "$here:/gdir" \
        "$IMAGE_PREFIX/py" python3 /study/agent-eval/grader/make-reference.py /out/reference/result.json \
        /out/reference/configs.json /gdir/reference-cells.json
}

# Copies the workspace of the task to $out/src/NAME, as the starting point of a variant.
validate_variant() {
    mkdir -p "$out/src"
    rm -rf "$out/src/$1"
    cp -r "$root/agent-eval/tasks/$task/workspace" "$out/src/$1"
}

# Prints the result line of gradings (pass counts including the extra checks X1 and X2).
validate_results() {
    for v in "$@"; do
        printf '%s: ' "$v"
        tail -n 1 "$out/$v/grade.log"
    done | tee "$out/results.txt"
}

# Grades the variants in $out/src/<name> (workspaces), several at a time.
validate_grade() {
    # shellcheck disable=SC2086
    printf '%s\n' "$@" | xargs -P "${VALIDATE_PARALLEL:-3}" -I{} \
        "$root/agent-eval/grader/grade.sh" "$task" "$out/src/{}" "$out/{}"
}

# Compares the gradings with expectations (compare.py): validate_compare EXPERIMENT_RESULTS_DIR KEY CHECK...
# EXPERIMENT_RESULTS_DIR is a run of an experiment of the study whose verdicts the checks refer to, or "-".
validate_compare() {
    vc_ref=$1 vc_key=$2
    shift 2
    if [ "$vc_ref" = - ]; then
        "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -v "$root:/study:ro" -v "$out:/out" "$IMAGE_PREFIX/py" \
            python3 /study/agent-eval/grader/compare.py /out - "$vc_key" "$@" | tee "$out/validation.txt"
    else
        "$CONTAINER_ENGINE" run --rm $RUN_AS_USER -v "$root:/study:ro" -v "$out:/out" -v "$vc_ref:/ref:ro" \
            "$IMAGE_PREFIX/py" python3 /study/agent-eval/grader/compare.py /out /ref/processed/verdicts.csv \
            "$vc_key" "$@" | tee "$out/validation.txt"
    fi
}

# Prints the newest run of an experiment of the study on this machine: validate_results_dir EXPERIMENT [DIR]
validate_results_dir() {
    machine=${MACHINE:-$(hostname -s | tr '[:upper:]' '[:lower:]')}
    vr=${2:-$(ls -d "$root"/results/"$1"/*-"$machine"* | sort | tail -n 1)}
    (cd "$vr" && pwd)
}
