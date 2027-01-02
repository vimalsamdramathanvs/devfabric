use std::env;
use std::path::PathBuf;

use anyhow::{Context, Result};

use crate::config::{
    load_file_config, normalize_api_url, save_file_config, user_config_path, Config, FileConfig,
    DEFAULT_API_URL, PROJECT_CONFIG_FILE,
};

/// Initialize a DevFabric configuration file with non-secret endpoint preferences.
pub fn init(global: bool, api_url: Option<&str>) -> Result<()> {
    let target = resolve_target_config_path(global)?;
    let mut cfg = if target.exists() {
        load_file_config(&target)?
    } else {
        FileConfig::default()
    };

    let resolved_url = match api_url {
        Some(url) => normalize_api_url(url)?,
        None => cfg
            .api_url
            .clone()
            .unwrap_or_else(|| DEFAULT_API_URL.to_string()),
    };
    cfg.api_url = Some(resolved_url.clone());

    save_file_config(&target, &cfg)?;
    println!("Saved DevFabric configuration to {}", target.display());
    println!("  api_url: {}", resolved_url);
    println!("Note: Credentials are never stored in config files; set DEVFABRIC_API_KEY in your environment.");
    Ok(())
}

/// Display the resolved configuration and its precedence source.
pub fn config_show(config: &Config) -> Result<()> {
    println!("DevFabric Configuration:");
    println!("  api_url:          {} ({})", config.api_url, config.api_url_source);
    println!("  default_language: {}", config.default_language);
    println!("  timeout_seconds:  {}", config.timeout_seconds);
    println!(
        "  api_key:          {}",
        if config.api_key.is_some() {
            "[SET via DEVFABRIC_API_KEY]"
        } else {
            "(not set)"
        }
    );
    Ok(())
}

/// Persist `api_url` to the project or user configuration file.
pub fn config_set_url(url: &str, global: bool) -> Result<()> {
    let normalized = normalize_api_url(url)?;
    let target = resolve_target_config_path(global)?;
    let mut cfg = if target.exists() {
        load_file_config(&target)?
    } else {
        FileConfig::default()
    };
    cfg.api_url = Some(normalized.clone());
    save_file_config(&target, &cfg)?;
    println!("Updated api_url in {}: {}", target.display(), normalized);
    Ok(())
}

/// Print project and user configuration file paths.
pub fn config_path() -> Result<()> {
    let project = env::current_dir()
        .context("Failed to determine current working directory")?
        .join(PROJECT_CONFIG_FILE);
    println!(
        "Project config: {} ({})",
        project.display(),
        if project.exists() { "exists" } else { "not created" }
    );
    match user_config_path() {
        Some(user) => println!(
            "User config:    {} ({})",
            user.display(),
            if user.exists() { "exists" } else { "not created" }
        ),
        None => println!("User config:    (unavailable)"),
    }
    Ok(())
}

fn resolve_target_config_path(global: bool) -> Result<PathBuf> {
    if global {
        user_config_path().context("Could not determine user configuration directory")
    } else {
        Ok(env::current_dir()
            .context("Failed to determine current working directory")?
            .join(PROJECT_CONFIG_FILE))
    }
}

pub fn ai_command(prompt: &str, config: &Config) -> Result<()> {
    println!("Sending AI query to {}: {}", config.api_url, prompt);
    Ok(())
}

pub fn generate_tests(config: &Config) -> Result<()> {
    println!("Generating test cases via {}...", config.api_url);
    Ok(())
}

pub fn debug_command(error: &str, config: &Config) -> Result<()> {
    println!("Debugging via {}: {}", config.api_url, error);
    Ok(())
}

pub fn deploy() -> Result<()> {
    println!("Deploying locally...");
    Ok(())
}
