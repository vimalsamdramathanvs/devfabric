use std::time::Duration;

use anyhow::Result;
use reqwest::Client;

use crate::config::Config;

/// HTTP client configured from resolved `Config` preferences.
#[derive(Debug, Clone)]
pub struct AiClient {
    http: Client,
    config: Config,
}

impl AiClient {
    /// Construct a new `AiClient` using the resolved configuration.
    pub fn new(config: Config) -> Result<Self> {
        let http = Client::builder()
            .timeout(Duration::from_secs(config.timeout_seconds))
            .build()?;
        Ok(Self { http, config })
    }

    /// Return the resolved API base URL.
    pub fn api_url(&self) -> &str {
        &self.config.api_url
    }

    /// Return whether an environment API key is configured.
    pub fn has_api_key(&self) -> bool {
        self.config.api_key.is_some()
    }

    /// Access the underlying `reqwest::Client`.
    pub fn http(&self) -> &Client {
        &self.http
    }
}
