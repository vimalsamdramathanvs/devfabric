use std::env;
use std::fmt;
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const DEFAULT_API_URL: &str = "http://127.0.0.1:8000";
pub const PROJECT_CONFIG_FILE: &str = ".devfabric.json";

const FORBIDDEN_SECRET_KEYS: &[&str] = &[
    "api_key",
    "apikey",
    "token",
    "access_token",
    "secret",
    "password",
    "credentials",
];

/// Non-secret endpoint preferences persisted in a DevFabric config file.
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct FileConfig {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub api_url: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub default_language: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub timeout_seconds: Option<u64>,
}

/// Source from which the effective `api_url` was resolved.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ConfigSource {
    CliFlag,
    Environment,
    ExplicitFile(PathBuf),
    ProjectFile(PathBuf),
    UserFile(PathBuf),
    Default,
}

impl fmt::Display for ConfigSource {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ConfigSource::CliFlag => write!(f, "CLI flag (--api-url)"),
            ConfigSource::Environment => write!(f, "environment (DEVFABRIC_API_URL)"),
            ConfigSource::ExplicitFile(p) => write!(f, "explicit config ({})", p.display()),
            ConfigSource::ProjectFile(p) => write!(f, "project config ({})", p.display()),
            ConfigSource::UserFile(p) => write!(f, "user config ({})", p.display()),
            ConfigSource::Default => write!(f, "built-in default"),
        }
    }
}

/// Effective runtime configuration for the DevFabric CLI.
#[derive(Clone)]
pub struct Config {
    pub api_url: String,
    pub api_key: Option<String>,
    pub default_language: String,
    pub timeout_seconds: u64,
    pub api_url_source: ConfigSource,
}

impl fmt::Debug for Config {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Config")
            .field("api_url", &self.api_url)
            .field("api_key", &self.api_key.as_ref().map(|_| "[REDACTED]"))
            .field("default_language", &self.default_language)
            .field("timeout_seconds", &self.timeout_seconds)
            .field("api_url_source", &self.api_url_source)
            .finish()
    }
}

impl Config {
    /// Load configuration using standard locations and environment variables.
    pub fn load(cli_api_url: Option<&str>, explicit_config: Option<&Path>) -> Result<Self> {
        let cwd = env::current_dir().context("Failed to determine current working directory")?;
        let env_api_url = env::var("DEVFABRIC_API_URL").ok();
        let env_api_key = env::var("DEVFABRIC_API_KEY").ok();
        let user_path = user_config_path();

        Self::resolve(
            cli_api_url,
            env_api_url.as_deref(),
            env_api_key.as_deref(),
            explicit_config,
            &cwd,
            user_path.as_deref(),
        )
    }

    /// Resolve configuration with deterministic precedence:
    /// CLI flag > environment > explicit/project config > user config > default.
    pub fn resolve(
        cli_api_url: Option<&str>,
        env_api_url: Option<&str>,
        env_api_key: Option<&str>,
        explicit_config: Option<&Path>,
        cwd: &Path,
        user_config: Option<&Path>,
    ) -> Result<Self> {
        let mut api_url = DEFAULT_API_URL.to_string();
        let mut api_url_source = ConfigSource::Default;
        let mut default_language = "python".to_string();
        let mut timeout_seconds = 30_u64;

        // 4. User-level config file (lowest file precedence)
        if let Some(path) = user_config {
            if path.exists() {
                let file_cfg = load_file_config(path)?;
                apply_file_config(
                    &file_cfg,
                    ConfigSource::UserFile(path.to_path_buf()),
                    &mut api_url,
                    &mut api_url_source,
                    &mut default_language,
                    &mut timeout_seconds,
                );
            }
        }

        // 3. Project-local config file (overrides user config)
        let project_path = cwd.join(PROJECT_CONFIG_FILE);
        if project_path.exists() {
            let file_cfg = load_file_config(&project_path)?;
            apply_file_config(
                &file_cfg,
                ConfigSource::ProjectFile(project_path),
                &mut api_url,
                &mut api_url_source,
                &mut default_language,
                &mut timeout_seconds,
            );
        }

        // 3b. Explicit --config file (overrides project/user config)
        if let Some(path) = explicit_config {
            let file_cfg = load_file_config(path)?;
            apply_file_config(
                &file_cfg,
                ConfigSource::ExplicitFile(path.to_path_buf()),
                &mut api_url,
                &mut api_url_source,
                &mut default_language,
                &mut timeout_seconds,
            );
        }

        // 2. Environment variable (overrides config files)
        if let Some(url) = env_api_url.map(str::trim).filter(|s| !s.is_empty()) {
            api_url = normalize_api_url(url)?;
            api_url_source = ConfigSource::Environment;
        }

        // 1. CLI flag (highest precedence)
        if let Some(url) = cli_api_url.map(str::trim).filter(|s| !s.is_empty()) {
            api_url = normalize_api_url(url)?;
            api_url_source = ConfigSource::CliFlag;
        }

        // Credentials come strictly from the environment, never from config files.
        let api_key = env_api_key
            .map(|k| k.trim().to_string())
            .filter(|k| !k.is_empty());

        Ok(Self {
            api_url,
            api_key,
            default_language,
            timeout_seconds,
            api_url_source,
        })
    }
}

