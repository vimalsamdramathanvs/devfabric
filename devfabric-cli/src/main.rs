mod ai_client;
mod cli;
mod commands;
mod config;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    cli::run()
}
