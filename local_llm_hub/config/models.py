"""Configuration models for LLM Hub using Pydantic."""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field, field_validator


class ModelConfig(BaseModel):
    """Configuration for model-specific settings."""
    
    name: str = Field(..., description="Model name/identifier")
    temperature: Optional[float] = Field(0.7, ge=0.0, le=2.0, description="Model temperature (0-2)")
    max_tokens: Optional[int] = Field(2048, ge=1, description="Max tokens to generate")
    top_p: Optional[float] = Field(0.9, ge=0.0, le=1.0, description="Top-p sampling parameter")
    top_k: Optional[int] = Field(40, ge=1, description="Top-k sampling parameter")
    repeat_penalty: Optional[float] = Field(1.1, ge=0.0, description="Repeat penalty")
    custom_params: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Custom model parameters")

    class Config:
        json_schema_extra = {
            "example": {
                "name": "llama2",
                "temperature": 0.7,
                "max_tokens": 2048,
                "top_p": 0.9,
                "top_k": 40,
                "repeat_penalty": 1.1
            }
        }


class ProviderConfig(BaseModel):
    """Configuration for LLM providers."""
    
    name: str = Field(..., description="Provider name (e.g., 'ollama', 'openai')")
    type: str = Field(..., description="Provider type identifier")
    enabled: bool = Field(True, description="Whether this provider is enabled")
    endpoint: str = Field(..., description="Provider endpoint URL or host")
    port: Optional[int] = Field(None, ge=1, le=65535, description="Provider port (optional)")
    api_key: Optional[str] = Field(None, description="API key if required")
    timeout: int = Field(30, ge=1, description="Request timeout in seconds")
    max_retries: int = Field(3, ge=0, description="Max retry attempts")
    retry_delay: float = Field(1.0, ge=0.1, description="Delay between retries (seconds)")
    verify_ssl: bool = Field(True, description="Verify SSL certificates")
    models: Optional[List[ModelConfig]] = Field(default_factory=list, description="Model-specific configs")
    custom_config: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Custom provider-specific config")

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, v: str) -> str:
        """Accept bare hostnames, IPs, and full URLs."""
        return v

    class Config:
        json_schema_extra = {
            "example": {
                "name": "ollama-local",
                "type": "ollama",
                "enabled": True,
                "endpoint": "http://localhost",
                "port": 11434,
                "timeout": 30,
                "max_retries": 3,
                "retry_delay": 1.0,
                "models": [
                    {
                        "name": "llama2",
                        "temperature": 0.7,
                        "max_tokens": 2048
                    }
                ]
            }
        }


class SystemConfig(BaseModel):
    """System-wide configuration settings."""
    
    refresh_interval: int = Field(5, ge=1, description="Auto-refresh interval in seconds")
    max_concurrent_requests: int = Field(5, ge=1, description="Max concurrent API requests")
    request_timeout: int = Field(60, ge=10, description="Global request timeout (seconds)")
    log_level: str = Field("INFO", description="Logging level (DEBUG, INFO, WARNING, ERROR)")
    enable_debug: bool = Field(False, description="Enable debug endpoints")
    cors_origins: List[str] = Field(default_factory=lambda: ["*"], description="CORS allowed origins")
    cache_enabled: bool = Field(True, description="Enable response caching")
    cache_ttl: int = Field(300, ge=0, description="Cache TTL in seconds")

    class Config:
        json_schema_extra = {
            "example": {
                "refresh_interval": 5,
                "max_concurrent_requests": 5,
                "request_timeout": 60,
                "log_level": "INFO",
                "enable_debug": False,
                "cache_enabled": True,
                "cache_ttl": 300
            }
        }


class FallbackRule(BaseModel):
    """Rule for provider fallback behavior."""
    
    enabled: bool = Field(True, description="Enable this fallback rule")
    primary_provider: str = Field(..., description="Primary provider name")
    fallback_providers: List[str] = Field(default_factory=list, description="Fallback providers in order")
    on_timeout: bool = Field(True, description="Use fallback on timeout")
    on_error: bool = Field(True, description="Use fallback on error")


class AgentBehaviorConfig(BaseModel):
    """Configuration for agent behavior and rules."""
    
    auto_select_enabled: bool = Field(False, description="Enable automatic provider selection")
    auto_select_strategy: str = Field("round-robin", description="Strategy: round-robin, priority, or random")
    provider_priority: List[str] = Field(default_factory=list, description="Provider priority list (highest to lowest)")
    fallback_rules: List[FallbackRule] = Field(default_factory=list, description="Fallback behavior rules")
    default_model: Optional[str] = Field(None, description="Default model to use if not specified")
    model_selection_strategy: str = Field("first-available", description="How to select model: first-available or best-fit")
    enable_model_caching: bool = Field(True, description="Cache model lists from providers")
    cache_expiry_minutes: int = Field(10, ge=1, description="Model cache expiry in minutes")

    class Config:
        json_schema_extra = {
            "example": {
                "auto_select_enabled": False,
                "auto_select_strategy": "round-robin",
                "provider_priority": ["ollama-local"],
                "fallback_rules": [],
                "default_model": "llama2",
                "model_selection_strategy": "first-available",
                "enable_model_caching": True,
                "cache_expiry_minutes": 10
            }
        }


class AppConfig(BaseModel):
    """Complete application configuration."""
    
    version: str = Field("1.0.0", description="Config schema version")
    app_name: str = Field("LLM Hub", description="Application name")
    debug: bool = Field(False, description="Debug mode")
    providers: List[ProviderConfig] = Field(default_factory=list, description="Configured providers")
    system: SystemConfig = Field(default_factory=SystemConfig, description="System settings")
    agent_behavior: AgentBehaviorConfig = Field(default_factory=AgentBehaviorConfig, description="Agent behavior rules")

    class Config:
        json_schema_extra = {
            "title": "LLM Hub Configuration Schema",
            "description": "Complete configuration for LLM Hub application"
        }