fn apply_file_config(
    file_cfg: &FileConfig,
    source: ConfigSource,
    api_url: &mut String,
    api_url_source: &mut ConfigSource,
    default_language: &mut String,
    timeout_seconds: &mut u64,
) {
    if let Some(url) = &file_cfg.api_url {
        let trimmed = url.trim();
        if !trimmed.is_empty() {
            *api_url = trimmed.trim_end_matches('/').to_string();
            *api_url_source = source;
        }
    }
    if let Some(lang) = &file_cfg.default_language {
        let trimmed = lang.trim();
        if !trimmed.is_empty() {
            *default_language = trimmed.to_ascii_lowercase();
        }
    }
    if let Some(timeout) = file_cfg.timeout_seconds {
        if timeout > 0 {
            *timeout_seconds = timeout;
        }
    }
}

/// Validate and normalize an API URL.
pub fn normalize_api_url(raw: &str) -> Result<String> {
    let trimmed = raw.trim().trim_end_matches('/');
    if !(trimmed.starts_with("http://") || trimmed.starts_with("https://")) {
        bail!("Invalid API URL '{}': must start with http:// or https://", raw);
    }
    if trimmed.len() <= "https://".len() && trimmed.starts_with("https://")
        || trimmed.len() <= "http://".len()
    {
        bail!("Invalid API URL '{}': missing host", raw);
    }
    Ok(trimmed.to_string())
}

/// Return the user-level config file path for the current OS.
pub fn user_config_path() -> Option<PathBuf> {
    if let Ok(xdg) = env::var("XDG_CONFIG_HOME") {
        let trimmed = xdg.trim();
        if !trimmed.is_empty() {
            return Some(PathBuf::from(trimmed).join("devfabric").join("config.json"));
        }
    }
    if let Ok(appdata) = env::var("APPDATA") {
        let trimmed = appdata.trim();
        if !trimmed.is_empty() {
            return Some(PathBuf::from(trimmed).join("devfabric").join("config.json"));
        }
    }
    env::var("HOME")
        .ok()
        .map(|h| h.trim().to_string())
        .filter(|h| !h.is_empty())
        .map(|home| PathBuf::from(home).join(".config").join("devfabric").join("config.json"))
}

/// Load and validate a `FileConfig`, rejecting any embedded credential keys.
pub fn load_file_config(path: &Path) -> Result<FileConfig> {
    let raw = fs::read_to_string(path)
        .with_context(|| format!("Failed to read config file: {}", path.display()))?;

    let value: Value = serde_json::from_str(&raw)
        .with_context(|| format!("Invalid JSON in config file: {}", path.display()))?;

    if let Some(obj) = value.as_object() {
        for key in obj.keys() {
            let lower = key.to_ascii_lowercase();
            if FORBIDDEN_SECRET_KEYS.contains(&lower.as_str()) {
                bail!(
                    "Refusing to load credential field '{}' from {}. Set DEVFABRIC_API_KEY in your environment instead.",
                    key,
                    path.display()
                );
            }
        }
    }

    let cfg: FileConfig = serde_json::from_value(value)
        .with_context(|| format!("Invalid configuration schema in {}", path.display()))?;

    if let Some(url) = &cfg.api_url {
        normalize_api_url(url)?;
    }

    Ok(cfg)
}

