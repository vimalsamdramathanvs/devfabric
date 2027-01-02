use std::process::Command;

#[test]
fn reports_the_cargo_package_version() {
    let output = Command::new(env!("CARGO_BIN_EXE_devfabric"))
        .arg("--version")
        .output()
        .expect("run devfabric --version");

    assert!(output.status.success());
    let expected = format!("devfabric {}\n", env!("CARGO_PKG_VERSION"));
    assert_eq!(output.stdout, expected.as_bytes());
}

#[test]
fn help_lists_the_version_option() {
    let output = Command::new(env!("CARGO_BIN_EXE_devfabric"))
        .arg("--help")
        .output()
        .expect("run devfabric --help");

    assert!(output.status.success());
    let help = String::from_utf8(output.stdout).expect("help text is UTF-8");
    assert!(help
        .lines()
        .any(|line| line.trim_start().starts_with("--version ")));
}
