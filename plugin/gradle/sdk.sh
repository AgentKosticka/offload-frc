# GradleRIO accepts a compatible compiler on PATH or installs the host archive.
# Scope this cache to the plugin version. Publish only successful resolutions.
sdk=/cache/sdk
if [ ! -f "$sdk/home/.ready" ] && [ "$offload_prepare" = yes ]; then
    echo "Resolving GradleRIO $season toolchain"
    stage=$(mktemp -d "$sdk/stage.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT
    trap 'exit 1' HUP INT TERM
    sh ./gradlew "$installer" -Doffload.worker=true "-Duser.home=$stage" --no-daemon --max-workers=2 -Dorg.gradle.jvmargs=-Xmx768m
    touch "$stage/.ready"
    mv -T "$stage" "$sdk/home" || {
        test -f "$sdk/home/.ready"
        rm -rf -- "$stage"
    }
    trap - EXIT HUP INT TERM
fi
if [ -f "$sdk/home/.ready" ]; then
    echo "Using cached GradleRIO $season environment"
    set -- "$@" -Duser.home=/cache/sdk/home
fi
