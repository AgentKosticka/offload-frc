# WPILib C++ for Offload

Build a GradleRIO C++ project on a Linux Offload worker, then use **WPILib: Deploy Robot Code** normally. On a cache hit, Gradle restores both the compiled objects and the linked robot release executable. GradleRIO still handles installation, robot discovery, libraries, static files and program startup.

## Setup

Configure an amd64 worker with [Offload](https://github.com/AgentKosticka/Offload) using `offload setup user@host`. Install the FRC extension with `offload extension install frc`. For an unpublished checkout, follow [Development](#development) instead.

For FRC 1.0.0-beta.7, upgrade the CLI and worker to Offload 1.0.0-beta.5 or later before installing the extension. Run `offload server setup NAME` to update an existing worker.

1. In the robot project, run **Offload: Build** or `offload build`. Review the one-time prompt. Core installs the packaged hook at `gradle/offload-frc.gradle`, adds a guarded apply line to `settings.gradle` and sets `org.gradle.caching=true` only if absent. Commit these files together if the team wants the integration. Keep `dist/`, `build/` and `.gradle/` out of version control.
2. Use **WPILib: Build Robot Code**, **WPILib: Deploy Robot Code**, `./gradlew build` or `./gradlew deploy` normally. On Windows use `gradlew.bat`. Keep the local WPILib toolchain and dependencies available for GradleRIO.
3. Switch back with `offload build`. An unchanged checkout with verified downloads reports `UP-TO-DATE` without SSH. On changes, Core sends missing sources and cache entries to the persistent worker. Gradle can restore matching local outputs, including the release link. `offload clean` cleans worker build outputs and removes unchanged managed downloads. Native `clean` clears the local Gradle build directory. Both preserve reusable caches.

Gradle can restore matching C++ objects for any task, including `assemble`, direct install tasks, debug deploys, simulation and tests. Only tasks actually built and cached by the worker can hit. Desktop GoogleTest links and successful runs can be restored in either direction. Other desktop links still run locally when needed. Desktop objects require the same OS, architecture, toolchain and Gradle input fingerprints. Debug information may reference paths on the worker. For the first build or deployment in a clean checkout, look for `FROM-CACHE` on both `compileFrcUserProgram…ReleaseExecutableFrcUserProgramCpp` and `linkFrcUserProgram…ReleaseExecutable`. Subsequent deployments can show `UP-TO-DATE`. A cache miss runs the usual local build. A failed compile or link prevents deployment of the program.

Use `--no-build-cache` to disable Gradle cache reuse or `--rerun-tasks` to force execution. If upgrading from the old manually registered hook, review and remove its apply line and script before the first build. Core preserves customized files. To uninstall, remove the apply line, hook and any added cache preference.

## SystemCore and roboRIO

The planner recognizes both `org.wpilib.GradleRIO` and `edu.wpi.first.GradleRIO`. Standard projects declaring `wpi.platforms.systemcore` or `targets.systemcore` use `installSystemCoreToolchain`. The roboRIO template uses `installRoboRioToolchain`. The project wrapper selects the SDK version.

The SystemCore smoke test uses the WPILib 2027.0.0 Alpha 8 C++ template and Gradle 9.4.1 with and without desktop support. Gradle builds `wpilibUserProgram` for ARM64. Offload keeps the download name `dist/frc/frcUserProgram` for compatibility. Check the target before using an executable. Use the template's native deploy task for the robot.

SystemCore selects the pinned WPILib Debian amd64 image with Java 25 and GCC 14.2. The matching SDK exposes `gcc-14` and `g++-14` for GradleRIO. Offload verifies its SHA-256 and installs it privately when needed. The roboRIO image retains its own SDK.

For desktop simulation and Catch2, set `includeDesktopSupport = true` in the standard SystemCore template. Run `offload build` first to configure the native hook. Run `./gradlew simulateNative` locally for the simulator and `offload test` to run the checks remotely. The test executable uses Catch2 even though GradleRIO still names the tasks with the suffix `GoogleTestExe`. Run `./gradlew check --rerun-tasks` to force a local test run.

The live SystemCore test with `--desktop` exercises headless simulation, both Catch2 variants, a changed test fixture and cache transfer both ways. Native Gradle needs the matching WPILib dependencies and SystemCore toolchain available offline.

## Matching Linux desktop compilers

For roboRIO builds and tests, Offload compares the local and worker GCC versions, targets, vendor banners and a fingerprint of standard C++ headers. FRC sets `integration.toolchains.gcc.requireMatch: true` so users cannot select an incompatible compiler. Both sides need updated Offload Core. The default amd64 worker image has a pinned, reproducible compiler archive. On a mismatch, updated servers check their shared build cache and can fetch a matching GCC from the worker image’s APT repositories when networking is enabled. All downloaded versions follow the same idle expiry. If no match is available, Offload verifies and caches that archive once (about 70 MB) and tests the compiler locally. Offload remembers a verified fallback across builds and restarts. Run `offload build --reselect-compiler` to request a fresh check. No system compiler is replaced. The approved Gradle hook reads the selection for this checkout from `~/.cache/offload/toolchains/selected/`. The fallback SDK links desktop tests against the worker’s pinned GLIBC and C++ libraries. The roboRIO cross compiler is unchanged.

To require the worker to acquire your system GCC instead of accepting a shared fallback, set `requireHostVersion: true` in the project’s `offload.yaml` or run `offload build --require-host-version`. The build stops before project upload if the worker cannot obtain the exact compiler and matching headers. The default allows the verified fallback.

This requires Linux x86-64, host g++, GNU tar, binutils and compatible runtime libraries. A missing compiler, incompatible target, incorrect archive digest or failed probe stops dispatch. A custom image must have a matching compiler or its extension must supply a verified archive digest for that image. Gradle still performs its own checks and can reject a cache entry.

For native tests the hook makes source macros such as `__FILE__` relative to the Gradle 8.11 test results directory. This keeps fixture lookup portable when the checkout moves. Custom test launchers with a different working directory may need their own mapping.

## Reusing Catch2 and GoogleTest results

The planner reads the literal GradleRIO version and Gradle wrapper distribution. The roboRIO image provides Java 17. On the first online build or test, GradleRIO accepts a compatible compiler on PATH or installs the SDK in a cache scoped to the plugin version. Offline runs need a warm cache. Clean skips installation. Compatibility depends on the wrapper, GradleRIO installer, native task names and Gradle snapshot APIs.

`offload test` runs Gradle `check` and requires an enabled native test task. Enable desktop support in build.gradle for Catch2 or GoogleTest.

On Linux x86-64, `offload test`, `offload build` and WPILib builds exchange Gradle cache entries for standard GradleRIO Catch2 and GoogleTest tasks. `FROM-CACHE` on the run task restores the test outputs without launching the binary. Gradle can also report `UP-TO-DATE` when the outputs are already present. A standalone Offload test exports its own manifest under `dist/frc/test-cache/` and does not stage a robot executable.

The key covers the installed executable and runtime dependencies, arguments, build configuration, test sources, deployment files, resources and fixtures. Declare extra fixture paths with Gradle task inputs. Filtered, sharded, instrumented and live hardware runs bypass result reuse. Projects using external services or custom environment inputs should declare those inputs or disable caching and up-to-date checks for those tasks. To force a fresh verification locally, run `./gradlew runFrcUserProgramTestLinuxx86-64DebugGoogleTestExe --rerun`.

## How reuse works

The WebAssembly planner runs the project's wrapper with `build --build-cache`. Offload syncs the project's own `build.gradle`, `settings.gradle`, `gradle.properties` and wrapper under the usual ignore rules. The worker passes `--max-workers` based on the server CPU limit (up to eight), `-Dorg.gradle.jvmargs=-Xmx768m` and `--no-daemon`. These command-line options take precedence over the corresponding project settings. A worker-only staging task follows the native install task selected by the standard `roborio.artifacts.frcCpp` or `systemcore.artifacts.wpilibCpp` configuration. It handles projects with and without desktop support. No deploy task runs on the worker.

The worker listens for Gradle task input snapshots and matches them to successful native tasks by build operation ID. It uses the cache key from the snapshot, including on warm builds. Gradle inherits stdin, stdout and stderr directly. With `--console=auto`, interactive Offload sessions get Gradle's rich progress display and non-interactive sessions keep plain output.

Offload downloads available Gradle cache entries (`compile.entry`, `link.entry` and `native-*.entry`), their keys and SHA-256 digests in `cache.properties`, `frcUserProgram`, shared libraries and any test results under `dist/frc/`. It does not copy Gradle history, locks or the worker's dependency cache. Only use trusted workers and projects.

The installed hook enables a project-local directory cache under `.gradle/offload-frc/exchange/` for local reads and writes. It verifies the downloaded entries before importing them. Gradle computes its own keys on both machines. Gradle tracks C++ sources and included headers through its native incremental compiler. The hook adds only vendor declarations and build configuration as file inputs. Gradle retains its compiler, flags, platform, object and library fingerprints. On a cache miss with warm compiler history, editing a header recompiles the sources that depend on it. The first build after a hook upgrade can rebuild the entire release target as its cache key changes. The hook opts the standard linuxathena release and Linux x86-64 GoogleTest executables with the expected GCC flags into linker caching. Custom linker arguments fall back to normal linking. Archive order is tracked separately from host-specific directory enumeration of shared libraries.

The local deploy graph and its dependencies are unchanged. The downloaded standalone executable is for inspection and verification. The hook never substitutes it for a Gradle task output. Missing, damaged or incompatible cache data cannot force a hit. Changes to sources or headers must pass Gradle's input checks again. Custom build logic must declare any additional inputs, including generated files, environment-dependent flags and external linker inputs.

## Other commands

```sh
offload plan build
offload build --input offline=true
offload test
offload clean
```

Offline mode requires a populated worker cache. Tests need desktop support. The extension requests worker network permission for dependency resolution. Gradle uses the shell reported by the selected server, with `/bin/sh` as fallback. The optional `prepare.sh` helper is for custom environments.

## Compatibility and verification

- Detection requires a Groovy `build.gradle` with a literal GradleRIO version, `gradlew` and the wrapper JAR. The integration targets standard single-project WPILib C++ layouts with `settings.gradle` and the default release target. A Linux worker cannot supply Windows or macOS desktop objects.
- Adapted C++ fixtures also verified GradleRIO 2024.3.2 with Gradle 8.5 and 2025.3.2 with Gradle 8.11 on Linux. Synthetic versions beyond the tested templates exercise discovery and planning only. For a new release, run the live test with its own templates and confirm SDK installation, native cache hits, GoogleTest execution and deployment staging.
- Tested with GradleRIO 2026.2.1, Gradle 8.11 and Java 17 on separate Linux x86-64 machines. The smoke test calls the real GradleRIO native artifact with a recording DeployUtils transport. It compares the bytes supplied to the upload operation with the worker's executable and checksum. It never connects to a robot. Physical roboRIO transfer, execution and the VS Code UI are unverified.
- Linux-to-Linux tests restored roboRIO debug and release objects plus the release link. Desktop reuse requires compatible compiler and runtime inputs. Matching OS alone does not guarantee a cache hit.
- Windows and macOS cache reuse is unverified. Gradle fingerprints can vary with host toolchains, plugin versions, path-dependent arguments, line endings, library files or generated inputs. Gradle versions must match. The directory cache layout, internal Gradle build operation API and linker flag allowlist may need updates with new Gradle or WPILib releases. Never rename an entry to force a key match.
- Use the default artifact destination. The cache hook selects a project-local cache for that invocation. Custom Gradle cache configurations and configuration cache mode have not been tested. Private cache directories can be removed between builds to reclaim space.

## Development

Install Rust with `rustup target add wasm32-wasip1`. Run `bash build.sh` and `offload extension install --dev .` from this repository. The plugin includes a vendored Apache-2.0 Offload Rust SDK. The fixtures are synthetic planner metadata. Never commit private code, toolchains, logs or build outputs.

For a live transfer test use Python 3, a configured Offload worker, and a WPILib template directory with version.txt containing `shared/` and `cpp/`. The local wrapper and dependencies must already be available offline. Run the same test on each client OS.

```sh
templates="$HOME/wpilib/2026/utility/resources/app/resources/gradle"
python3 tests/reuse.py "$templates"
python3 tests/reuse.py "$templates" --desktop
python3 tests/reuse.py "$templates" --pty
```

The optional `--pty` check requires util-linux `script`. It records the client terminal and checks for Gradle's ANSI execution progress bar.

The test creates a temporary robot project, builds it through Offload, checks a repeated build, checks release deployment against the remote executable, verifies clean build and direct install hits, and checks that `--no-build-cache` and `--rerun-tasks` force compilation in a clean tree. It changes a header to establish local compiler history, then edits the header and a source file separately. Each edit must change the program and leave the unrelated source untouched. The worker must then restore the edited local executable and objects. Finally the test reverts the edits, cleans and rebuilds.
