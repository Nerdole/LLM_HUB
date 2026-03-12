import logging
from typing import List, Dict, Optional
from providers.ollama import OllamaProvider
from providers.base import BaseLLMProvider
from config.models import AppConfig, ProviderConfig

logger = logging.getLogger(__name__)


class ModelManager:
    """Manages LLM providers and models based on configuration."""
    
    # Provider type -> provider class mapping
    PROVIDER_TYPES = {
        "ollama": OllamaProvider,
    }
    
    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize ModelManager with configuration.
        
        Args:
            config: AppConfig object. If None, creates default config with one Ollama provider
        """
        self.config = config
        self.providers: List[BaseLLMProvider] = []
        
        if config is None:
            # Default config with localhost Ollama
            from config.models import ProviderConfig
            default_config = ProviderConfig(
                name="ollama-local",
                type="ollama",
                enabled=True,
                endpoint="http://localhost",
                port=11434
            )
            config_obj = AppConfig(providers=[default_config])
            self._initialize_providers(config_obj.providers)
        else:
            self._initialize_providers(config.providers)
    
    def _initialize_providers(self, provider_configs: List[ProviderConfig]) -> None:
        """Initialize providers from configuration."""
        self.providers = []
        
        for prov_cfg in provider_configs:
            if not prov_cfg.enabled:
                logger.info(f"Skipping disabled provider: {prov_cfg.name}")
                continue
            
            provider_class = self.PROVIDER_TYPES.get(prov_cfg.type.lower())
            if provider_class is None:
                logger.warning(f"Unknown provider type: {prov_cfg.type}")
                continue
            
            try:
                provider = provider_class(prov_cfg)
                self.providers.append(provider)
                logger.info(f"Initialized provider: {prov_cfg.name} ({prov_cfg.type})")
            except Exception as e:
                logger.error(f"Failed to initialize provider {prov_cfg.name}: {e}")

    async def scan_environment(self) -> Dict:
        """
        Scan all providers for availability and models.
        
        Returns:
            Dictionary with active providers and available models
        """
        active_providers = []
        all_models = []

        for provider in self.providers:
            try:
                is_available = await provider.is_available()
                if is_available:
                    models = await provider.list_models()
                    active_providers.append({
                        "name": provider.provider_name,
                        "status": "Online",
                        "count": len(models),
                        "endpoint": provider.config.endpoint,
                        "port": provider.config.port
                    })
                    for m in models:
                        all_models.append({
                            "id": m,
                            "provider": provider.provider_name,
                            "provider_key": provider.name
                        })
                else:
                    active_providers.append({
                        "name": provider.provider_name,
                        "status": "Offline",
                        "count": 0,
                        "endpoint": provider.config.endpoint,
                        "port": provider.config.port
                    })
            except Exception as e:
                logger.error(f"Error scanning provider {provider.name}: {e}")
                active_providers.append({
                    "name": provider.provider_name,
                    "status": "Error",
                    "count": 0,
                    "endpoint": provider.config.endpoint,
                    "port": provider.config.port
                })
        
        return {"providers": active_providers, "models": all_models}
    
    def get_provider_by_name(self, provider_name: str) -> Optional[BaseLLMProvider]:
        """Get provider by configuration name."""
        for provider in self.providers:
            if provider.name == provider_name:
                return provider
        return None
    
    def add_provider(self, provider_config: ProviderConfig) -> bool:
        """
        Add a new provider dynamically.
        
        Args:
            provider_config: ProviderConfig for the new provider
            
        Returns:
            True if provider added successfully
        """
        provider_class = self.PROVIDER_TYPES.get(provider_config.type.lower())
        if provider_class is None:
            logger.warning(f"Unknown provider type: {provider_config.type}")
            return False
        
        # Check for duplicate name
        if self.get_provider_by_name(provider_config.name):
            logger.warning(f"Provider with name '{provider_config.name}' already exists")
            return False
        
        try:
            provider = provider_class(provider_config)
            self.providers.append(provider)
            logger.info(f"Added new provider: {provider_config.name}")
            return True
        except Exception as e:
            logger.error(f"Failed to add provider {provider_config.name}: {e}")
            return False
    
    def remove_provider(self, provider_name: str) -> bool:
        """
        Remove a provider by name.
        
        Args:
            provider_name: Configuration name of provider to remove
            
        Returns:
            True if provider removed successfully
        """
        provider = self.get_provider_by_name(provider_name)
        if provider:
            self.providers.remove(provider)
            logger.info(f"Removed provider: {provider_name}")
            return True
        return False
    
    async def chat(self, model: str, messages: List[Dict], provider_name: Optional[str] = None) -> str:
        """
        Send chat request to a model.
        
        Args:
            model: Model name
            messages: Message list
            provider_name: Specific provider (if None, tries all providers)
            
        Returns:
            Chat response
        """
        if provider_name:
            provider = self.get_provider_by_name(provider_name)
            if provider:
                return await provider.chat(model, messages)
            return ""
        
        # Try first available provider
        for provider in self.providers:
            if await provider.is_available():
                return await provider.chat(model, messages)
        
        return ""

