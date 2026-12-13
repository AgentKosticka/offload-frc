out=build/offload-frc
mkdir -p "$out"
printf '%s\n' "$1" > "$out/cache.gradle"
printf '%s\n' "$2" > "$out/worker.init.gradle"
printf '%s\n' "$3" > "$out/register.init.gradle"
shift 3
# Inherit the worker terminal so Gradle can select the console automatically.
exec "$@" --build-cache -I "$out/worker.init.gradle" offloadFrcStage
