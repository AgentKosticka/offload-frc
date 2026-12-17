out=build/offload-frc
mkdir -p "$out"
printf '%s\n' "$1" > "$out/cache.gradle"
printf '%s\n' "$2" > "$out/worker.init.gradle"
action=$3
shift 3
if [ "$action" = build ]; then
    set -- "$@" offloadFrcStage
else
    set -- "$@" -Doffload.testOnly=true
fi
# Inherit the worker terminal so Gradle can select the console automatically.
exec "$@" -Doffload.worker=true --build-cache -I "$out/worker.init.gradle"
