use offload_sdk::{json, serve, Value};
fn plan(ctx: &Value) -> Result<Value, String> {
    let gradle = ctx["files"]["build.gradle"].as_str().unwrap_or_default();
    let version = gradle
        .lines()
        .find(|line| {
            line.contains("edu.wpi.first.GradleRIO") && !line.trim_start().starts_with("//")
        })
        .and_then(|line| line.split_once("version"))
        .and_then(|(_, v)| v.split(['\'', '"']).nth(1));
    if ctx["hook"] == "detect" {
        return Ok(json!({"match":gradle.contains("edu.wpi.first.GradleRIO")}));
    }
    let version = version
        .ok_or("Cannot resolve GradleRIO version. Use a literal plugin version in build.gradle.")?;
    if !version.starts_with("2026.") {
        return Err(format!("GradleRIO {version} is unsupported. Install an extension with this season's toolchain."));
    }
    if let Some(arch) = ctx["server"]["arch"].as_str() {
        if arch != "amd64" {
            return Err("This WPILib image requires an amd64 server".into());
        }
    }
    let workers = ctx["server"]["limits"]["CPUs"].as_u64().unwrap_or(4).min(8);
    let task = match ctx["action"].as_str() {
        Some("build") => "build",
        Some("test") => "runFrcUserProgramTestLinuxx86-64DebugGoogleTestExe",
        Some("clean") => "clean",
        _ => return Err("Unknown action".into()),
    };
    let mut argv = vec![
        "bash".to_string(),
        "-ec".into(),
        r#"mkdir -p /root/wpilib/2026; if [ ! -e /root/wpilib/2026/roborio ]; then ln -s /usr/local /root/wpilib/2026/roborio; fi; exec bash "$@""#.into(),
        "offload".into(),
        "./gradlew".into(),
        task.into(),
        "--console=plain".into(),
        format!("--max-workers={workers}"),
        "-Dorg.gradle.jvmargs=-Xmx768m".into(),
    ];
    if task == "build" {
        argv.push("installFrcUserProgramLinuxathenaReleaseExecutable".into());
    }
    argv.push("--no-daemon".into());
    if ctx["inputs"]["offline"] == "true" {
        argv.push("--offline".into())
    }
    Ok(json!({"environment":"2026","steps":[{"argv":argv}]}))
}
fn main() {
    serve(plan)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn seasons() {
        for (version, ok) in [("2026.2.1", true), ("2023.1.1", false)] {
            let ctx = json!({"action":"build","files":{"build.gradle":format!("id 'edu.wpi.first.GradleRIO' version '{version}'")}});
            assert_eq!(plan(&ctx).is_ok(), ok);
        }
    }
}
