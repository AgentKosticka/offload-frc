"""Live integration test. Requires a configured Offload server and WPILib 2026."""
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
        subprocess.run(["offload", "build"], cwd=project, check=True)
        return

    # util-linux script records the outer PTY. Offload and Gradle both see a
    # terminal, so this also exercises automatic PTY selection by the client.
    env = dict(os.environ, TERM="xterm-256color")
    env.pop("CI", None)
    with tempfile.TemporaryDirectory() as logs:
        transcript = Path(logs) / "build.tty"
        subprocess.run(["script", "-qec", "stty rows 36 cols 130 && offload build",
                        str(transcript)], cwd=project, check=True, env=env)
        output = transcript.read_bytes()
        # Require Gradle's ANSI progress bar, not just Offload's spinner.
        if not re.search(rb"\x1b\[[0-9;]*m[^\r\n]{0,80}\d+% EXECUTING", output):
            raise RuntimeError("Gradle rich progress missing from Offload PTY")


def check(project, templates, desktop, pty):
    def gradle(*args):
        wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
        proc = subprocess.run([str(project / wrapper), "--daemon", "--offline", "--console=plain",
                               *args], cwd=project, stdout=subprocess.PIPE,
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
    shared = templates / "shared"
    for name in ("gradlew", "gradlew.bat", "settings.gradle"):
        shutil.copy2(shared / name, project)
    (project / "gradlew").chmod(0o755)
    shutil.copytree(shared / "gradle", project / "gradle")
    build = (templates / "cpp/build.gradle").read_text().replace("###GRADLERIOREPLACE###", "2026.2.1")
    if desktop:
        shutil.copytree(templates / "cpp/src/test", project / "src/test")
        build = build.replace("includeDesktopSupport = false", "includeDesktopSupport = true")
    (project / "build.gradle").write_text(build)
    (project / ".wpilib").mkdir()
    (project / ".wpilib/wpilib_preferences.json").write_text(
        '{"teamNumber":9999,"projectYear":"2026","language":"cpp"}')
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
    for _ in range(2):
        gradle("-I", "dist/frc/register.init.gradle", "help")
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
    for kind in ("compile", "link"):
        hit = re.search(rf"^> Task :{kind}FrcUserProgram(?:Linuxathena)?ReleaseExecutable\S* FROM-CACHE$", log, re.M)
        if not hit:
            raise RuntimeError(log)
        print(hit.group())
    if not any(sha(f) == remote_hash for f in (project / "build/exe").rglob("frcUserProgram") if f.is_file()):
        raise RuntimeError("Local build differs from remote executable")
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
    check_edit(source, original.replace("? ROBOT :", "? ROBOT + 1 :"), second)
    source.write_text(original)
    header.write_text("#define ROBOT 42\n")
    capture(True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("templates", type=Path, help="WPILib resources/gradle directory")
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--pty", action="store_true", help="check rich Gradle output with util-linux script")
    args = parser.parse_args()
    print(platform.platform())
    with tempfile.TemporaryDirectory(prefix="frc-reuse-") as directory:
        check(Path(directory), args.templates, args.desktop, args.pty)
