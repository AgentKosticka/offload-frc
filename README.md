# WPILib C++ for Offload

Independent community extension for 2026 GradleRIO C++ projects. The WebAssembly planner recognizes the Gradle plugin version and selects a compatible Docker environment. It uses the project's own Gradle wrapper. No changes to the checkout or local editor settings are required.

Gradle commands use the shell path reported by the selected Offload server. Older servers or invalid shell paths fall back to `/bin/sh`.

## Setup

Run `offload setup user@host` with [Offload](https://github.com/AgentKosticka/Offload) on an amd64 server. From your project directory run

```sh
offload extension install frc
offload build
```

Docker pulls the digest-pinned public toolchain on first use. Allow several GiB for images and caches. The optional `prepare.sh` helper is for custom environments only.

## Usage

From the checkout containing `build.gradle` and `gradlew` run the following.

```sh
offload plan build
offload build
offload test
offload build --input offline=true
```

The first online build downloads the Gradle distribution and vendor dependencies. Offline mode adds Gradle's offline flag. The extension requests worker network permission for dependency resolution. Tests require desktop support in the project. Build invokes the release install task to stage native dependencies. The executable and shared libraries are downloaded under `dist/frc`. This beta does not deploy to hardware, start graphical simulation or override IDE buttons.

Detection requires a Groovy `build.gradle` with a literal GradleRIO version, wrapper script and wrapper JAR. Standard release tasks and Linux paths are assumed. Unsupported seasons produce an explicit error. Review the input exclusions and cache settings if your project uses custom layout or build scripts.

## Development

Install Rust with `rustup target add wasm32-wasip1` and run `bash build.sh`. The plugin directory includes a small vendored copy of the Apache-2.0 Offload Rust SDK. Fixtures are synthetic metadata for the planner, not runnable Gradle projects. Never commit toolchains, private code, logs or build outputs.

For another season add a Dockerfile and named environment, implement version selection in `plugin/src/main.rs`, update task and artifact mappings, add test fixtures and publish a new package. No core release is necessary.