/// Persist non-secret endpoint preferences to a config file.
pub fn save_file_config(path: &Path, cfg: &FileConfig) -> Result<()> {
    if let Some(url) = &cfg.api_url {
        normalize_api_url(url)?;
    }
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent).with_context(|| {
                format!("Failed to create config directory: {}", parent.display())
            })?;
        }
    }
    let serialized = serde_json::to_string_pretty(cfg)
        .context("Failed to serialize DevFabric configuration")?;
    fs::write(path, format!("{}\n", serialized))
        .with_context(|| format!("Failed to write config file: {}", path.display()))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use std::time::{SystemTime, UNIX_EPOCH};

    use super::*;

    fn temp_dir(label: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = env::temp_dir().join(format!("devfabric_cfg_test_{}_{}", label, nanos));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn precedence_cli_over_env_over_project_over_user_over_default() {
        let root = temp_dir("precedence");
        let project_dir = root.join("project");
        fs::create_dir_all(&project_dir).unwrap();
        let user_cfg = root.join("user_config.json");

        // Default
        let cfg_default = Config::resolve(None, None, None, None, &project_dir, Some(&user_cfg)).unwrap();
        assert_eq!(cfg_default.api_url, DEFAULT_API_URL);
        assert_eq!(cfg_default.api_url_source, ConfigSource::Default);

        // User config overrides default
        save_file_config(
            &user_cfg,
            &FileConfig {
                api_url: Some("http://user.example:8000".to_string()),
                default_language: Some("javascript".to_string()),
                timeout_seconds: Some(45),
            },
        )
        .unwrap();
        let cfg_user = Config::resolve(None, None, None, None, &project_dir, Some(&user_cfg)).unwrap();
        assert_eq!(cfg_user.api_url, "http://user.example:8000");
        assert_eq!(cfg_user.default_language, "javascript");
        assert_eq!(cfg_user.timeout_seconds, 45);

        // Project config overrides user config
        save_file_config(
            &project_dir.join(PROJECT_CONFIG_FILE),
            &FileConfig {
                api_url: Some("http://project.example:9000/".to_string()),
                ..Default::default()
            },
        )
        .unwrap();
        let cfg_project = Config::resolve(None, None, None, None, &project_dir, Some(&user_cfg)).unwrap();
        assert_eq!(cfg_project.api_url, "http://project.example:9000");

        // Env overrides project config
        let cfg_env = Config::resolve(
            None,
            Some("https://env.example:8443/"),
            Some("secret-key"),
            None,
            &project_dir,
            Some(&user_cfg),
        )
        .unwrap();
        assert_eq!(cfg_env.api_url, "https://env.example:8443");
        assert_eq!(cfg_env.api_url_source, ConfigSource::Environment);
        assert_eq!(cfg_env.api_key.as_deref(), Some("secret-key"));

        // CLI flag overrides env
        let cfg_cli = Config::resolve(
            Some("http://cli.example:7000"),
            Some("https://env.example:8443"),
            None,
            None,
            &project_dir,
            Some(&user_cfg),
        )
        .unwrap();
        assert_eq!(cfg_cli.api_url, "http://cli.example:7000");
        assert_eq!(cfg_cli.api_url_source, ConfigSource::CliFlag);

        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn rejects_credentials_stored_in_config_file() {
        let root = temp_dir("reject_secrets");
        let cfg_path = root.join(PROJECT_CONFIG_FILE);
        fs::write(&cfg_path, r#"{"api_url": "http://127.0.0.1:8000", "api_key": "sk-oops"}"#).unwrap();

        let err = load_file_config(&cfg_path).unwrap_err().to_string();
        assert!(err.contains("Refusing to load credential field"));
        assert!(err.contains("DEVFABRIC_API_KEY"));

        let _ = fs::remove_dir_all(&root);
    }

    #[test]
    fn debug_output_redacts_api_key() {
        let cfg = Config {
            api_url: DEFAULT_API_URL.to_string(),
            api_key: Some("my-secret-token".to_string()),
            default_language: "python".to_string(),
            timeout_seconds: 30,
            api_url_source: ConfigSource::Default,
        };
        let dbg = format!("{:?}", cfg);
        assert!(!dbg.contains("my-secret-token"));
        assert!(dbg.contains("[REDACTED]"));
    }
}
