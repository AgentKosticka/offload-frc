# WPILib C++ for Offload

Independent community extension for 2026 GradleRIO C++ projects. The WebAssembly planner recognizes the Gradle plugin version and selects a compatible Docker environment. It uses the project's own Gradle wrapper. No changes to the checkout or local editor settings are required.

## Setup

Use an amd64 rootless Docker host and [Offload](https://github.com/AgentKosticka/Offload). Select your default server first. Obtain the [Linux WPILib installation](https://docs.wpilib.org/en/stable/docs/zero-to-robot/step-2/wpilib-setup.html) for the desired season. This beta was tested with 2026.2.1. The repository and extension package do not redistribute WPILib or vendor SDKs.

```sh
offload extension install frc
git clone --branch v1.0.0-beta.1 https://github.com/AgentKosticka/offload-frc
cd offload-frc
bash prepare.sh user@server "$HOME/wpilib/2026"
```

Review `prepare.sh` and the Dockerfile first. The helper sends the `roborio` and `maven` directories plus a Dockerfile to the same SSH account you configured for Offload. It builds and pins your own environment ID. The reference digest in the manifest assumes a preloaded environment. The helper uses network access to install Debian build dependencies. Budget several GiB for the image and persistent caches.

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
