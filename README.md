# WPILib C++ for Offload

Build a 2026 GradleRIO C++ project on a Linux Offload worker, then use **WPILib: Deploy Robot Code** normally. On a cache hit, Gradle restores both the compiled objects and the linked roboRIO release executable. GradleRIO still handles installation, robot discovery, libraries, static files and program startup.

## Setup

Configure an amd64 worker with [Offload](https://github.com/AgentKosticka/Offload) using `offload setup user@host`. Install the FRC extension with `offload extension install frc`. For an unpublished checkout, follow [Development](#development) instead.

1. In the robot project, run **Offload: Build** or `offload build`. Wait for the artifact download to finish. The first build pulls a pinned toolchain and downloads Gradle and vendor dependencies. Allow several GiB for images and caches.
2. Once per project, review the two scripts downloaded to `dist/frc/` and register the cache with the project wrapper.

   ```sh
   ./gradlew -I dist/frc/register.init.gradle help
   ```

   On Windows use `gradlew.bat`. The command copies `cache.gradle` to `gradle/offload-frc.gradle` and adds one apply line to `settings.gradle`. It can be repeated and refuses to replace a different installed script. It adds `org.gradle.caching=true` to `gradle.properties` when absent. Existing preferences are preserved. Commit the registration changes together to register the team. Keep `dist/`, `build/` and `.gradle/` out of version control. The Offload planner cannot edit local settings or execute a local installer.
3. After each successful **Offload: Build**, choose **WPILib: Build Robot Code** or **WPILib: Deploy Robot Code** (`./gradlew build` or `./gradlew deploy`). No custom deploy command, IDE setting or Gradle flag is needed. Keep the local WPILib installation and project dependencies available for GradleRIO.

Gradle can restore matching C++ objects for any task, including `assemble`, direct install tasks, debug deploys, simulation and tests. Only tasks actually built and cached by the worker can hit. Debug and desktop links and test execution still run locally when needed. Desktop objects require the same OS, architecture, toolchain and Gradle input fingerprints. Debug information may reference paths on the worker. For the first build or deployment in a clean checkout, look for `FROM-CACHE` on both `compileFrcUserProgram…ReleaseExecutableFrcUserProgramCpp` and `linkFrcUserProgram…ReleaseExecutable`. Subsequent deployments can show `UP-TO-DATE`. A cache miss runs the usual local build. A failed compile or link prevents deployment of the program.

To disable reuse, remove the apply line and `gradle/offload-frc.gradle`. To upgrade the hook, compare that file with the newly downloaded `dist/frc/cache.gradle` and copy the reviewed version into place. Run registration again to configure the cache default. Remove the added cache preference if uninstalling. Use `--no-build-cache` to disable reuse or `--rerun-tasks` to force execution.

## How reuse works

The WebAssembly planner runs the project's wrapper with `build --build-cache`. Offload syncs the project's own `build.gradle`, `settings.gradle`, `gradle.properties` and wrapper under the usual ignore rules. The worker passes `--max-workers` based on the server CPU limit (up to eight), `-Dorg.gradle.jvmargs=-Xmx768m` and `--no-daemon`. These command-line options take precedence over the corresponding project settings. A worker-only staging task follows the native install task selected by the standard `roborio.artifacts.frcCpp` configuration. It handles projects with and without desktop support. No deploy task runs on the worker.

The worker listens for Gradle task input snapshots and matches them to successful native tasks by build operation ID. It uses the cache key from the snapshot, including on warm builds. Gradle inherits stdin, stdout and stderr directly. With `--console=auto`, interactive Offload sessions get Gradle's rich progress display and non-interactive sessions keep plain output.

Offload downloads available Gradle cache entries (`compile.entry`, `link.entry` and `native-*.entry`), their keys and SHA-256 digests in `cache.properties`, the integration scripts, `frcUserProgram`, shared libraries and any test results under `dist/frc/`. It does not copy Gradle history, locks or the worker's dependency cache. Only use trusted workers and projects.

The installed hook enables a private, pull-only directory cache under `.gradle/offload-frc/cache/` for any invocation with a downloaded manifest and caching enabled. It verifies the downloaded entries before importing them. Gradle computes its own keys on both machines. Gradle tracks C++ sources and included headers through its native incremental compiler. The hook adds only vendor declarations and build configuration as file inputs. Gradle retains its compiler, flags, platform, object and library fingerprints. On a cache miss with warm compiler history, editing a header recompiles the sources that depend on it. The first build after a hook upgrade can rebuild the entire release target as its cache key changes. The hook opts only the standard linuxathena release executable with the expected roboRIO GCC flags into linker caching. Custom linker arguments fall back to normal linking. Archive order is tracked separately from host-specific directory enumeration of shared libraries.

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

- Detection requires a Groovy `build.gradle` with a literal 2026 GradleRIO version, `gradlew` and the wrapper JAR. The integration targets standard single-project WPILib C++ layouts with `settings.gradle` and the default release target. A Linux worker cannot supply Windows or macOS desktop objects.
- Tested with GradleRIO 2026.2.1, Gradle 8.11 and Java 17 on separate Linux x86-64 machines. The smoke test calls the real GradleRIO native artifact with a recording DeployUtils transport. It compares the bytes supplied to the upload operation with the worker's executable and checksum. It never connects to a robot. Physical roboRIO transfer, execution and the VS Code UI are unverified.
- Linux-to-Linux tests restored roboRIO debug and release objects plus the release link. The six desktop and test compile tasks missed between the worker and client. A desktop debug compile hit across separate checkouts using the same Linux toolchain. Matching OS alone does not guarantee a cache hit.
- Windows and macOS cache reuse is unverified. Gradle fingerprints can vary with host toolchains, plugin versions, path-dependent arguments, line endings, library files or generated inputs. Gradle versions must match. The directory cache layout, internal Gradle build operation API and linker flag allowlist may need updates with new Gradle or WPILib releases. Never rename an entry to force a key match.
- Use the default artifact destination. The cache hook selects a project-local cache for that invocation. Custom Gradle cache configurations and configuration cache mode have not been tested. Private cache directories can be removed between builds to reclaim space.

## Development

Install Rust with `rustup target add wasm32-wasip1`. Run `bash build.sh` and `offload extension install --dev .` from this repository. The plugin includes a vendored Apache-2.0 Offload Rust SDK. The fixtures are synthetic planner metadata. Never commit private code, toolchains, logs or build outputs.

For a live transfer test use Python 3, a configured Offload worker, and the WPILib 2026.2.1 template directory containing `shared/` and `cpp/`. The local wrapper and dependencies must already be available offline. Run the same test on each client OS.

```sh
templates="$HOME/wpilib/2026/utility/resources/app/resources/gradle"
python3 tests/reuse.py "$templates"
python3 tests/reuse.py "$templates" --desktop
python3 tests/reuse.py "$templates" --pty
```

The optional `--pty` check requires util-linux `script`. It records the client terminal and checks for Gradle's ANSI execution progress bar.

The test creates a temporary robot project, builds it through Offload, registers twice, checks release deployment against the remote executable, verifies clean build and direct install hits, and checks that `--no-build-cache` and `--rerun-tasks` force compilation in a clean tree. It changes a header to establish local compiler history, then edits the header and a source file separately. Each edit must change the program and leave the unrelated source untouched. Finally, the test reverts the edits and verifies reuse again.
