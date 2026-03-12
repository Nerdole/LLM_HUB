from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from config.models import ProviderConfig, ModelConfig


class BaseLLMProvider(ABC):
    """Abstract base class for LLM providers."""
    
    def __init__(self, config: ProviderConfig):
        """
        Initialize provider with configuration.
        
        Args:
            config: ProviderConfig object with provider settings
        """
        self.config = config
        self.name = config.name
        self._model_config_cache: Dict[str, ModelConfig] = {
            m.name: m for m in (config.models or [])
        }
    
    @property
    def provider_name(self) -> str:
        """Get provider name from config."""
        return self.name
    
    def get_model_config(self, model_name: str) -> Optional[ModelConfig]:
        """Get model-specific configuration."""
        return self._model_config_cache.get(model_name)

    @abstractmethod
    async def is_available(self) -> bool:
        """Check if provider is available."""
        pass

    @abstractmethod
    async def list_models(self) -> List[str]:
        """List available models."""
        pass

    @abstractmethod
    async def chat(self, model: str, messages: List[Dict[str, str]]) -> str:
        """Send chat request to model."""
        pass
