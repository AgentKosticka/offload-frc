"""Live integration test. Requires a configured Offload server and WPILib templates."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def remote_build(project, pty):
    if not pty:
        subprocess.run(["offload", "build", "--yes"], cwd=project, check=True)
        return

    # util-linux script records the outer PTY. Offload and Gradle both see a
    # terminal, so this also exercises automatic PTY selection by the client.
    env = dict(os.environ, TERM="xterm-256color")
    env.pop("CI", None)
    with tempfile.TemporaryDirectory() as logs:
        transcript = Path(logs) / "build.tty"
        subprocess.run(["script", "-qec", "stty rows 36 cols 130 && offload build --yes",
                        str(transcript)], cwd=project, check=True, env=env)
        output = transcript.read_bytes()
        # Require Gradle's ANSI progress bar, not just Offload's spinner.
        if not re.search(rb"\x1b\[[0-9;]*m[^\r\n]{0,80}\d+% EXECUTING", output):
            raise RuntimeError("Gradle rich progress missing from Offload PTY")


def check(project, templates, desktop, pty):
    def gradle(*args, **env):
        wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
        proc = subprocess.run([str(project / wrapper), "--daemon", "--offline", "--console=plain",
                               *args], cwd=project, env={**os.environ, **env}, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace")
        if proc.returncode:
            raise RuntimeError(proc.stdout)
        return proc.stdout

    def capture(expect_hit):
        payload = project / "build/captured"
        payload.unlink(missing_ok=True)
        log = gradle("deploy", "-PteamNumber=9999", "--info", "-I",
                     str(Path(__file__).with_name("capture.init.gradle").resolve()))
        for kind in ("compile", "link"):
            # Gradle --info can print an in-progress heading before the outcome.
            tasks = re.findall(rf"^> Task :{kind}FrcUserProgram.*ReleaseExecutable.*$", log, re.M)
            if not tasks or ("FROM-CACHE" in tasks[-1]) != expect_hit:
                raise RuntimeError(log)
            print(tasks[-1])
        digest = sha(payload)
        print("GradleRIO payload SHA-256", digest)
        if (digest == remote_hash) != expect_hit:
            raise RuntimeError("Unexpected GradleRIO payload")
        return digest

    # Use a new template with a real WPILib header and a local header.
    version = (templates / "version.txt").read_text().strip()
    year = version.split(".")[0]
    if not re.fullmatch(r"[0-9]{4}", year):
        raise ValueError("Invalid WPILib template version")
    shared = templates / "shared"
    for name in ("gradlew", "gradlew.bat", "settings.gradle"):
        shutil.copy2(shared / name, project)
    (project / "gradlew").chmod(0o755)
    shutil.copytree(shared / "gradle", project / "gradle")
    build = (templates / "cpp/build.gradle").read_text().replace("###GRADLERIOREPLACE###", version)
    if "wpi.platforms.systemcore" in build:
        if desktop:
            build = build.replace("includeDesktopSupport = false", "includeDesktopSupport = true")
            build = build.replace("wpi.sim.addGui().defaultEnabled = true",
                                  "wpi.sim.addGui().defaultEnabled = false")
            shutil.copytree(templates / "cpp/src/test", project / "src/test")
            (project / "src/test/cpp/check.cpp").write_text(
                '#include <catch2/catch_test_macros.hpp>\n#include <filesystem>\n'
                'TEST_CASE("Offload relocated source") { REQUIRE(std::filesystem::exists(__FILE__)); }\n')
        (project / "build.gradle").write_text(build)
        prefs = project / ".wpilib/wpilib_preferences.json"
        prefs.parent.mkdir()
        prefs.write_text('{"teamNumber":9999,"projectYear":"%s","language":"cpp"}' % year)
        source = project / "src/main/cpp/main.cpp"
        source.parent.mkdir(parents=True)
        source.write_text('#ifndef RUNNING_WPILIB_TESTS\n#include <wpi/hal/HAL.h>\n#include <cstdio>\n'
                          'int main(){ HAL_Initialize(); std::puts("Offload HAL ready"); return 0; }\n#endif\n')
        native = project / "build/exe/wpilibUserProgram"
        if desktop:
            native /= "linuxsystemcore"
        native /= "release/wpilibUserProgram"
        remote = project / "dist/frc/frcUserProgram"
        link = "linkWpilibUserProgram" + ("Linuxsystemcore" if desktop else "") + "ReleaseExecutable FROM-CACHE"
        remote_build(project, pty)
        log = gradle("clean", "build")
        if link not in log or sha(remote) != sha(native):
            raise RuntimeError(log)
        if desktop:
            def assert_catch_hits(output):
                for mode in ("Debug", "Release"):
                    task = f"runWpilibUserProgramCatch2TestLinuxx86-64{mode}GoogleTestExe"
                    if f":{task} FROM-CACHE" not in output:
                        raise RuntimeError(output)

            assert_catch_hits(log)
            simulation = gradle("simulateNative")
            if "Offload HAL ready" not in simulation:
                raise RuntimeError(simulation)
            fixture = project / "src/test/resources/probe.txt"
            fixture.parent.mkdir(exist_ok=True)
            fixture.write_text("changed fixture")
            checked = gradle("check")
            if checked.count("All tests passed") < 2:
                raise RuntimeError(checked)
            result = subprocess.run(["offload", "test"], cwd=project, check=True,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            assert_catch_hits(result.stdout)
            print("Verified simulation and Catch2 in both directions")
        before = sha(native)
        source.write_text(source.read_text().replace("return 0", "return 1"))
        gradle("build")
        log = subprocess.check_output(["offload", "build"], cwd=project, text=True)
        if link not in log or sha(remote) != sha(native) or sha(native) == before:
            raise RuntimeError(log)
        print("Verified SystemCore release link in both directions")
        return
    if desktop:
        shutil.copytree(templates / "cpp/src/test", project / "src/test")
        (project / "src/test/cpp/header.cpp").write_text(
            '#include "gtest/gtest.h"\n#include <filesystem>\n'
            'TEST(Offload, RelocatedSource) { EXPECT_TRUE(std::filesystem::exists(__FILE__)) << __FILE__; }\n')
        build = build.replace("includeDesktopSupport = false", "includeDesktopSupport = true")
    (project / "build.gradle").write_text(build)
    (project / ".wpilib").mkdir()
    (project / ".wpilib/wpilib_preferences.json").write_text(
        '{"teamNumber":9999,"projectYear":"%s","language":"cpp"}' % year)
    header = project / "src/main/include/robot.h"
    source = project / "src/main/cpp/main.cpp"
    for path in (source, header):
        path.parent.mkdir(parents=True)
    source.write_text('#include "robot.h"\n#include <frc/Timer.h>\n'
                      '#ifndef RUNNING_FRC_TESTS\n'
                      'int main(){return frc::Timer::GetFPGATimestamp().value() > 0 ? ROBOT : 0;}\n'
                      '#endif\n')
    source.with_name("unrelated.cpp").write_text("int unrelated() { return 7; }\n")
    header.write_text("#define ROBOT 42\n")

    remote_build(project, pty)
    bundle = project / "dist/frc"
    remote_hash = sha(bundle / "frcUserProgram")
    if f"executableSha256={remote_hash}" not in (bundle / "cache.properties").read_text().splitlines():
        raise RuntimeError("Downloaded executable does not match the worker manifest")
    print("Remote executable SHA-256", remote_hash)
    repeat = subprocess.check_output(["offload", "build"], cwd=project, text=True)
    if "UP-TO-DATE" not in repeat:
        raise RuntimeError(repeat)
    if (project / "settings.gradle").read_text().count("gradle/offload-frc.gradle") != 1:
        raise RuntimeError("Registration was not idempotent")
    capture(True)
    # Force a clean build so UP-TO-DATE cannot mask a failed import.
    shutil.rmtree(project / "build")
    log = gradle("build", "-PteamNumber=9999")
    platform_name = "Linuxathena" if desktop else ""
    debug = f"compileFrcUserProgram{platform_name}DebugExecutableFrcUserProgramCpp"
    if f"> Task :{debug} FROM-CACHE" not in log:
        raise RuntimeError(log)
    print("Restored roboRIO debug objects")
    if desktop:
        print("\n".join(line for line in log.splitlines() if line.startswith("> Task :compile")))
        if platform.system() == "Linux" and platform.machine() == "x86_64":
            tests = [line for line in log.splitlines()
                     if line.startswith("> Task :compileFrcUserProgramTestLinuxx86-64")
                     and "CompileCommands" not in line]
            if not tests or any("FROM-CACHE" not in line for line in tests):
                raise RuntimeError("Desktop compiler cache miss\n" + log)
            run = "runFrcUserProgramTestLinuxx86-64DebugGoogleTestExe"

            def check_run(output, restored):
                if restored:
                    if f"> Task :{run} FROM-CACHE" not in output or "[ RUN      ]" in output:
                        raise RuntimeError("Expected a cached test result\n" + output)
                elif "[ RUN      ] Offload.RelocatedSource" not in output:
                    raise RuntimeError("Expected test execution\n" + output)

            def remote_test():
                return subprocess.run(["offload", "test"], cwd=project, text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      check=True).stdout

            check_run(log, True)
            fixture = project / "src/test/resources/cache-fixture.txt"
            fixture.parent.mkdir(exist_ok=True)
            fixture.write_text("local revision")
            check_run(gradle(run), False)
            check_run(remote_test(), True)
            fixture.write_text("remote revision")
            check_run(remote_test(), False)
            check_run(gradle(run), True)
            check_run(gradle(run, GTEST_FILTER="Offload.RelocatedSource"), False)
            check_run(gradle(run), True)
            fixture.unlink()
            check_run(gradle(run), True)
            print("Restored GoogleTest results in both directions")
    for kind in ("compile", "link"):
        hit = re.search(rf"^> Task :{kind}FrcUserProgram(?:Linuxathena)?ReleaseExecutable\S* FROM-CACHE$", log, re.M)
        if not hit:
            raise RuntimeError(log)
        print(hit.group())
    if not any(sha(f) == remote_hash for f in (project / "build/exe").rglob("frcUserProgram") if f.is_file()):
        raise RuntimeError("Local build differs from remote executable")
    if desktop:
        subprocess.run(["offload", "test"], cwd=project, check=True)
        gradle("runFrcUserProgramTestLinuxx86-64DebugGoogleTestExe")
    # No build/deploy task is requested here.
    install = f"installFrcUserProgram{platform_name}ReleaseExecutable"
    direct = gradle("clean", install, "-PteamNumber=9999")
    for kind in ("compile", "link"):
        if not re.search(rf"^> Task :{kind}FrcUserProgram{platform_name}ReleaseExecutable\S* FROM-CACHE$", direct, re.M):
            raise RuntimeError(direct)
    for flag in ("--no-build-cache", "--rerun-tasks"):
        forced = gradle("clean", debug, flag, "-PteamNumber=9999")
        if f"> Task :{debug}" not in forced.splitlines():
            raise RuntimeError(forced)
    # The first local miss seeds Gradle's native compiler history. On the next
    # edit only the source including robot.h should be passed to the compiler.
    task = "compileFrcUserProgram" + ("Linuxathena" if desktop else "") + "ReleaseExecutableFrcUserProgramCpp"
    report = project / "build/tmp" / task / "output.txt"

    def check_edit(path, contents, previous):
        path.write_text(contents)
        digest = capture(False)
        if digest == previous:
            raise RuntimeError(f"Editing {path.name} left a stale executable")
        compiled = re.findall(r"^compiling (.+) successful\.", report.read_text(errors="replace"), re.M)
        if compiled != ["main.cpp"]:
            raise RuntimeError(f"Expected only main.cpp to recompile after editing {path.name}, got {compiled}")
        print(f"Editing {path.name} recompiled only main.cpp")
        return digest

    header.write_text("#define ROBOT 97\n")
    first = capture(False)
    second = check_edit(header, "#define ROBOT 98\n", first)
    original = source.read_text()
    local_hash = check_edit(source, original.replace("? ROBOT :", "? ROBOT + 1 :"), second)
    # This revision has only ever been built locally.
    result = subprocess.run(["offload", "build"], cwd=project, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
    for kind in ("compile", "link"):
        hit = re.search(rf"^> Task :{kind}FrcUserProgram{platform_name}ReleaseExecutable\S* FROM-CACHE$", result.stdout, re.M)
        if not hit:
            raise RuntimeError(result.stdout)
        print("Worker restored", hit.group())
    if sha(bundle / "frcUserProgram") != local_hash:
        raise RuntimeError("Worker did not restore the local program")
    source.write_text(original)
    header.write_text("#define ROBOT 42\n")
    capture(True)
    subprocess.run(["offload", "clean"], cwd=project, check=True)
    if (bundle / "frcUserProgram").exists():
        raise RuntimeError("Clean left a managed executable")
    remote_build(project, False)
    if sha(bundle / "frcUserProgram") != remote_hash:
        raise RuntimeError("Clean rebuild produced a different program")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("templates", type=Path, help="WPILib resources/gradle directory")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--pty", action="store_true", help="check rich Gradle output with util-linux script")
    args = parser.parse_args()
    print(platform.platform())
    with tempfile.TemporaryDirectory(prefix="frc-reuse-") as directory:
        check(Path(directory), args.templates, args.desktop, args.pty)
