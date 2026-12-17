use offload_sdk::{json, serve, Value};

fn remote_shell(ctx: &Value) -> &str {
    ctx["server"]["shell"]
        .as_str()
        .filter(|shell| {
            shell.starts_with('/')
                && shell
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || matches!(c, '/' | '.' | '_' | '-' | '+'))
        })
        .unwrap_or("/bin/sh")
}

fn plan(ctx: &Value) -> Result<Value, String> {
    let gradle = ctx["files"]["build.gradle"].as_str().unwrap_or_default();
    let version = gradle
        .lines()
        .find(|line| {
            (line.contains("edu.wpi.first.GradleRIO") || line.contains("org.wpilib.GradleRIO"))
                && !line.trim_start().starts_with("//")
        })
        .and_then(|line| line.split_once("version"))
        .and_then(|(_, v)| v.split(['\'', '"']).nth(1));
    if ctx["hook"] == "detect" {
        return Ok(
            json!({"match":gradle.contains("edu.wpi.first.GradleRIO") || gradle.contains("org.wpilib.GradleRIO")}),
        );
    }
    let version = ctx["requirements"]["native"]["GradleRIO"]
        .as_str()
        .or(version)
        .ok_or("Cannot resolve GradleRIO version. Use a literal plugin version in build.gradle.")?;
    let season = version
        .split_once('.')
        .map(|(year, _)| year)
        .filter(|year| year.len() == 4 && year.bytes().all(|b| b.is_ascii_digit()))
        .ok_or("unsupported GradleRIO version format")?;
    let systemcore = gradle.lines().any(|line| {
        !line.trim_start().starts_with("//")
            && (line.contains("wpi.platforms.systemcore") || line.contains("targets.systemcore."))
    });
    if ctx["hook"] == "resolve" {
        let mut native = json!({"GradleRIO":version});
        if let Some(distribution) = ctx["files"]["gradle/wrapper/gradle-wrapper.properties"]
            .as_str()
            .and_then(|text| {
                text.lines()
                    .find_map(|line| line.trim().strip_prefix("distributionUrl="))
            })
            .and_then(|url| url.rsplit('/').next())
            .and_then(|name| name.strip_prefix("gradle-"))
            .and_then(|name| {
                name.strip_suffix("-bin.zip")
                    .or_else(|| name.strip_suffix("-all.zip"))
            })
        {
            native["Gradle"] = json!(distribution);
        }
        let mut requires = json!({"java":">=17"});
        if systemcore {
            requires["gcc"] = json!(">=14, <15");
        }
        return Ok(json!({"native":native,"requires":requires}));
    }
    let workers = ctx["server"]["limits"]["CPUs"].as_u64().unwrap_or(4).min(8);
    let shell = remote_shell(ctx).to_string();
    let task = match ctx["action"].as_str() {
        Some("build") => "build",
        Some("test") => "check",
        Some("clean") => "clean",
        _ => return Err("Unknown action".into()),
    };
    let prepare = if task == "clean" || ctx["inputs"]["offline"] == "true" {
        "no"
    } else {
        "yes"
    };
    let installer = if systemcore {
        "installSystemCoreToolchain"
    } else {
        "installRoboRioToolchain"
    };
    let mut script = format!("season={season}\noffload_prepare={prepare}\ninstaller={installer}\n");
    script.push_str(include_str!("../gradle/sdk.sh"));
    let body = if task != "clean" {
        include_str!("../gradle/worker.sh")
    } else {
        r#"exec "$@""#
    };
    script.push_str(body);
    let mut argv = vec![shell.clone(), "-ec".into(), script, "offload".into()];
    if task != "clean" {
        argv.extend([
            include_str!("../../integration").into(),
            include_str!("../gradle/worker.init.gradle").into(),
            task.into(),
        ]);
    }
    argv.extend([
        shell,
        "./gradlew".into(),
        task.into(),
        "--console=auto".into(),
        format!("--max-workers={workers}"),
        "-Dorg.gradle.jvmargs=-Xmx768m".into(),
    ]);
    argv.push("--no-daemon".into());
    if ctx["inputs"]["offline"] == "true" {
        argv.push("--offline".into())
    }
    Ok(json!({"steps":[{"argv":argv}]}))
}
fn main() {
    serve(plan)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn discover_project_versions() {
        for suffix in ["bin", "all"] {
            let discovery = plan(&json!({"hook":"resolve","files":{
                "build.gradle":"id 'edu.wpi.first.GradleRIO' version '2026.2.1'",
                "gradle/wrapper/gradle-wrapper.properties":format!("distributionUrl=https://example.invalid/gradle-8.11-{suffix}.zip")
            }})).unwrap();
            assert_eq!(
                discovery,
                json!({"native":{"GradleRIO":"2026.2.1","Gradle":"8.11"},"requires":{"java":">=17"}})
            );
            let result =
                plan(&json!({"hook":"plan","requirements":discovery,"action":"build"})).unwrap();
            assert!(result["steps"][0]["argv"][2]
                .as_str()
                .unwrap()
                .contains("season=2026"));
        }
    }

    #[test]
    fn future_projects_use_their_own_versions_and_wrapper() {
        for version in ["2027.1.0-beta-1", "2032.4.0"] {
            let discovery = plan(&json!({"hook":"resolve","files":{
                "build.gradle":format!("id 'edu.wpi.first.GradleRIO' version '{version}'"),
                "gradle/wrapper/gradle-wrapper.properties":"distributionUrl=https://example.invalid/gradle-9.1.0-bin.zip"
            }})).unwrap();
            assert_eq!(discovery["native"]["GradleRIO"], version);
            assert_eq!(discovery["native"]["Gradle"], "9.1.0");
            for (action, task) in [("build", "build"), ("test", "check"), ("clean", "clean")] {
                let result =
                    plan(&json!({"hook":"plan","requirements":discovery,"action":action})).unwrap();
                let args = result["steps"][0]["argv"].as_array().unwrap();
                let script = args[2].as_str().unwrap();
                assert!(script.starts_with(&format!("season={}\n", &version[..4])));
                assert!(args
                    .windows(2)
                    .any(|pair| pair[0] == "./gradlew" && pair[1] == task));
                assert_eq!(script.contains("offload_prepare=yes"), action != "clean");
            }
        }
    }

    #[test]
    fn systemcore_project() {
        let mut ctx = json!({"hook":"detect","action":"build","files":{"build.gradle":"id 'org.wpilib.GradleRIO' version '2027.0.0-alpha-8'\ntargetPlatform wpi.platforms.systemcore"}});
        assert_eq!(plan(&ctx).unwrap()["match"], true);
        ctx["hook"] = json!("resolve");
        ctx["requirements"] = plan(&ctx).unwrap();
        assert_eq!(ctx["requirements"]["requires"]["gcc"], ">=14, <15");
        ctx["hook"] = json!("plan");
        assert!(plan(&ctx).unwrap()["steps"][0]["argv"][2]
            .as_str()
            .unwrap()
            .contains("installer=installSystemCoreToolchain"));
    }

    #[test]
    fn seasons() {
        for (version, ok) in [
            ("2026.2.1", true),
            ("2023.1.1", true),
            ("2025.3.2", true),
            ("2027.1.0-beta-1", true),
            ("x.1", false),
        ] {
            let ctx = json!({"action":"build","files":{"build.gradle":format!("id 'edu.wpi.first.GradleRIO' version '{version}'")}});
            assert_eq!(plan(&ctx).is_ok(), ok);
        }
    }

    #[test]
    fn build_and_test_transfer_cache_scripts() {
        for action in ["build", "clean", "test"] {
            let ctx = json!({
                "action": action,
                "inputs": {"offline": "true"},
                "files": {"build.gradle": "id 'edu.wpi.first.GradleRIO' version '2026.2.1'"}
            });
            let result = plan(&ctx).unwrap();
            let argv = result["steps"][0]["argv"].as_array().unwrap();
            assert!(argv.iter().any(|arg| arg == "--offline"));
            assert!(argv.iter().any(|arg| arg == "./gradlew"));
            let worker = argv[2].as_str().unwrap();
            assert_eq!(worker.contains("--build-cache"), action != "clean");
            for script in [
                include_str!("../../integration"),
                include_str!("../gradle/worker.init.gradle"),
            ] {
                assert_eq!(argv.iter().any(|arg| arg == script), action != "clean");
            }
        }
    }

    #[test]
    fn uses_remote_shell() {
        let ctx = json!({
            "action":"build",
            "files":{"build.gradle":"id 'edu.wpi.first.GradleRIO' version '2026.2.1'"},
            "server":{"shell":"/bin/zsh"}
        });
        let result = plan(&ctx).unwrap();
        let argv = result["steps"][0]["argv"].as_array().unwrap();
        assert_eq!(argv[0].as_str(), Some("/bin/zsh"));
        assert!(argv
            .windows(2)
            .any(|pair| pair[0] == "/bin/zsh" && pair[1] == "./gradlew"));
        assert!(!argv.iter().any(|arg| arg.as_str() == Some("bash")));
    }

    #[test]
    fn invalid_remote_shell_uses_posix_fallback() {
        for shell in ["bash -c bad", "relative-shell"] {
            let ctx = json!({
                "action":"build",
                "files":{"build.gradle":"id 'edu.wpi.first.GradleRIO' version '2026.2.1'"},
                "server":{"shell":shell}
            });
            let result = plan(&ctx).unwrap();
            assert_eq!(result["steps"][0]["argv"][0].as_str(), Some("/bin/sh"));
        }
    }
}
